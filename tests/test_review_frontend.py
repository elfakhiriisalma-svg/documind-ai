"""Explicit form saves, workflow controls, backend export bytes and errors."""

import json

import httpx
import streamlit as st
from streamlit.testing.v1 import AppTest

from backend.app.core.config import PROJECT_ROOT
from tests.test_reviews import ready_review


def dashboard(client, monkeypatch):
    path = ready_review(client)
    downloaded_responses = {}

    def request(method, url, **kwargs):
        kwargs.pop("timeout", None)
        response = client.request(method, httpx.URL(url).raw_path.decode(), **kwargs)
        if "/export/" in url and response.status_code == 200:
            downloaded_responses[url.rsplit("/", 1)[1]] = response.content
        return response

    monkeypatch.setattr(httpx, "request", request)
    app = AppTest.from_file(str(PROJECT_ROOT / "frontend/app.py")).run(timeout=30)
    assert not app.exception
    return app, path, downloaded_responses


def button(app, label):
    next(item for item in app.button if item.label == label).click().run(timeout=30)
    assert not app.exception


def decide_all(app):
    for selectbox in app.selectbox:
        if selectbox.label.startswith("Decision:"):
            selectbox.set_value("Confirm machine value")


def test_form_does_not_autosave_draft_approval_reopen_and_backend_download_bytes(
    classification_client,
    monkeypatch,
):
    captured = {}
    original_download = st.download_button

    def capture(label, **kwargs):
        if label.startswith("Download reviewed"):
            captured[label] = kwargs["data"]
        return original_download(label, **kwargs)

    monkeypatch.setattr(st, "download_button", capture)
    app, path, responses = dashboard(classification_client, monkeypatch)
    assert classification_client.get(path + "/review").json()["revision"] == 0
    decide_all(app)
    next(x for x in app.selectbox if x.label == "Decision: total_amount").set_value("Correct value")
    next(x for x in app.text_area if x.label == "Review value: total_amount").set_value("2450.00")
    # An ordinary rerun does not save the edited form.
    app.run(timeout=30)
    assert classification_client.get(path + "/review").json()["revision"] == 0
    # AppTest's explicit rerun discards unsent browser form edits. Re-enter
    # them before submitting; a real save still requires the submit button.
    decide_all(app)
    next(x for x in app.selectbox if x.label == "Decision: total_amount").set_value("Correct value")
    next(x for x in app.text_area if x.label == "Review value: total_amount").set_value("2450.00")
    button(app, "Save review draft")
    view = classification_client.get(path + "/review").json()
    assert view["status"] == "in_review" and view["effective_values"]["total_amount"] == "2450.00"
    assert any("draft saved" in x.value for x in app.success)
    button(app, "Approve saved review")
    assert classification_client.get(path + "/review").json()["status"] == "approved"
    button(app, "Prepare JSON and CSV exports")
    assert captured["Download reviewed JSON"] == responses["json"]
    assert captured["Download reviewed CSV"] == responses["csv"]
    assert json.loads(captured["Download reviewed JSON"])["value_basis"] == "human_approved"
    button(app, "Load review history")
    assert any("Synthetic" not in x.value and "field_reviews" in x.value for x in app.json)
    button(app, "Reopen review")
    assert classification_client.get(path + "/review").json()["status"] == "in_review"


def test_ui_unresolved_blocks_approval_and_stale_source_requires_new_generation(
    classification_client,
    monkeypatch,
):
    app, path, _ = dashboard(classification_client, monkeypatch)
    decide_all(app)
    next(x for x in app.selectbox if x.label == "Decision: tax_amount").set_value("Unresolved")
    button(app, "Save review draft")
    button(app, "Approve saved review")
    assert any("unresolved fields block approval" in item.value for item in app.error)
    classification_client.post(path + "/extract-fields?reprocess=true")
    app.run(timeout=30)
    assert any("earlier extraction" in item.value for item in app.warning)
    button(app, "Start review of current extraction")
    view = classification_client.get(path + "/review").json()
    assert view["generation"] == 2 and view["reviewed_values"] == {}


def test_ui_validation_errors_keep_unsaved_values_out_of_database(
    classification_client, monkeypatch
):
    app, path, _ = dashboard(classification_client, monkeypatch)
    next(x for x in app.selectbox if x.label == "Decision: invoice_date").set_value("Correct value")
    next(x for x in app.text_area if x.label == "Review value: invoice_date").set_value(
        "03/04/2026"
    )
    button(app, "Save review draft")
    assert any("ambiguous date" in item.value for item in app.error)
    assert classification_client.get(path + "/review").json()["revision"] == 0
    actual_request = httpx.request

    def busy_review(method, url, **kwargs):
        if method == "GET" and url.endswith("/review"):
            return httpx.Response(
                409, json={"detail": "This document is being changed. Refresh and try again."}
            )
        return actual_request(method, url, **kwargs)

    monkeypatch.setattr(httpx, "request", busy_review)
    app.run(timeout=30)
    assert any("being changed" in item.value for item in app.error)
