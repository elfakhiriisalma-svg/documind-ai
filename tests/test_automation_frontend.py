"""Real AppTest controls with isolated API/database resources (not real n8n)."""

import httpx
from streamlit.testing.v1 import AppTest

from backend.app.core.config import PROJECT_ROOT
from tests.test_automation import claim, finish, upload
from tests.test_review_frontend import button

pytest_plugins = ["tests.test_automation"]


def dashboard(client, monkeypatch):
    def request(method, url, **kwargs):
        kwargs.pop("timeout", None)
        return client.request(method, httpx.URL(url).raw_path.decode(), **kwargs)

    monkeypatch.setattr(httpx, "request", request)
    app = AppTest.from_file(str(PROJECT_ROOT / "frontend/app.py")).run(timeout=30)
    assert not app.exception
    return app


def test_default_manual_and_explicit_queue_status_history(automation_client, monkeypatch):
    identifier = upload(automation_client)
    app = dashboard(automation_client, monkeypatch)
    assert app.radio[0].value == "Manual"
    assert automation_client.get("/api/automation/jobs/pending").json()["jobs"] == []
    button(app, "Queue automatic processing")
    job = automation_client.get("/api/automation/jobs/pending").json()["jobs"][0]
    assert job["document_id"] == identifier
    button(app, "Refresh automatic processing status")
    assert any("durably queued" in x.value for x in app.info)
    token = claim(automation_client, job["id"])["lease_token"]
    finish(automation_client, job["id"], token)
    button(app, "Refresh automatic processing status")
    assert any("ready for explicit human review" in x.value for x in app.success)
    button(app, "Show automation history")
    assert any("human_review_required" in x.value for x in app.json)
    assert automation_client.get(f"/api/documents/{identifier}/review").json()["revision"] == 0


def test_automatic_upload_only_queues_and_upload_survives_queue_error(
    automation_client, sample_files, monkeypatch
):
    app = dashboard(automation_client, monkeypatch)
    app.radio[0].set_value("Automatic Processing").run()
    app.file_uploader[0].set_value(("queued.png", sample_files["png"], "image/png")).run()
    button(app, "Upload document")
    jobs = automation_client.get("/api/automation/jobs/pending").json()["jobs"]
    assert len(jobs) == 1 and jobs[0]["attempts"] == 0
    identifier = jobs[0]["document_id"]
    assert automation_client.get(f"/api/documents/{identifier}/text").json()["status"] == "uploaded"
    actual = httpx.request

    def unavailable(method, url, **kwargs):
        if url.endswith("/queue"):
            return httpx.Response(503, json={"detail": "Automation unavailable"})
        return actual(method, url, **kwargs)

    monkeypatch.setattr(httpx, "request", unavailable)
    app.file_uploader[0].set_value(("retained.png", sample_files["png"], "image/png")).run()
    button(app, "Upload document")
    assert any("Upload was saved" in x.value for x in app.error)
    assert automation_client.get("/api/documents").json()["total"] == 2
