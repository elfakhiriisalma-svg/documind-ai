"""Real service reuse, scoped auth, durable checkpoints and bounded worker attempts."""

from datetime import datetime, timedelta, timezone
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from pydantic import SecretStr
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from backend.app.models.automation import AutomationJob
from backend.app.services import automation, classifications, extractions, structured_fields
from backend.app.services.text_extraction import ExtractionError
from tests.extraction_samples import sample_pdf
from tests.test_reviews import approve, confirm_all, ready_review

TOKEN = "unit-tests-only-automation-capability-123456789"


@pytest.fixture
def automation_client(classification_client, test_settings, monkeypatch):
    test_settings.automation_token = SecretStr(TOKEN)
    test_settings.automation_retry_seconds = 1
    classification_client.headers["X-Automation-Token"] = TOKEN
    monkeypatch.setenv("AUTOMATION_TOKEN", TOKEN)
    return classification_client


def upload(client, text=None):
    text = (
        text
        or "INVOICE\nInvoice Number: AUTO-101\nCompany: Atlas Technologies\n"
        "Date: 28/10/2026\nTotal: 2500 MAD"
    )
    response = client.post(
        "/api/documents", files={"file": ("automatic.pdf", sample_pdf([("digital", text)]))}
    )
    assert response.status_code == 201
    return response.json()["id"]


def queue(client, document_id):
    result = client.post(f"/api/automation/documents/{document_id}/queue")
    assert result.status_code == 200, result.text
    return result.json()


def claim(client, job_id):
    result = client.post(f"/api/automation/jobs/{job_id}/claim", json={"worker_id": "test-worker"})
    assert result.status_code == 200, result.text
    return result.json()


def stage(client, job_id, token, name):
    return client.post(f"/api/automation/jobs/{job_id}/steps/{name}", json={"lease_token": token})


def finish(client, job_id, token):
    results = []
    for name in ("extract", "classify"):
        response = stage(client, job_id, token, name)
        assert response.status_code == 200 and response.json()["ok"], response.text
        results.append(response.json())
    if results[-1]["allow_fields"]:
        response = stage(client, job_id, token, "fields")
        assert response.status_code == 200 and response.json()["ok"], response.text
    result = stage(client, job_id, token, "complete")
    assert result.status_code == 200 and result.json()["ok"], result.text
    return result.json()


def expire(migrated_engine, job_id, *, lease=False):
    with Session(migrated_engine) as db:
        job = db.get(AutomationJob, UUID(job_id))
        if lease:
            job.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        else:
            job.next_attempt_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()


def test_queue_is_explicit_durable_and_idempotent(automation_client):
    client = automation_client
    identifier = upload(client)
    assert client.get("/api/automation/jobs/pending").json()["jobs"] == []
    first = queue(client, identifier)
    second = queue(client, identifier)
    assert first["created"] and not second["created"] and first["job"]["id"] == second["job"]["id"]
    assert first["job"]["status"] == "pending" and first["job"]["attempts"] == 0
    assert client.get(f"/api/documents/{identifier}/text").json()["status"] == "uploaded"
    metadata = client.get("/api/automation/jobs/pending").json()
    assert len(metadata["jobs"]) == 1
    assert "lease_hash" not in str(metadata) and "lease_token" not in str(metadata)
    assert "extracted_text" not in str(metadata) and "2500 MAD" not in str(metadata)


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/jobs/pending", None),
        ("GET", f"/jobs/{uuid4()}", None),
        ("POST", f"/documents/{uuid4()}/queue", None),
        ("POST", f"/jobs/{uuid4()}/claim", {}),
        ("POST", f"/jobs/{uuid4()}/steps/extract", {"lease_token": "x" * 40}),
        ("POST", f"/jobs/{uuid4()}/failure", {"lease_token": "x" * 40}),
        ("POST", f"/jobs/{uuid4()}/retry", None),
        ("GET", f"/jobs/{uuid4()}/history", None),
        ("GET", f"/documents/{uuid4()}/jobs", None),
    ],
)
def test_every_automation_endpoint_requires_the_dedicated_secret(
    automation_client, method, path, body
):
    client = automation_client
    for value in (None, "incorrect"):
        headers = {} if value is None else {"X-Automation-Token": value}
        old = client.headers.pop("X-Automation-Token")
        try:
            response = client.request(method, "/api/automation" + path, headers=headers, json=body)
        finally:
            client.headers["X-Automation-Token"] = old
        assert response.status_code == 401 and TOKEN not in response.text


def test_missing_private_configuration_fails_closed(automation_client, test_settings):
    test_settings.automation_token = SecretStr("")
    assert automation_client.get("/api/automation/jobs/pending").status_code == 503


