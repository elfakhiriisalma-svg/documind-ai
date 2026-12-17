"""Native PostgreSQL human audit durability, JSONB, constraints and concurrency."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, inspect, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session

from backend.app.models.review import DocumentReview, ReviewEvent
from backend.app.services import reviews
from tests.test_extraction_postgres import build_app
from tests.test_reviews import approve, confirm_all, ready_review

pytestmark = pytest.mark.integration


def test_native_review_audit_and_approved_export_survive_restart(
    postgres_engine,
    test_settings,
    trained_model,
):
    test_settings.classification_model_dir = trained_model[0]
    with TestClient(build_app(postgres_engine, test_settings)) as client:
        path = ready_review(client)
        machine = client.get(path + "/fields").json()
        confirm_all(
            client,
            path,
            {
                "total_amount": {
                    "action": "correct",
                    "value": "2450.00",
                    "note": "Synthetic example",
                }
            },
        )
        assert approve(client, path).status_code == 200
        before = client.get(path + "/review").json()
        history = client.get(path + "/review/history?limit=100").json()
    with Session(postgres_engine) as db:
        stored = db.scalar(select(DocumentReview))
        assert stored.approved_at.tzinfo and stored.updated_at.tzinfo
        assert stored.machine_snapshot["data"]["total_amount"] == "2500"
        assert stored.field_reviews["total_amount"]["value"] == "2450.00"
        events = db.scalars(select(ReviewEvent)).all()
        assert len(events) == history["total"] and all(event.created_at.tzinfo for event in events)
    columns = inspect(postgres_engine).get_columns("document_reviews")
    assert isinstance(next(c["type"] for c in columns if c["name"] == "machine_snapshot"), JSONB)
    postgres_engine.dispose()
    with TestClient(build_app(postgres_engine, test_settings)) as restarted:
        assert restarted.get(path + "/review").json() == before
        assert restarted.get(path + "/fields").json() == machine
        assert restarted.get(path + "/review/history?limit=100").json() == history
        assert (
            restarted.get(path + "/export/json?approved=true").json()["effective_fields"][
                "total_amount"
            ]
            == "2450.00"
        )


def test_native_simultaneous_edits_and_stale_revisions_are_rejected(
    postgres_engine,
    test_settings,
    trained_model,
    monkeypatch,
):
    test_settings.classification_model_dir = trained_model[0]
    entered, release = Event(), Event()
    actual = reviews.normalize_correction

    def pause(*args):
        entered.set()
        assert release.wait(timeout=15)
        return actual(*args)

    monkeypatch.setattr(reviews, "normalize_correction", pause)
    with TestClient(build_app(postgres_engine, test_settings)) as client:
        path = ready_review(client)
        body = {
            "expected_revision": 0,
            "expected_source_fingerprint": client.get(path + "/review").json()[
                "source_fingerprint"
            ],
            "changes": {"customer_name": {"action": "correct", "value": "Ada Vale"}},
        }
        with ThreadPoolExecutor(max_workers=1) as worker:
            first = worker.submit(client.patch, path + "/review", json=body)
            try:
                assert entered.wait(timeout=15)
                assert client.patch(path + "/review", json=body).status_code == 409
                assert client.post(path + "/extract-fields?reprocess=true").status_code == 409
            finally:
                release.set()
            assert first.result(timeout=15).status_code == 200
        assert client.patch(path + "/review", json=body).status_code == 409
        result = client.get(path + "/review").json()
        assert result["revision"] == 1 and result["effective_values"]["customer_name"] == "Ada Vale"
    with Session(postgres_engine) as db:
        assert db.scalar(select(func.count()).select_from(DocumentReview)) == 1
        assert (
            db.scalar(
                select(func.count())
                .select_from(ReviewEvent)
                .where(ReviewEvent.field == "customer_name")
            )
            == 1
        )


def test_native_stale_generation_preserves_old_approved_values(
    postgres_engine,
    test_settings,
    trained_model,
):
    test_settings.classification_model_dir = trained_model[0]
    with TestClient(build_app(postgres_engine, test_settings)) as client:
        path = ready_review(client)
        confirm_all(client, path, {"total_amount": {"action": "correct", "value": "2450.00"}})
        approve(client, path)
        client.post(path + "/extract-fields?reprocess=true")
        view = client.get(path + "/review").json()
        assert view["stale"] and view["effective_values"]["total_amount"] == "2500"
        result = client.post(
            path + "/review/reopen",
            json={"expected_revision": view["revision"], "reset_for_current_source": True},
        )
        assert result.status_code == 200 and result.json()["generation"] == 2
        assert client.get(path + "/export/json?approved=true").status_code == 409
    with Session(postgres_engine) as db:
        rows = db.scalars(select(DocumentReview).order_by(DocumentReview.generation)).all()
        assert len(rows) == 2 and rows[0].status == "approved"
        assert rows[0].field_reviews["total_amount"]["value"] == "2450.00"
        assert rows[1].field_reviews == {}
