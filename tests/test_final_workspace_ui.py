"""Native tabs, backend filtering, navigation, preview and authenticated monitor."""

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from backend.app.core.config import PROJECT_ROOT
from scripts import local_stack
from tests.test_automation import TOKEN, claim, queue, upload
from tests.test_review_frontend import button

pytest_plugins = ["tests.test_automation"]


def app_for(client, monkeypatch, calls=None):
    def request(method, url, **kwargs):
        kwargs.pop("timeout", None)
        if calls is not None:
            calls.append((httpx.URL(url).path, kwargs))
        return client.request(method, httpx.URL(url).raw_path.decode(), **kwargs)

    monkeypatch.setattr(httpx, "request", request)
    app = AppTest.from_file(str(PROJECT_ROOT / "frontend/app.py")).run(timeout=30)
    assert not app.exception
    return app


def test_seven_tabs_real_metrics_filters_and_navigation(automation_client, monkeypatch):
    upload(automation_client)
    app = app_for(automation_client, monkeypatch)
    assert len(app.tabs) == 7
    assert next(x for x in app.metric if x.label == "Uploaded documents").value == "1"
    button(app, "Analyze selected document")
    assert app.session_state["workspace_tabs"] == "Document Analysis"
    next(x for x in app.text_input if x.label == "Filename search").set_value("no-match").run()
    assert any("No documents match" in x.value for x in app.info)
    assert next(x for x in app.metric if x.label == "Uploaded documents").value == "1"


def test_new_monitor_endpoints_keep_token_auth_and_paginate(automation_client):
    client = automation_client
    first = queue(client, upload(client))["job"]["id"]
    second = queue(client, upload(client))["job"]["id"]
    page = client.get("/api/automation/jobs?limit=1&offset=1&status=pending").json()
    newest = client.get("/api/automation/jobs?limit=1&offset=0&status=pending").json()
    assert page["total"] == 2
    assert {page["jobs"][0]["id"], newest["jobs"][0]["id"]} == {first, second}
    assert "lease_token" not in str(page) and "extracted_text" not in str(page)
    assert client.get("/api/automation/summary").json() == {"total": 2, "statuses": {"pending": 2}}
    assert client.get("/api/automation/jobs?status=approved").status_code == 422
    document_id = page["jobs"][0]["document_id"]
    assert client.get(
        "/api/platform/document-statuses", params={"document_ids": [document_id]}
    ).json() == {"statuses": {document_id: "pending"}}
    client.headers.pop("X-Automation-Token")
    for path in ("/jobs", "/summary", f"/document-statuses?document_ids={document_id}"):
        assert client.get("/api/automation" + path).status_code == 401
        assert (
            client.get("/api/automation" + path, headers={"X-Automation-Token": "bad"}).status_code
            == 401
        )
    client.headers["X-Automation-Token"] = TOKEN


def test_startup_read_only_mode_does_not_start_database_when_missing(monkeypatch):
    from unittest.mock import Mock

    from backend.app.core.config import Settings

    monkeypatch.setattr(local_stack, "database_ready", lambda _: False)
    start = Mock(side_effect=AssertionError("Read-only preflight must not mutate services"))
    monkeypatch.setattr(local_stack.subprocess, "run", start)
    with pytest.raises(RuntimeError, match="no service was changed"):
        local_stack.ensure_database(Settings(_env_file=None), check_only=True)
    start.assert_not_called()


def test_database_start_does_not_capture_inherited_server_pipes(monkeypatch, tmp_path):
    from unittest.mock import Mock

    from backend.app.core.config import Settings

    cluster = tmp_path / "data/postgres"
    cluster.mkdir(parents=True)
    (cluster / "PG_VERSION").write_text("17")
    control = tmp_path / "pg_ctl.exe"
    control.touch()
    ready = iter([False, True])
    monkeypatch.setattr(local_stack, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(local_stack, "database_ready", lambda _: next(ready))
    monkeypatch.setattr(local_stack, "listening", lambda _: False)
    run = Mock(return_value=Mock(returncode=0))
    monkeypatch.setattr(local_stack.subprocess, "run", run)
    local_stack.ensure_database(Settings(_env_file=None, postgres_port=55432), str(control))
    assert run.call_args.kwargs == {
        "stdout": local_stack.subprocess.DEVNULL,
        "stderr": local_stack.subprocess.DEVNULL,
        "timeout": 90,
    }


def test_uploaded_document_stays_selected_when_opening_analysis(
    automation_client, sample_files, monkeypatch
):
    old = upload(automation_client)
    app = app_for(automation_client, monkeypatch)
    app.file_uploader[0].set_value(("new-opened.png", sample_files["png"], "image/png")).run()
    button(app, "Upload document")
    selected = app.session_state["selected_document_id"]
    assert selected != old
    button(app, "Open document analysis")
    assert app.session_state["selected_document_id"] == selected
    assert any(x.value == "new-opened.png" for x in app.header)


def test_library_batches_authenticated_statuses_for_each_page(automation_client, monkeypatch):
    client = automation_client
    for _ in range(11):
        upload(client)
    # SQLite timestamp resolution can tie; use the API's deterministic page order.
    identifiers = [x["id"] for x in client.get("/api/workspace/documents").json()["items"]]
    queue(client, identifiers[0])
    working = queue(client, identifiers[1])["job"]
    claim(client, working["id"])
    calls = []
    app = app_for(client, monkeypatch, calls)

    def assert_page_requests():
        pages = [args for path, args in calls if path == "/api/workspace/documents"]
        batches = [args for path, args in calls if path == "/api/platform/document-statuses"]
        assert pages and len(batches) == len(pages)
        for page, batch in zip(pages, batches, strict=True):
            expected = client.get("/api/workspace/documents", params=page["params"]).json()
            assert batch["params"]["document_ids"] == [x["id"] for x in expected["items"]]
            assert "X-Automation-Token" not in batch.get("headers", {})

    assert_page_requests()
    statuses = app.dataframe[0].value["Automation"].tolist()
    assert statuses.count("pending") == 1
    assert statuses.count("processing") == 1
    assert statuses.count("Not queued") == 8
    calls.clear()
    button(app, "Next")
    assert not app.exception and app.session_state["history_offset"] == 10
    assert_page_requests()
    assert app.dataframe[0].value["Automation"].tolist() == ["Not queued"]
    calls.clear()
    next(x for x in app.text_input if x.label == "Filename search").set_value("no-match").run()
    assert app.session_state["history_offset"] == 0
    assert not any(path == "/api/platform/document-statuses" for path, _ in calls)