def test_complete_workflow_uses_real_digital_extraction_ml_and_rules(automation_client):
    client = automation_client
    identifier = upload(client)
    job = queue(client, identifier)["job"]
    claimed = claim(client, job["id"])
    assert claimed["claimed"] and claimed["lease_token"]
    assert not claim(client, job["id"])["claimed"]
    result = finish(client, job["id"], claimed["lease_token"])
    assert result["job"]["status"] == "ready_for_review"
    assert result["job"]["completed_steps"] == ["extract", "classify", "fields"]
    assert (
        client.get(f"/api/documents/{identifier}/fields").json()["data"]["total_amount"] == "2500"
    )
    assert client.get(f"/api/documents/{identifier}/review").json()["revision"] == 0
    assert queue(client, identifier)["job"]["id"] == job["id"]
    history = client.get(f"/api/automation/jobs/{job['id']}/history").json()["items"]
    assert len(history) == 6 and history[0]["code"] == "human_review_required"


def test_unknown_is_not_an_error_and_never_gets_fabricated_fields(automation_client):
    identifier = upload(automation_client, "ABC 123")
    job_id = queue(automation_client, identifier)["job"]["id"]
    token = claim(automation_client, job_id)["lease_token"]
    result = finish(automation_client, job_id, token)
    assert result["job"]["status"] == "needs_review" and result["job"]["attempts"] == 1
    assert result["job"]["completed_steps"] == ["extract", "classify"]
    assert automation_client.get(f"/api/documents/{identifier}/fields").json()["data"] is None


def test_ambiguous_fields_preserve_warnings(automation_client):
    identifier = upload(
        automation_client,
        "INVOICE\nInvoice Number: AUTO-X\nCompany: Atlas Technologies\n"
        "Date: 28/10/2026\nTotal: 100 MAD\nTotal: 200 MAD",
    )
    job_id = queue(automation_client, identifier)["job"]["id"]
    token = claim(automation_client, job_id)["lease_token"]
    assert finish(automation_client, job_id, token)["job"]["status"] == "needs_review"
    fields = automation_client.get(f"/api/documents/{identifier}/fields").json()
    assert fields["review_required"] and fields["data"]["total_amount"] is None


def test_repeated_stages_use_checkpoints_and_preserve_approved_reviews(
    automation_client, monkeypatch
):
    client = automation_client
    path = ready_review(client)
    confirm_all(client, path, {"total_amount": {"action": "correct", "value": "2450.00"}})
    approve(client, path)
    before_review = client.get(path + "/review").json()
    before_machine = client.get(path + "/fields").json()
    forbidden = Mock(
        side_effect=AssertionError("Cached machine services must not rerun algorithms")
    )
    monkeypatch.setattr(extractions, "extract_text", forbidden)
    monkeypatch.setattr(classifications, "load_current", forbidden)
    monkeypatch.setattr(structured_fields, "extract_fields", forbidden)
    identifier = path.rsplit("/", 1)[1]
    job_id = queue(client, identifier)["job"]["id"]
    token = claim(client, job_id)["lease_token"]
    finish(client, job_id, token)
    assert stage(client, job_id, token, "extract").json()["ok"]
    assert client.get(path + "/review").json() == before_review
    assert client.get(path + "/fields").json() == before_machine
    forbidden.assert_not_called()


def test_leases_expire_and_old_worker_cannot_write(automation_client, migrated_engine):
    identifier = upload(automation_client)
    job_id = queue(automation_client, identifier)["job"]["id"]
    first = claim(automation_client, job_id)
    expire(migrated_engine, job_id, lease=True)
    second = claim(automation_client, job_id)
    assert second["claimed"] and second["job"]["attempts"] == 2
    assert second["lease_token"] != first["lease_token"]
    assert stage(automation_client, job_id, first["lease_token"], "extract").status_code == 409
    assert (
        finish(automation_client, job_id, second["lease_token"])["job"]["status"]
        == "ready_for_review"
    )


def test_retry_resumes_after_saved_ocr_and_does_not_repeat_it(
    automation_client, migrated_engine, monkeypatch
):
    client = automation_client
    identifier = upload(client)
    job_id = queue(client, identifier)["job"]["id"]
    token = claim(client, job_id)["lease_token"]
    assert stage(client, job_id, token, "extract").json()["ok"]
    before = client.get(f"/api/documents/{identifier}/text").json()
    with monkeypatch.context() as scoped:
        scoped.setattr(
            classifications,
            "load_current",
            Mock(
                side_effect=classifications.ClassificationError(
                    "model_missing", "Safe missing model"
                )
            ),
        )
        result = stage(client, job_id, token, "classify").json()
    assert not result["ok"] and result["job"]["status"] == "retry_pending"
    assert result["job"]["current_step"] == "classify"
    assert not claim(client, job_id)["claimed"]
    expire(migrated_engine, job_id)
    new_token = claim(client, job_id)["lease_token"]
    monkeypatch.setattr(
        automation,
        "process_document",
        Mock(side_effect=AssertionError("Checkpoint must skip OCR service")),
    )
    assert finish(client, job_id, new_token)["job"]["status"] == "ready_for_review"
    assert client.get(f"/api/documents/{identifier}/text").json() == before


