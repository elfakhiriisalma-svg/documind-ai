"""Dashboard field display, raw comparison, evidence and JSON download contract."""

import json
from unittest.mock import Mock

import httpx
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from backend.app.core.config import PROJECT_ROOT
from backend.app.services import structured_fields
from backend.app.services.field_extraction import FieldExtractionError
from frontend.api import ApiError, extract_fields
from tests.test_fields_api import ready_fields_document


def dashboard(client, monkeypatch, text=None):
    path = ready_fields_document(client) if text is None else ready_fields_document(client, text)

    def request(method, url, **kwargs):
        kwargs.pop("timeout", None)
        return client.request(method, httpx.URL(url).raw_path.decode(), **kwargs)

    monkeypatch.setattr(httpx, "request", request)
    app = AppTest.from_file(str(PROJECT_ROOT / "frontend/app.py")).run(timeout=30)
    assert not app.exception
    return app, path


def click_fields(app):
    next(button for button in app.button if button.label == "Extract Information").click().run(
        timeout=30
    )
    assert not app.exception


def test_actual_fields_evidence_missing_values_and_json_download(
    classification_client, monkeypatch
):
    downloads_sent = []
    original_download = st.download_button

    def capture_download(*args, **kwargs):
        if kwargs.get("file_name", "").endswith("-fields.json"):
            downloads_sent.append(kwargs["data"])
        return original_download(*args, **kwargs)

    monkeypatch.setattr(st, "download_button", capture_download)
    app, path = dashboard(classification_client, monkeypatch)
    click_fields(app)
    assert any("Structured information saved" in item.value for item in app.success)
    table = next(
        item.value
        for item in app.dataframe
        if "Field" in item.value.columns and "Value" in item.value.columns
    )
    values = dict(zip(table["Field"], table["Value"], strict=True))
    assert values["invoice_number"] == "INV-2026-001" and values["due_date"] == "Not found"
    evidence = next(item.value for item in app.dataframe if "Evidence" in item.value.columns)
    assert "Company: Atlas Technologies" in evidence["Evidence"].tolist()
    assert "Atlas Technologies" in app.code[0].value
    assert any("rules-" in item.value for item in app.caption)
    downloads = app.get("download_button")
    assert any(item.label == "Download extracted information (.json)" for item in downloads)
    result = classification_client.get(path + "/fields").json()
    assert json.loads(downloads_sent[-1]) == result
    click_fields(app)
    assert any("Stored information loaded" in item.value for item in app.success)


def test_ui_warns_about_ambiguous_values(classification_client, monkeypatch):
    app, _ = dashboard(
        classification_client,
        monkeypatch,
        "INVOICE\nInvoice Number: Q-7\nCompany: Cedar Systems\nDate: 03/04/2026\n"
        "Total: 100 MAD\nTotal: 200 MAD",
    )
    click_fields(app)
    assert any("Review required" in item.value for item in app.warning)


def test_failed_reextraction_preserves_previous_ui_values(classification_client, monkeypatch):
    app, _ = dashboard(classification_client, monkeypatch)
    click_fields(app)
    monkeypatch.setattr(
        structured_fields,
        "extract_fields",
        Mock(side_effect=FieldExtractionError("test_failure", "Safe processing failure.", 503)),
    )
    next(box for box in app.checkbox if box.label == "Re-extract information").check().run()
    click_fields(app)
    assert any(
        "previous successful structured extraction is preserved" in item.value for item in app.error
    )
    assert any("INV-2026-001" in str(item.value) for item in app.dataframe)


def test_field_timeout_has_unknown_outcome_and_no_retry(monkeypatch):
    request = Mock(side_effect=httpx.ReadTimeout("timeout"))
    monkeypatch.setattr(httpx, "request", request)
    with pytest.raises(ApiError, match="Field extraction outcome is unknown"):
        extract_fields("http://test", "id")
    assert request.call_count == 1
