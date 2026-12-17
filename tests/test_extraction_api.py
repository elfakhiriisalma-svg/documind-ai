"""Extraction API and transaction tests using real migrations and isolated metadata."""

from datetime import datetime, timedelta
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from backend.app.models.document import Document
from backend.app.services import extractions
from backend.app.services.text_extraction import ExtractionError
from tests.extraction_samples import sample_image, sample_pdf


def uploaded(client, content=None, filename="digital.pdf"):
    response = client.post(
        "/api/documents",
        files={"file": (filename, content or sample_pdf([("digital", "DocuMind 123")]))},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_extract_persists_schema_and_does_not_change_original(
    document_client, test_settings, migrated_engine
):
    document = uploaded(document_client)
    source = test_settings.upload_directory / document["stored_path"]
    original = source.read_bytes()

    response = document_client.post(f"/api/documents/{document['id']}/extract")

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["document_id"] == document["id"]
    assert result["extracted_text"] == "DocuMind 123"
    assert result["status"] == "processed"
    assert result["method"] == "digital"
    assert (result["page_count"], result["ocr_page_count"]) == (1, 0)
    assert result["processing_time_seconds"] >= 0
    assert datetime.fromisoformat(result["extracted_at"]).utcoffset() == timedelta(0)
    assert result["error"] is None
    assert source.read_bytes() == original
    with Session(migrated_engine) as session:
        record = session.get(Document, UUID(document["id"]))
        assert record.status == "processed"
        assert record.extracted_text == result["extracted_text"]
    assert document_client.get(f"/api/documents/{document['id']}").json()["status"] == "processed"


def test_text_before_extraction_is_explicitly_not_started(document_client):
    document = uploaded(document_client)
    response = document_client.get(f"/api/documents/{document['id']}/text")
    assert response.status_code == 200
    assert response.json()["status"] == "uploaded"
    assert response.json()["extracted_text"] is None


@pytest.mark.parametrize("endpoint", ["text", "extract"])
def test_missing_document(document_client, endpoint):
    response = document_client.request(
        "GET" if endpoint == "text" else "POST", f"/api/documents/{uuid4()}/{endpoint}"
    )
    assert response.status_code == 404


def test_repeated_extraction_is_cached_and_reprocessing_is_explicit(document_client, monkeypatch):
    document = uploaded(document_client)
    real_extract = extractions.extract_text
    processor = Mock(wraps=real_extract)
    monkeypatch.setattr(extractions, "extract_text", processor)
    path = f"/api/documents/{document['id']}/extract"
    first = document_client.post(path).json()
    second = document_client.post(path).json()
    assert processor.call_count == 1
    assert second["cached"] is True
    assert second["extracted_at"] == first["extracted_at"]
    third = document_client.post(path + "?reprocess=true").json()
    assert processor.call_count == 2
    assert third["cached"] is False


def test_missing_ocr_dependency_records_failure(document_client, monkeypatch):
    document = uploaded(document_client, sample_image(), "scan.png")
    monkeypatch.setattr("backend.app.services.text_extraction.shutil.which", lambda command: None)
    response = document_client.post(f"/api/documents/{document['id']}/extract")
    assert response.status_code == 503
    assert response.json()["status"] == "failed"
    assert response.json()["error_code"] == "ocr_unavailable"
    stored = document_client.get(f"/api/documents/{document['id']}/text").json()
    assert stored["status"] == "failed"
    assert stored["extracted_text"] is None
    assert "Tesseract" in stored["error"]


def test_failed_initial_attempt_can_be_retried(document_client, monkeypatch):
    document = uploaded(document_client, sample_image(), "scan.png")
    path = f"/api/documents/{document['id']}/extract"
    with monkeypatch.context() as scoped:
        scoped.setattr("backend.app.services.text_extraction.shutil.which", lambda command: None)
        assert document_client.post(path).status_code == 503
    monkeypatch.setattr(
        "backend.app.services.text_extraction.recognize_image", lambda *args: "Recovered"
    )
    result = document_client.post(path)
    assert result.status_code == 200
    assert result.json()["extracted_text"] == "Recovered"
    assert result.json()["error"] is None


def test_success_with_no_readable_text_is_cached(document_client, monkeypatch):
    document = uploaded(document_client, sample_image(), "blank.png")
    ocr = Mock(return_value="")
    monkeypatch.setattr("backend.app.services.text_extraction.recognize_image", ocr)
    path = f"/api/documents/{document['id']}/extract"
    result = document_client.post(path)
    assert result.status_code == 200
    assert result.json()["status"] == "processed"
    assert result.json()["extracted_text"] == ""
    assert document_client.post(path).json()["cached"] is True
    assert ocr.call_count == 1


def test_failed_reprocessing_preserves_every_successful_field(document_client, monkeypatch):
    document = uploaded(document_client)
    path = f"/api/documents/{document['id']}"
    assert document_client.post(path + "/extract").status_code == 200
    previous = document_client.get(path + "/text").json()
    processor = Mock(side_effect=ExtractionError("ocr_timeout", "Safe timeout message", 504))
    monkeypatch.setattr(extractions, "extract_text", processor)

    response = document_client.post(path + "/extract?reprocess=true")

    assert response.status_code == 504
    assert response.json()["previous_result_available"] is True
    assert response.json()["extracted_text"] is None
    assert document_client.get(path + "/text").json() == previous


@pytest.mark.parametrize("stage", ["flush", "commit"])
def test_database_failure_rolls_back_without_false_success(
    document_client, monkeypatch, migrated_engine, stage
):
    document = uploaded(document_client)
    with monkeypatch.context() as scoped:
        scoped.setattr(
            Session,
            stage,
            Mock(side_effect=OperationalError("private sql", {}, Exception("private"))),
        )
        response = document_client.post(f"/api/documents/{document['id']}/extract")
    assert response.status_code == 503
    assert "private" not in response.text
    with Session(migrated_engine) as session:
        record = session.get(Document, UUID(document["id"]))
        assert record.status == "uploaded"
        assert record.extracted_text is None
    assert not extractions.processing_slot.locked()


@pytest.mark.parametrize(
    "stored_path", ["../secret.pdf", "..\\secret.pdf", "C:\\secret.pdf", "/secret.pdf"]
)
def test_unsafe_stored_paths_are_rejected(
    document_client, migrated_engine, monkeypatch, stored_path
):
    document = uploaded(document_client)
    with Session(migrated_engine) as session:
        session.get(Document, UUID(document["id"])).stored_path = stored_path
        session.commit()
    processor = Mock()
    monkeypatch.setattr(extractions, "extract_text", processor)
    response = document_client.post(f"/api/documents/{document['id']}/extract")
    assert response.status_code == 422
    assert response.json()["error_code"] == "unsafe_path"
    processor.assert_not_called()


def test_missing_original_file_is_reported(document_client, test_settings):
    document = uploaded(document_client)
    (test_settings.upload_directory / document["stored_path"]).unlink()
    result = document_client.post(f"/api/documents/{document['id']}/extract")
    assert result.status_code == 422
    assert result.json()["error_code"] == "file_unavailable"


def test_reprocessing_database_failure_preserves_previous_result(document_client, monkeypatch):
    document = uploaded(document_client)
    path = f"/api/documents/{document['id']}"
    assert document_client.post(path + "/extract").status_code == 200
    previous = document_client.get(path + "/text").json()
    with monkeypatch.context() as scoped:
        scoped.setattr(
            Session, "commit", Mock(side_effect=OperationalError("test", {}, Exception("offline")))
        )
        response = document_client.post(path + "/extract?reprocess=true")
    assert response.status_code == 503
    assert document_client.get(path + "/text").json() == previous


def test_processing_capacity_is_bounded(document_client):
    document = uploaded(document_client)
    with extractions.processing_slot:
        response = document_client.post(f"/api/documents/{document['id']}/extract")
    assert response.status_code == 429
