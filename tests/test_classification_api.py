"""Classification contracts, real inference, caching, and safe transaction failures."""

import textwrap
from datetime import datetime, timedelta
from unittest.mock import MagicMock, Mock
from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from backend.app.db.session import get_db
from backend.app.models.document import Document
from backend.app.services import classifications, extractions
from backend.app.services.text_extraction import ExtractionError, TextResult
from ml.model import ClassificationError
from scripts.verify_ocr import INVOICE
from tests.extraction_samples import sample_pdf


def ready_document(client, text=INVOICE):
    content = sample_pdf([("digital", "\n".join(textwrap.wrap(text, width=55)))])
    response = client.post("/api/documents", files={"file": ("classify.pdf", content)})
    assert response.status_code == 201, response.text
    path = f"/api/documents/{response.json()['id']}"
    assert client.post(path + "/extract").status_code == 200
    return path


def test_real_classification_preserves_extraction_and_source(
    classification_client,
    test_settings,
    migrated_engine,
    monkeypatch,
):
    client = classification_client
    path = ready_document(client)
    before = client.get(path + "/text").json()
    doc = client.get(path).json()
    source = (test_settings.upload_directory / doc["stored_path"]).read_bytes()
    monkeypatch.setattr(
        extractions, "extract_text", Mock(side_effect=AssertionError("No OCR repeat"))
    )
    response = client.post(path + "/classify")
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["category"] == "invoice" and result["status"] == "classified"
    assert 0 < result["confidence"] <= 1
    assert result["model_version"].startswith("tfidf-lr-") and not result["cached"]
    assert datetime.fromisoformat(result["classified_at"]).utcoffset() == timedelta(0)
    assert client.get(path + "/text").json() == before
    assert (test_settings.upload_directory / doc["stored_path"]).read_bytes() == source
    assert client.get("/api/documents").json()["items"][0]["classification_category"] == "invoice"
    with Session(migrated_engine) as db:
        saved = db.get(Document, UUID(doc["id"]))
        assert saved.classification_category == "invoice" and saved.status == "processed"


def test_get_and_cached_post_do_not_load_model(classification_client, monkeypatch):
    path = ready_document(classification_client)
    first = classification_client.post(path + "/classify").json()
    loader = Mock(side_effect=AssertionError("Cached requests must not load a model"))
    monkeypatch.setattr(classifications, "load_current", loader)
    stored = classification_client.get(path + "/classification").json()
    cached = classification_client.post(path + "/classify").json()
    assert stored == cached == dict(first, cached=True)
    loader.assert_not_called()


def test_explicit_reclassification_runs_current_model(classification_client, monkeypatch):
    path = ready_document(classification_client)
    first = classification_client.post(path + "/classify").json()
    loader = Mock(wraps=classifications.load_current)
    monkeypatch.setattr(classifications, "load_current", loader)
    second = classification_client.post(path + "/classify?reprocess=true").json()
    assert loader.call_count == 1 and not second["cached"]
    assert second["category"] == first["category"]
    assert second["classified_at"] >= first["classified_at"]


@pytest.mark.parametrize("text", ["", "short", "123 456 789"])
def test_uninformative_saved_text_is_review_not_invented_category(
    classification_client,
    migrated_engine,
    text,
):
    path = ready_document(classification_client)
    with Session(migrated_engine) as db:
        db.get(Document, UUID(path.rsplit("/", 1)[1])).extracted_text = text
        db.commit()
    response = classification_client.post(path + "/classify")
    assert response.status_code == 200
    assert response.json()["category"] == "unknown"
    assert response.json()["status"] == "needs_review"
    assert response.json()["confidence"] is None


def test_threshold_override_can_require_review(classification_client, test_settings):
    test_settings.classification_confidence_threshold = 0.99
    path = ready_document(classification_client)
    result = classification_client.post(path + "/classify").json()
    assert result["status"] == "needs_review" and result["category"] == "unknown"
    assert result["candidate_category"] == "invoice"
    assert result["reason"] == "low_confidence"


def test_unprocessed_document_has_clear_error_and_get_does_not_predict(
    document_client, sample_files
):
    document = document_client.post(
        "/api/documents", files={"file": ("pending.png", sample_files["png"])}
    ).json()
    path = f"/api/documents/{document['id']}"
    assert document_client.get(path + "/classification").json()["status"] == "not_classified"
    response = document_client.post(path + "/classify")
    assert response.status_code == 409 and "extraction" in response.json()["detail"]


