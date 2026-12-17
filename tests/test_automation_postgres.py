"""Native row locks, atomic stage commits and durable job recovery."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from backend.app.models.automation import AutomationJob
from backend.app.models.document import Document
from backend.app.services import automation
from tests.test_automation import TOKEN, claim, finish, queue, stage, upload
from tests.test_extraction_postgres import build_app

pytestmark = pytest.mark.integration


@pytest.fixture
def native_client(postgres_engine, test_settings, trained_model):
    test_settings.automation_token = SecretStr(TOKEN)
    test_settings.classification_model_dir = trained_model[0]
    with TestClient(build_app(postgres_engine, test_settings)) as client:
        client.headers["X-Automation-Token"] = TOKEN
        yield client


def test_native_queue_claim_concurrency_and_restart(native_client, postgres_engine, monkeypatch):
    identifier = upload(native_client)
    job_id = queue(native_client, identifier)["job"]["id"]
    entered, release = Event(), Event()
    actual = automation.signature

    def pause(document):
        entered.set()
        assert release.wait(timeout=15)
        return actual(document)

    with monkeypatch.context() as scoped:
        scoped.setattr(automation, "signature", pause)
        with ThreadPoolExecutor(max_workers=1) as worker:
            first = worker.submit(claim, native_client, job_id)
            try:
                assert entered.wait(timeout=15)
                assert not claim(native_client, job_id)["claimed"]
                assert (
                    native_client.post(f"/api/automation/documents/{identifier}/queue").status_code
                    == 409
                )
            finally:
                release.set()
            claimed = first.result(timeout=15)
    token = claimed["lease_token"]
    assert stage(native_client, job_id, token, "extract").json()["ok"]
    postgres_engine.dispose()
    with Session(postgres_engine) as db:
        saved = db.get(AutomationJob, UUID(job_id))
        assert saved.completed_steps == ["extract"] and saved.attempts == 1
        assert saved.started_at.tzinfo and saved.lease_expires_at.tzinfo
    assert finish(native_client, job_id, token)["job"]["status"] == "ready_for_review"
    assert queue(native_client, identifier)["job"]["id"] == job_id


def test_native_machine_and_checkpoint_rollback_together(
    native_client, postgres_engine, monkeypatch
):
    identifier = upload(native_client)
    job_id = queue(native_client, identifier)["job"]["id"]
    token = claim(native_client, job_id)["lease_token"]
    with monkeypatch.context() as scoped:

        def fail_commit(self):
            raise OperationalError("private SQL", {}, Exception("private connection"))

        scoped.setattr(Session, "commit", fail_commit)
        result = stage(native_client, job_id, token, "extract")
    assert result.status_code == 503 and "private connection" not in result.text
    with Session(postgres_engine) as db:
        assert db.get(Document, UUID(identifier)).extracted_text is None
        assert db.scalar(select(AutomationJob)).completed_steps == []
    assert finish(native_client, job_id, token)["job"]["status"] == "ready_for_review"
