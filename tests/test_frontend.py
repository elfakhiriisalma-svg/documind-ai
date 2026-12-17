"""Verify dashboard rendering and safe error messages using isolated API test resources."""

from unittest.mock import Mock

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from backend.app.core.config import PROJECT_ROOT
from frontend.api import ApiError, request_json, upload_document


def test_upload_client_does_not_claim_success_on_database_error(monkeypatch):
    request = Mock(return_value=httpx.Response(503, json={"detail": "Database unavailable"}))
    monkeypatch.setattr(httpx, "request", request)

    with pytest.raises(ApiError, match="Database unavailable"):
        upload_document("http://testserver", "scan.pdf", b"test", "application/pdf")
    assert request.call_count == 1


def test_upload_timeout_explains_unknown_outcome_without_retrying(monkeypatch):
    request = Mock(side_effect=httpx.ReadTimeout("test timeout"))
    monkeypatch.setattr(httpx, "request", request)

    with pytest.raises(ApiError, match="outcome is unknown"):
        upload_document("http://testserver", "scan.pdf", b"test", "application/pdf")
    assert request.call_count == 1


@pytest.mark.parametrize("payload", [[], {"status": "uploaded"}])
def test_invalid_upload_confirmation_is_not_success(monkeypatch, payload):
    monkeypatch.setattr(httpx, "request", lambda *args, **kwargs: httpx.Response(201, json=payload))

    with pytest.raises(ApiError):
        upload_document("http://testserver", "scan.pdf", b"test", "application/pdf")


def test_non_json_response_is_handled(monkeypatch):
    monkeypatch.setattr(
        httpx, "request", lambda *args, **kwargs: httpx.Response(502, text="Bad gateway")
    )

    with pytest.raises(ApiError, match="invalid response"):
        request_json("http://testserver", "GET", "/api/documents")


def test_dashboard_upload_history_and_details(document_client, sample_files, monkeypatch):
    response = document_client.post(
        "/api/documents", files={"file": ("dashboard-test.png", sample_files["png"], "image/png")}
    )
    assert response.status_code == 201

    def request(method, url, **kwargs):
        kwargs.pop("timeout", None)
        path = httpx.URL(url).raw_path.decode()
        return document_client.request(method, path, **kwargs)

    monkeypatch.setattr(httpx, "request", request)
    app = AppTest.from_file(str(PROJECT_ROOT / "frontend/app.py")).run(timeout=20)

    assert not app.exception
    assert any("Connected" in item.value for item in app.success)
    assert app.dataframe[0].value.iloc[0]["Filename"] == "dashboard-test.png"
    assert "dashboard-test.png" in app.json[0].value

    app.file_uploader[0].set_value(("new-scan.jpg", sample_files["jpg"], "image/jpeg")).run()
    next(button for button in app.button if button.label == "Upload document").click().run()

    assert not app.exception
    assert any("metadata saved successfully" in item.value for item in app.success)
    assert "new-scan.jpg" in app.dataframe[0].value["Filename"].tolist()
    assert "new-scan.jpg" in app.json[0].value
    assert document_client.get("/api/documents").json()["total"] == 2

    app.file_uploader[0].set_value(("corrupted.pdf", b"not a valid PDF", "application/pdf")).run()
    next(button for button in app.button if button.label == "Upload document").click().run()

    assert not app.exception
    assert any("HTTP 400" in item.value for item in app.error)
    assert not any("metadata saved successfully" in item.value for item in app.success)
    assert document_client.get("/api/documents").json()["total"] == 2


def test_dashboard_reports_unavailable_backend_without_fake_history(monkeypatch):
    def offline(*args, **kwargs):
        raise httpx.ConnectError("Test backend offline")

    monkeypatch.setattr(httpx, "request", offline)
    app = AppTest.from_file(str(PROJECT_ROOT / "frontend/app.py")).run(timeout=15)

    assert not app.exception
    assert any("Backend unavailable" in item.value for item in app.error)
    assert any("history could not be loaded" in item.value for item in app.error)
    assert not app.dataframe
    assert not app.json


def test_dashboard_distinguishes_live_api_from_database_outage(monkeypatch):
    def request(method, url, **kwargs):
        if url.endswith("/health"):
            return httpx.Response(200, json={"status": "ok"})
        return httpx.Response(503, json={"detail": "Database unavailable"})

    monkeypatch.setattr(httpx, "request", request)
    app = AppTest.from_file(str(PROJECT_ROOT / "frontend/app.py")).run(timeout=15)

    assert not app.exception
    assert any("Connected" in item.value for item in app.success)
    assert any("Database unavailable" in item.value for item in app.error)
    assert not app.dataframe
