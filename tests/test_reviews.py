"""Workflow, strict corrections, generations, audit and transaction regression tests."""

from unittest.mock import MagicMock, Mock
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from backend.app.db.session import get_db
from backend.app.models.review import DocumentReview, ReviewEvent
from backend.app.services import classifications, extractions, structured_fields
from backend.app.services.text_extraction import ExtractionError
from ml.model import ClassificationError
from tests.test_fields_api import ready_fields_document


def ready_review(client):
    path = ready_fields_document(client)
    assert client.post(path + "/extract-fields").status_code == 200
    return path


def change(client, path, changes, revision=None):
    view = client.get(path + "/review").json()
    if revision is None:
        revision = view["revision"]
    return client.patch(
        path + "/review",
        json={
            "expected_revision": revision,
            "expected_source_fingerprint": view["source_fingerprint"],
            "changes": changes,
        },
    )


def confirm_all(client, path, overrides=None):
    view = client.get(path + "/review").json()
    changes = {field: {"action": "confirm"} for field in view["fields"]}
    changes.update(overrides or {})
    result = change(client, path, changes, view["revision"])
    assert result.status_code == 200, result.text
    return result.json()


def approve(client, path):
    revision = client.get(path + "/review").json()["revision"]
    return client.post(path + "/review/approve", json={"expected_revision": revision})


def test_opening_is_read_only_and_all_fields_start_unreviewed(
    classification_client, migrated_engine
):
    path = ready_review(classification_client)
    for _ in range(2):
        view = classification_client.get(path + "/review").json()
        assert view["status"] == "pending_review" and view["revision"] == 0
        assert all(item["state"] == "unreviewed" for item in view["fields"].values())
        assert view["reviewer_identity"] is None
    with Session(migrated_engine) as db:
        assert db.scalar(select(func.count()).select_from(DocumentReview)) == 0
        assert db.scalar(select(func.count()).select_from(ReviewEvent)) == 0


def test_draft_can_explicitly_begin_without_confirming(classification_client):
    path = ready_review(classification_client)
    result = change(classification_client, path, {}).json()
    assert result["status"] == "in_review" and result["revision"] == 1
    assert all(item["state"] == "unreviewed" for item in result["fields"].values())
    assert approve(classification_client, path).status_code == 409


def test_correction_addition_clear_unresolved_and_machine_preservation(classification_client):
    client = classification_client
    path = ready_review(client)
    machine = client.get(path + "/fields").json()
    text = client.get(path + "/text").json()
    result = change(
        client,
        path,
        {
            "invoice_number": {"action": "confirm"},
            "total_amount": {
                "action": "correct",
                "value": "2 450,00 MAD",
                "note": "Fictional correction",
            },
            "due_date": {"action": "correct", "value": "November 30, 2026"},
            "customer_name": {"action": "clear"},
            "tax_amount": {"action": "unresolved", "note": "Cannot resolve this field"},
        },
    )
    assert result.status_code == 200, result.text
    view = result.json()
    assert view["status"] == "needs_review" and view["revision"] == 1
    assert view["effective_values"]["total_amount"] == "2450.00"
    assert view["effective_values"]["due_date"] == "2026-11-30"
    assert view["fields"]["customer_name"]["state"] == "cleared"
    assert view["fields"]["tax_amount"]["state"] == "unresolved"
    assert view["fields"]["total_amount"]["machine_value"] == "2500"
    assert client.get(path + "/fields").json() == machine
    assert client.get(path + "/text").json() == text
    assert approve(client, path).status_code == 409
    history = client.get(path + "/review/history?limit=100").json()
    event = next(item for item in history["items"] if item["field"] == "total_amount")
    assert event["previous"]["value"] == "2500" and event["new"]["value"] == "2450.00"
    assert event["revision"] == 1 and event["note"] == "Fictional correction"


def test_explicit_approval_absent_optional_fields_and_reopen(classification_client):
    client = classification_client
    path = ready_review(client)
    assert approve(client, path).status_code == 409
    draft = confirm_all(client, path)
    assert draft["status"] == "in_review" and draft["fields"]["due_date"]["value"] is None
    approved = approve(client, path)
    assert approved.status_code == 200 and approved.json()["status"] == "approved"
    assert approved.json()["approved_at"] and approved.json()["revision"] == 2
    assert change(client, path, {}).status_code == 409
    assert approve(client, path).status_code == 409
    reopened = client.post(path + "/review/reopen", json={"expected_revision": 2})
    assert reopened.json()["status"] == "in_review" and reopened.json()["approved_at"] is None
    result = change(
        client, path, {"supplier_name": {"action": "correct", "value": "Éditions Cèdre"}}
    )
    assert result.json()["effective_values"]["supplier_name"] == "Éditions Cèdre"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("invoice_date", "03/04/2026"),
        ("due_date", "31/02/2026"),
        ("total_amount", "1,250"),
        ("total_amount", 2450.0),
        ("total_amount", "NaN"),
        ("total_amount", "25OO MAD"),
        ("total_amount", "2450.00 USD"),
        ("currency", "$"),
        ("customer_name", {"nested": "invalid"}),
        ("supplier_name", "a\x00b"),
        ("supplier_name", ""),
        ("invoice_number", "x" * 129),
        ("invented_key", "value"),
    ],
)
def test_invalid_corrections_leave_no_review_or_events(classification_client, field, value):
    path = ready_review(classification_client)
    response = change(classification_client, path, {field: {"action": "correct", "value": value}})
    assert response.status_code == 422, response.text
    assert classification_client.get(path + "/review").json()["revision"] == 0
    assert classification_client.get(path + "/review/history").json()["total"] == 0