@pytest.mark.parametrize(("method", "endpoint"), [("GET", "classification"), ("POST", "classify")])
def test_missing_document_and_invalid_uuid(document_client, method, endpoint):
    assert (
        document_client.request(method, f"/api/documents/{uuid4()}/{endpoint}").status_code == 404
    )
    assert document_client.request(method, f"/api/documents/invalid/{endpoint}").status_code == 422


def test_missing_model_failure_persists_and_can_be_retried(
    classification_client,
    test_settings,
    tmp_path,
    trained_model,
):
    path = ready_document(classification_client)
    text_before = classification_client.get(path + "/text").json()
    test_settings.classification_model_dir = tmp_path / "absent"
    response = classification_client.post(path + "/classify")
    assert response.status_code == 503 and response.json()["error_code"] == "model_missing"
    assert classification_client.get(path + "/classification").json()["status"] == "failed"
    assert classification_client.get(path + "/text").json() == text_before
    test_settings.classification_model_dir = trained_model[0]
    result = classification_client.post(path + "/classify").json()
    assert result["status"] == "classified" and result["error"] is None


def test_failed_reclassification_preserves_every_previous_field(
    classification_client,
    test_settings,
    tmp_path,
):
    path = ready_document(classification_client)
    classification_client.post(path + "/classify")
    before = classification_client.get(path + "/classification").json()
    test_settings.classification_model_dir = tmp_path / "absent"
    response = classification_client.post(path + "/classify?reprocess=true")
    assert response.status_code == 503 and response.json()["previous_result_available"]
    assert classification_client.get(path + "/classification").json() == before


@pytest.mark.parametrize("previous", [True, False])
def test_classification_commit_failure_rolls_back(classification_client, monkeypatch, previous):
    path = ready_document(classification_client)
    if previous:
        assert classification_client.post(path + "/classify").status_code == 200
    before = classification_client.get(path + "/classification").json()
    with monkeypatch.context() as scoped:
        scoped.setattr(
            Session,
            "commit",
            Mock(
                side_effect=OperationalError("SELECT sensitive", {}, Exception("secret-password"))
            ),
        )
        response = classification_client.post(path + "/classify?reprocess=true")
    assert response.status_code == 503
    assert "secret-password" not in response.text
    assert classification_client.get(path + "/classification").json() == before


@pytest.mark.parametrize(("method", "endpoint"), [("GET", "classification"), ("POST", "classify")])
def test_database_outage_is_sanitized(document_client, method, endpoint):
    db = MagicMock(spec=Session)
    db.get.side_effect = db.scalar.side_effect = OperationalError(
        "private SQL", {}, Exception("private password")
    )
    document_client.app.dependency_overrides[get_db] = lambda: db
    response = document_client.request(method, f"/api/documents/{uuid4()}/{endpoint}")
    assert response.status_code == 503 and "private" not in response.text


def test_inference_failure_is_safely_persisted(classification_client, monkeypatch):
    path = ready_document(classification_client)
    monkeypatch.setattr(
        classifications,
        "predict",
        Mock(
            side_effect=ClassificationError(
                "inference_error", "The local model could not classify this text."
            )
        ),
    )
    result = classification_client.post(path + "/classify")
    assert result.status_code == 503 and result.json()["error_code"] == "inference_error"


def test_changed_extraction_invalidates_classification_only_on_success(
    classification_client,
    monkeypatch,
):
    path = ready_document(classification_client)
    classification_client.post(path + "/classify")
    before = classification_client.get(path + "/classification").json()
    # Same text leaves the classification valid.
    classification_client.post(path + "/extract?reprocess=true")
    assert classification_client.get(path + "/classification").json() == before
    with monkeypatch.context() as scoped:
        scoped.setattr(
            extractions, "extract_text", Mock(side_effect=ExtractionError("test", "Failure"))
        )
        assert classification_client.post(path + "/extract?reprocess=true").status_code == 422
    assert classification_client.get(path + "/classification").json() == before
    monkeypatch.setattr(
        extractions,
        "extract_text",
        lambda *args: TextResult("Completely different new text", "digital", 1, 0),
    )
    assert classification_client.post(path + "/extract?reprocess=true").status_code == 200
    assert classification_client.get(path + "/classification").json()["status"] == "not_classified"


def test_swagger_exposes_both_classification_endpoints(document_client):
    paths = document_client.get("/openapi.json").json()["paths"]
    assert "post" in paths["/api/documents/{document_id}/classify"]
    assert "get" in paths["/api/documents/{document_id}/classification"]