def test_permanent_failure_and_manual_retry_are_bounded(
    automation_client, test_settings, monkeypatch
):
    test_settings.automation_max_attempts = 2
    identifier = upload(automation_client)
    job_id = queue(automation_client, identifier)["job"]["id"]
    monkeypatch.setattr(
        extractions,
        "extract_text",
        Mock(side_effect=ExtractionError("invalid_image", "Safe failure", 422)),
    )
    for attempt in (1, 2):
        token = claim(automation_client, job_id)["lease_token"]
        result = stage(automation_client, job_id, token, "extract").json()
        assert result["job"]["status"] == "failed" and result["job"]["attempts"] == attempt
        retry = automation_client.post(f"/api/automation/jobs/{job_id}/retry")
        assert retry.status_code == (200 if attempt == 1 else 409)


def test_source_changes_fail_safely_without_touching_results(automation_client):
    identifier = upload(automation_client)
    job_id = queue(automation_client, identifier)["job"]["id"]
    automation_client.post(f"/api/documents/{identifier}/extract")
    result = claim(automation_client, job_id)
    assert not result["claimed"] and result["job"]["error_code"] == "source_changed"
    assert result["job"]["status"] == "failed"
    new_job = queue(automation_client, identifier)["job"]
    assert new_job["id"] != job_id


def test_failure_reporting_has_no_untrusted_error_text(automation_client, migrated_engine):
    identifier = upload(automation_client)
    job_id = queue(automation_client, identifier)["job"]["id"]
    token = claim(automation_client, job_id)["lease_token"]
    result = automation_client.post(
        f"/api/automation/jobs/{job_id}/failure",
        json={"lease_token": token, "error_code": "worker_interrupted"},
    )
    assert result.json()["job"]["status"] == "retry_pending"
    bad = automation_client.post(
        f"/api/automation/jobs/{job_id}/failure",
        json={"lease_token": token, "error_code": "private document text"},
    )
    assert bad.status_code == 422


def test_stage_commit_failure_rolls_back_machine_and_job_together(automation_client, monkeypatch):
    identifier = upload(automation_client)
    job_id = queue(automation_client, identifier)["job"]["id"]
    token = claim(automation_client, job_id)["lease_token"]
    before = automation_client.get(f"/api/documents/{identifier}/text").json()
    with monkeypatch.context() as scoped:
        scoped.setattr(
            Session,
            "commit",
            Mock(side_effect=OperationalError("private SQL", {}, Exception("secret"))),
        )
        result = stage(automation_client, job_id, token, "extract")
    assert result.status_code == 503 and "secret" not in result.text
    assert automation_client.get(f"/api/documents/{identifier}/text").json() == before
    assert automation_client.get(f"/api/automation/jobs/{job_id}").json()["completed_steps"] == []


def test_bad_identifiers_and_stage_order(automation_client):
    assert automation_client.get(f"/api/automation/jobs/{uuid4()}").status_code == 404
    assert automation_client.get("/api/automation/jobs/not-a-uuid").status_code == 422
    identifier = upload(automation_client)
    job_id = queue(automation_client, identifier)["job"]["id"]
    token = claim(automation_client, job_id)["lease_token"]
    assert stage(automation_client, job_id, token, "classify").status_code == 409
    assert stage(automation_client, job_id, "x" * 40, "extract").status_code == 409


def test_database_unavailable_never_claims_processing_succeeded(automation_client, monkeypatch):
    with monkeypatch.context() as scoped:
        scoped.setattr(
            Session,
            "scalars",
            Mock(side_effect=OperationalError("private SQL", {}, Exception("private password"))),
        )
        result = automation_client.get("/api/automation/jobs/pending")
    assert result.status_code == 503
    assert "private password" not in result.text and TOKEN not in result.text


def test_wrong_lease_cannot_report_failures_or_change_completed_result(automation_client):
    identifier = upload(automation_client)
    job_id = queue(automation_client, identifier)["job"]["id"]
    token = claim(automation_client, job_id)["lease_token"]
    result = automation_client.post(
        f"/api/automation/jobs/{job_id}/failure",
        json={"lease_token": "x" * 40, "error_code": "worker_interrupted"},
    )
    assert result.status_code == 409
    before = finish(automation_client, job_id, token)["job"]
    reported = automation_client.post(
        f"/api/automation/jobs/{job_id}/failure",
        json={"lease_token": token, "error_code": "worker_interrupted"},
    ).json()
    assert reported["ok"] and reported["job"] == before