@pytest.mark.parametrize(
    "body",
    [
        {"changes": {}},
        {"expected_revision": -1},
        {"expected_revision": 0, "unexpected": True},
        {"expected_revision": 0, "changes": {"total_amount": {"action": "confirm", "value": None}}},
        {"expected_revision": 0, "changes": {"total_amount": {"action": "correct", "value": None}}},
        {"expected_revision": 0, "changes": {"supplier_name": {"action": "clear", "extra": "no"}}},
    ],
)
def test_requests_require_explicit_valid_revision_and_actions(classification_client, body):
    path = ready_review(classification_client)
    assert classification_client.patch(path + "/review", json=body).status_code == 422


def test_revision_conflicts_never_overwrite_changes(classification_client):
    path = ready_review(classification_client)
    first = change(
        classification_client, path, {"customer_name": {"action": "correct", "value": "Ada"}}, 0
    )
    assert first.status_code == 200
    old = change(
        classification_client, path, {"customer_name": {"action": "correct", "value": "Nora"}}, 0
    )
    assert old.status_code == 409
    assert (
        classification_client.get(path + "/review").json()["effective_values"]["customer_name"]
        == "Ada"
    )
    assert (
        classification_client.post(
            path + "/review/approve", json={"expected_revision": 0}
        ).status_code
        == 409
    )


def test_reprocessing_makes_review_stale_and_keeps_all_generations(
    classification_client, migrated_engine
):
    client = classification_client
    path = ready_review(client)
    confirm_all(client, path, {"total_amount": {"action": "correct", "value": "2450.00"}})
    assert approve(client, path).status_code == 200
    old = client.get(path + "/review").json()
    assert client.post(path + "/extract-fields?reprocess=true").status_code == 200
    stale = client.get(path + "/review").json()
    assert (
        stale["stale"]
        and stale["status"] == "needs_review"
        and stale["stored_status"] == "approved"
    )
    assert stale["effective_values"]["total_amount"] == "2500"
    assert stale["reviewed_values"]["total_amount"] == "2450.00"
    assert approve(client, path).status_code == 409 and change(client, path, {}).status_code == 409
    assert (
        client.post(
            path + "/review/reopen", json={"expected_revision": old["revision"]}
        ).status_code
        == 409
    )
    reset = client.post(
        path + "/review/reopen",
        json={"expected_revision": old["revision"], "reset_for_current_source": True},
    )
    assert reset.status_code == 200, reset.text
    current = reset.json()
    assert current["generation"] == 2 and current["revision"] == old["revision"] + 1
    assert not current["stale"] and current["reviewed_values"] == {}
    assert all(item["state"] == "unreviewed" for item in current["fields"].values())
    history = client.get(path + "/review/history?limit=100").json()
    assert len(history["generations"]) == 2
    assert history["generations"][1]["field_reviews"]["total_amount"]["value"] == "2450.00"
    with Session(migrated_engine) as db:
        assert db.scalar(select(func.count()).select_from(DocumentReview)) == 2


@pytest.mark.parametrize("stage", ["ocr", "classifier", "fields"])
def test_failed_upstream_reprocess_retains_approved_review(
    classification_client, monkeypatch, stage
):
    client = classification_client
    path = ready_review(client)
    confirm_all(client, path)
    approve(client, path)
    before = client.get(path + "/review").json()
    if stage == "ocr":
        monkeypatch.setattr(
            extractions, "extract_text", Mock(side_effect=ExtractionError("test", "Safe error"))
        )
        endpoint = "extract"
    elif stage == "classifier":
        monkeypatch.setattr(
            classifications,
            "load_current",
            Mock(side_effect=ClassificationError("test", "Safe error")),
        )
        endpoint = "classify"
    else:
        monkeypatch.setattr(
            structured_fields, "extract_fields", Mock(side_effect=RuntimeError("test"))
        )
        endpoint = "extract-fields"
    assert client.post(path + f"/{endpoint}?reprocess=true").status_code >= 400
    assert client.get(path + "/review").json() == before


@pytest.mark.parametrize("stage", ["flush", "commit"])
def test_review_transaction_failure_rolls_back_audit_and_values(
    classification_client, monkeypatch, stage
):
    path = ready_review(classification_client)
    view = classification_client.get(path + "/review").json()
    with monkeypatch.context() as scoped:
        scoped.setattr(
            Session,
            stage,
            Mock(side_effect=OperationalError("private SQL", {}, Exception("secret"))),
        )
        response = classification_client.patch(
            path + "/review",
            json={
                "expected_revision": 0,
                "expected_source_fingerprint": view["source_fingerprint"],
                "changes": {"customer_name": {"action": "correct", "value": "Ada"}},
            },
        )
    assert response.status_code == 503 and "secret" not in response.text
    assert classification_client.get(path + "/review").json()["revision"] == 0
    assert classification_client.get(path + "/review/history").json()["total"] == 0


