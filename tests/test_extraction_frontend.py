"""Exercise extraction buttons against the API; OCR failures are explicitly simulated."""

from unittest.mock import Mock

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from backend.app.core.config import PROJECT_ROOT
from backend.app.services import extractions
from backend.app.services.text_extraction import ExtractionError
from frontend.api import ApiError, extract_document
from tests.extraction_samples import sample_image, sample_pdf


def dashboard(client, monkeypatch, content, filename):
    response = client.post("/api/documents", files={"file": (filename, content)})
    assert response.status_code == 201

    def request(method, url, **kwargs):
        kwargs.pop("timeout", None)
        return client.request(method, httpx.URL(url).raw_path.decode(), **kwargs)

    monkeypatch.setattr(httpx, "request", request)
    app = AppTest.from_file(str(PROJECT_ROOT / "frontend/app.py")).run(timeout=20)
    assert not app.exception
    return app, response.json()["id"]


def click_extract(app):
    next(button for button in app.button if button.label == "Extract Text").click().run(timeout=20)
    assert not app.exception


def test_dashboard_extracts_displays_and_downloads_real_digital_text(document_client, monkeypatch):
    app, document_id = dashboard(
        document_client,
        monkeypatch,
        sample_pdf([("digital", "Actual digital text")]),
        "digital.pdf",
    )
    assert not app.code
    click_extract(app)

    assert app.code[0].value == "Actual digital text"
    assert any("Text extraction saved" in item.value for item in app.success)
    assert len(app.get("download_button")) == 1
    assert (
        document_client.get(f"/api/documents/{document_id}/text").json()["extracted_text"]
        == "Actual digital text"
    )

    processor = Mock(side_effect=AssertionError("Cached extraction should not run again"))
    monkeypatch.setattr(extractions, "extract_text", processor)
    click_extract(app)
    assert any("Stored result loaded" in item.value for item in app.success)
    processor.assert_not_called()


def test_dashboard_explains_missing_ocr_without_showing_invented_text(document_client, monkeypatch):
    app, _ = dashboard(document_client, monkeypatch, sample_image(), "scan.png")
    monkeypatch.setattr("backend.app.services.text_extraction.shutil.which", lambda command: None)
    click_extract(app)

    assert any("Tesseract" in item.value for item in app.error)
    assert not app.code
    assert not app.get("download_button")


def test_dashboard_distinguishes_blank_success_from_failure(document_client, monkeypatch):
    app, _ = dashboard(document_client, monkeypatch, sample_image(), "blank.png")
    monkeypatch.setattr("backend.app.services.text_extraction.recognize_image", lambda *args: "")
    click_extract(app)

    assert any("no readable text" in item.value for item in app.info)
    assert not app.error


def test_dashboard_preserves_previous_text_when_reprocess_fails(document_client, monkeypatch):
    app, _ = dashboard(
        document_client, monkeypatch, sample_pdf([("digital", "Keep this text")]), "keep.pdf"
    )
    click_extract(app)
    monkeypatch.setattr(
        extractions, "extract_text", Mock(side_effect=ExtractionError("test", "Safe failure"))
    )
    app.checkbox[0].check().run()
    click_extract(app)

    assert any("previous successful extraction is preserved" in item.value for item in app.error)
    assert app.code[0].value == "Keep this text"
    assert not any("Text extraction saved" in item.value for item in app.success)


def test_extraction_timeout_message_does_not_claim_failure_or_retry(monkeypatch):
    request = Mock(side_effect=httpx.ReadTimeout("test timeout"))
    monkeypatch.setattr(httpx, "request", request)
    with pytest.raises(ApiError, match="Extraction outcome is unknown"):
        extract_document("http://test", "test-id")
    assert request.call_count == 1
