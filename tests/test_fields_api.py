"""Real isolated API rules, source dependencies and transactional error behavior."""

from datetime import datetime
from unittest.mock import MagicMock, Mock
from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from backend.app.db.session import get_db
from backend.app.models.document import Document
from backend.app.services import classifications, extractions, structured_fields
from backend.app.services.field_extraction import FieldExtractionError
from backend.app.services.text_extraction import TextResult
from ml.model import Prediction
from scripts.verify_ocr import INVOICE
from tests.extraction_samples import sample_pdf


def ready_fields_document(client, text=INVOICE):
    response = client.post(
        "/api/documents",
        files={"file": ("fields.pdf", sample_pdf([("digital", text)]), "application/pdf")},
    )
    assert response.status_code == 201, response.text
    path = f"/api/documents/{response.json()['id']}"
    assert client.post(path + "/extract").status_code == 200
    response = client.post(path + "/classify")
    assert response.status_code == 200 and response.json()["status"] == "classified", response.text
    return path


def test_real_fields_json_persistence_and_upstream_preservation(
    classification_client,
    migrated_engine,
    test_settings,
    monkeypatch,
):
    client = classification_client
    path = ready_fields_document(client)
    before_text = client.get(path + "/text").json()
    before_classification = client.get(path + "/classification").json()
    metadata = client.get(path).json()
    source = (test_settings.upload_directory / metadata["stored_path"]).read_bytes()
    # Any accidental OCR, inference or artifact loading in the fields stage fails this test.
    forbidden = Mock(side_effect=AssertionError("An earlier processing stage must not rerun"))
    monkeypatch.setattr(extractions, "extract_text", forbidden)
    monkeypatch.setattr(classifications, "load_current", forbidden)
    monkeypatch.setattr(classifications, "predict", forbidden)
    response = client.post(path + "/extract-fields")
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "extracted" and result["category"] == "invoice"
    assert result["data"]["invoice_number"] == "INV-2026-001"
    assert result["data"]["total_amount"] == "2500"
    assert result["data"]["due_date"] is None and "due_date" in result["missing_fields"]
    assert result["extractor_version"] and datetime.fromisoformat(result["extracted_at"]).tzinfo
    assert result["processing_time_seconds"] >= 0 and not result["cached"]
    assert client.get(path + "/text").json() == before_text
    assert client.get(path + "/classification").json() == before_classification
    assert (test_settings.upload_directory / metadata["stored_path"]).read_bytes() == source
    with Session(migrated_engine) as db:
        saved = db.get(Document, UUID(metadata["id"]))
        assert saved.fields_payload["data"] == result["data"]
        assert saved.fields_source_sha256 and saved.fields_classification_fingerprint
    forbidden.assert_not_called()


def test_get_cache_and_explicit_reprocessing(classification_client, monkeypatch):
    path = ready_fields_document(classification_client)
    first = classification_client.post(path + "/extract-fields").json()
    actual = structured_fields.extract_fields
    engine = Mock(wraps=actual)
    monkeypatch.setattr(structured_fields, "extract_fields", engine)
    assert classification_client.get(path + "/fields").json() == dict(first, cached=True)
    assert classification_client.post(path + "/extract-fields").json() == dict(first, cached=True)
    engine.assert_not_called()
    rerun = classification_client.post(path + "/extract-fields?reprocess=true")
    assert rerun.status_code == 200 and not rerun.json()["cached"]
    assert engine.call_count == 1 and rerun.json()["data"] == first["data"]


def test_missing_ocr_and_classification_are_not_silently_run(classification_client):
    client = classification_client
    document = client.post(
        "/api/documents", files={"file": ("pending.pdf", sample_pdf([("digital", INVOICE)]))}
    ).json()
    path = f"/api/documents/{document['id']}"
    assert client.get(path + "/fields").json()["status"] == "not_extracted"
    response = client.post(path + "/extract-fields")
    assert response.status_code == 409 and "text extraction" in response.json()["detail"]
    client.post(path + "/extract")
    response = client.post(path + "/extract-fields")
    assert response.status_code == 409 and "classification" in response.json()["detail"]


@pytest.mark.parametrize(
    ("category", "status", "expected"),
    [
        ("unknown", "needs_review", "needs_review"),
        ("invoice", "needs_review", "needs_review"),
        ("other", "classified", "unsupported"),
    ],
)
def test_unknown_uncertain_and_other_do_not_assume_schema(
    classification_client,
    migrated_engine,
    category,
    status,
    expected,
):
    path = ready_fields_document(classification_client)
    with Session(migrated_engine) as db:
        document = db.get(Document, UUID(path.rsplit("/", 1)[1]))
        document.classification_category, document.classification_status = category, status
        db.commit()
    response = classification_client.post(path + "/extract-fields")
    assert response.status_code == 200 and response.json()["status"] == expected
    assert response.json()["data"] is None
    assert classification_client.get(path + "/fields").json()["cached"]


def test_ambiguous_missing_and_empty_values_are_reviewable(classification_client, migrated_engine):
    path = ready_fields_document(
        classification_client,
        "INVOICE\nInvoice Number: INV-8\nDate: 03/04/2026\nCompany: Cedar Systems\n"
        "Total: 500 MAD\nTotal: 700 MAD",
    )
    response = classification_client.post(path + "/extract-fields")
    assert response.json()["data"]["invoice_date"] is None
    assert response.json()["data"]["total_amount"] is None and response.json()["review_required"]
    # Empty extraction is a legitimate upstream result, but its classification would need review.
    with Session(migrated_engine) as db:
        from backend.app.services.field_state import source_hash

        doc = db.get(Document, UUID(path.rsplit("/", 1)[1]))
        doc.extracted_text = ""
        doc.classification_source_sha256 = source_hash("")
        doc.classification_status, doc.classification_category = "needs_review", "unknown"
        db.commit()
    assert classification_client.get(path + "/fields").json()["status"] == "not_extracted"
    assert classification_client.post(path + "/extract-fields").json()["data"] is None