def test_unsupported_missing_prerequisites_missing_document_and_history(
    document_client, sample_files
):
    doc = document_client.post(
        "/api/documents", files={"file": ("empty.png", sample_files["png"])}
    ).json()
    path = f"/api/documents/{doc['id']}"
    assert document_client.get(path + "/review").status_code == 409
    assert document_client.get(path + "/review/history").json()["total"] == 0
    for endpoint in ("review", "review/history", "export/json", "export/csv"):
        assert document_client.get(f"/api/documents/{uuid4()}/{endpoint}").status_code == 404
        assert document_client.get(f"/api/documents/invalid/{endpoint}").status_code == 422


def test_database_outage_has_sanitized_error(document_client):
    db = MagicMock(spec=Session)
    db.scalar.side_effect = OperationalError("private SQL", {}, Exception("secret"))
    document_client.app.dependency_overrides[get_db] = lambda: db
    response = document_client.get(f"/api/documents/{uuid4()}/review")
    assert response.status_code == 503 and "secret" not in response.text


def test_clearing_previous_human_value_keeps_its_audit_history(classification_client):
    path = ready_review(classification_client)
    change(
        classification_client, path, {"customer_name": {"action": "correct", "value": "Ada Vale"}}
    )
    result = change(classification_client, path, {"customer_name": {"action": "clear"}}).json()
    assert result["effective_values"]["customer_name"] is None
    assert result["fields"]["customer_name"]["state"] == "cleared"
    events = classification_client.get(path + "/review/history?limit=100").json()["items"]
    cleared = next(item for item in events if item["field"] == "customer_name")
    assert cleared["previous"]["value"] == "Ada Vale" and cleared["new"]["value"] is None


@pytest.mark.parametrize("stage", ["ocr", "classifier"])
def test_successful_upstream_change_retains_history_but_invalidates_review(
    classification_client,
    monkeypatch,
    stage,
):
    from backend.app.services.text_extraction import TextResult
    from ml.model import Prediction

    path = ready_review(classification_client)
    confirm_all(classification_client, path)
    approve(classification_client, path)
    if stage == "ocr":
        monkeypatch.setattr(
            extractions, "extract_text", lambda *args: TextResult("Changed text", "digital", 1, 0)
        )
        endpoint = "extract"
    else:
        monkeypatch.setattr(
            classifications,
            "predict",
            lambda *args: Prediction("unknown", "invoice", 0.2, "needs_review", "low_confidence"),
        )
        endpoint = "classify"
    assert classification_client.post(path + f"/{endpoint}?reprocess=true").status_code == 200
    view = classification_client.get(path + "/review").json()
    assert view["stale"] and not view["source_available"] and view["effective_values"] is None
    assert classification_client.get(path + "/review/history").json()["total"] > 0
    assert classification_client.get(path + "/export/json?approved=true").status_code == 409


def test_first_draft_is_bound_to_the_source_seen_by_the_reviewer(classification_client):
    path = ready_review(classification_client)
    opened = classification_client.get(path + "/review").json()
    classification_client.post(path + "/extract-fields?reprocess=true")
    response = classification_client.patch(
        path + "/review",
        json={
            "expected_revision": 0,
            "expected_source_fingerprint": opened["source_fingerprint"],
            "changes": {"total_amount": {"action": "confirm"}},
        },
    )
    assert response.status_code == 409
    assert classification_client.get(path + "/review").json()["revision"] == 0


def test_amount_correction_requires_currency_but_both_can_be_supplied_together(
    classification_client,
):
    client = classification_client
    path = ready_review(client)
    assert change(client, path, {"currency": {"action": "clear"}}).status_code == 200
    assert (
        change(
            client, path, {"total_amount": {"action": "correct", "value": "2450.00"}}
        ).status_code
        == 422
    )
    response = change(
        client,
        path,
        {
            "total_amount": {"action": "correct", "value": "2450.00"},
            "currency": {"action": "correct", "value": "EUR"},
        },
    )
    assert response.status_code == 200 and response.json()["effective_values"]["currency"] == "EUR"


def test_review_actions_do_not_rerun_any_processing_stage(classification_client, monkeypatch):
    path = ready_review(classification_client)
    forbidden = Mock(side_effect=AssertionError("Review must not repeat processing"))
    monkeypatch.setattr(extractions, "extract_text", forbidden)
    monkeypatch.setattr(classifications, "load_current", forbidden)
    monkeypatch.setattr(structured_fields, "extract_fields", forbidden)
    confirm_all(classification_client, path)
    assert approve(classification_client, path).status_code == 200
    assert classification_client.get(path + "/export/json?approved=true").status_code == 200
    forbidden.assert_not_called()