@pytest.mark.parametrize(("method", "endpoint"), [("GET", "fields"), ("POST", "extract-fields")])
def test_missing_document_and_invalid_identifier(document_client, method, endpoint):
    assert (
        document_client.request(method, f"/api/documents/{uuid4()}/{endpoint}").status_code == 404
    )
    assert document_client.request(method, f"/api/documents/invalid/{endpoint}").status_code == 422


@pytest.mark.parametrize("previous", [True, False])
def test_processing_failure_preserves_valid_results_and_sanitizes_errors(
    classification_client,
    monkeypatch,
    previous,
):
    path = ready_fields_document(classification_client)
    if previous:
        classification_client.post(path + "/extract-fields")
    before = classification_client.get(path + "/fields").json()
    monkeypatch.setattr(
        structured_fields, "extract_fields", Mock(side_effect=RuntimeError("private internal text"))
    )
    response = classification_client.post(path + "/extract-fields?reprocess=true")
    assert response.status_code == 503 and "private" not in response.text
    assert response.json()["previous_result_available"] == previous
    stored = classification_client.get(path + "/fields").json()
    if previous:
        assert stored == before
    else:
        assert stored["status"] == "failed" and stored["data"] is None


def test_known_resource_failure_has_safe_message(classification_client, monkeypatch):
    path = ready_fields_document(classification_client)
    monkeypatch.setattr(
        structured_fields,
        "extract_fields",
        Mock(side_effect=FieldExtractionError("text_limit", "Saved text exceeds the limit.")),
    )
    response = classification_client.post(path + "/extract-fields")
    assert response.status_code == 422 and response.json()["error_code"] == "text_limit"


@pytest.mark.parametrize("previous", [True, False])
def test_commit_failure_does_not_claim_success_or_overwrite_saved_result(
    classification_client,
    monkeypatch,
    previous,
):
    path = ready_fields_document(classification_client)
    if previous:
        classification_client.post(path + "/extract-fields")
    before = classification_client.get(path + "/fields").json()
    with monkeypatch.context() as scoped:
        scoped.setattr(
            Session,
            "commit",
            Mock(side_effect=OperationalError("SELECT private", {}, Exception("secret-password"))),
        )
        response = classification_client.post(path + "/extract-fields?reprocess=true")
    assert response.status_code == 503 and "secret" not in response.text
    assert classification_client.get(path + "/fields").json() == before


@pytest.mark.parametrize(("method", "endpoint"), [("GET", "fields"), ("POST", "extract-fields")])
def test_database_outage_is_sanitized(document_client, method, endpoint):
    db = MagicMock(spec=Session)
    db.get.side_effect = db.scalar.side_effect = OperationalError(
        "secret SQL", {}, Exception("secret-password")
    )
    document_client.app.dependency_overrides[get_db] = lambda: db
    response = document_client.request(method, f"/api/documents/{uuid4()}/{endpoint}")
    assert response.status_code == 503 and "secret" not in response.text


def test_classification_change_invalidates_fields_but_identical_decision_keeps_them(
    classification_client,
    monkeypatch,
):
    path = ready_fields_document(classification_client)
    classification_client.post(path + "/extract-fields")
    before = classification_client.get(path + "/fields").json()
    classification_client.post(path + "/classify?reprocess=true")
    assert classification_client.get(path + "/fields").json() == before
    with monkeypatch.context() as scoped:
        scoped.setattr(
            classifications,
            "predict",
            lambda *args: Prediction("unknown", "invoice", 0.2, "needs_review", "low_confidence"),
        )
        classification_client.post(path + "/classify?reprocess=true")
    assert classification_client.get(path + "/fields").json()["status"] == "not_extracted"


def test_text_change_invalidates_fields_and_classification(classification_client, monkeypatch):
    path = ready_fields_document(classification_client)
    classification_client.post(path + "/extract-fields")
    monkeypatch.setattr(
        extractions,
        "extract_text",
        lambda *args: TextResult("Different saved text", "digital", 1, 0),
    )
    classification_client.post(path + "/extract?reprocess=true")
    assert classification_client.get(path + "/fields").json()["status"] == "not_extracted"
    assert classification_client.post(path + "/extract-fields").status_code == 409


def test_stale_external_text_change_never_returns_old_fields(
    classification_client, migrated_engine
):
    path = ready_fields_document(classification_client)
    classification_client.post(path + "/extract-fields")
    with Session(migrated_engine) as db:
        db.get(Document, UUID(path.rsplit("/", 1)[1])).extracted_text += " changed"
        db.commit()
    assert classification_client.get(path + "/fields").json()["data"] is None
    response = classification_client.post(path + "/extract-fields")
    assert response.status_code == 409 and "stale" in response.json()["detail"]


def test_swagger_documents_structured_endpoints(document_client):
    paths = document_client.get("/openapi.json").json()["paths"]
    assert "post" in paths["/api/documents/{document_id}/extract-fields"]
    assert "get" in paths["/api/documents/{document_id}/fields"]
