"""Read-only totals, literal server filters, review currentness and bounded pages."""

from uuid import UUID

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.models.document import Document
from backend.app.models.review import ReviewEvent
from tests.test_reviews import approve, confirm_all, ready_review


def test_empty_summary_and_library_are_truthful(document_client):
    summary = document_client.get("/api/workspace/summary").json()
    assert summary["total_documents"] == summary["approved_documents"] == 0
    assert summary["categories"] == summary["review_statuses"] == {}
    assert document_client.get("/api/workspace/documents").json() == {
        "items": [],
        "total": 0,
        "limit": 20,
        "offset": 0,
    }


def test_literal_search_filters_and_pagination(document_client, migrated_engine, sample_files):
    identifiers = []
    for name in ("Invoice_100%.png", "InvoiceX100Y.png", "contrat.png"):
        identifiers.append(
            document_client.post(
                "/api/documents", files={"file": (name, sample_files["png"], "image/png")}
            ).json()["id"]
        )
    with Session(migrated_engine) as db:
        doc = db.get(Document, UUID(identifiers[0]))
        doc.status, doc.classification_category, doc.classification_status = (
            "processed",
            "invoice",
            "classified",
        )
        db.commit()
    page = document_client.get("/api/workspace/documents", params={"q": "_100%"}).json()
    assert page["total"] == 1 and page["items"][0]["id"] == identifiers[0]
    assert page["items"][0]["review_status"] == "not_ready"
    assert "extracted_text" not in page["items"][0] and "automation_status" not in page["items"][0]
    assert (
        document_client.get(
            "/api/workspace/documents?category=invoice&ocr_status=processed"
        ).json()["total"]
        == 1
    )
    first = document_client.get("/api/workspace/documents?limit=1").json()
    second = document_client.get("/api/workspace/documents?limit=1&offset=1").json()
    assert first["total"] == second["total"] == 3
    assert first["items"][0]["id"] != second["items"][0]["id"]
    assert (
        document_client.get("/api/workspace/documents?category=unclassified").json()["total"] == 2
    )


@pytest.mark.parametrize(
    "query",
    [
        "limit=101",
        "offset=-1",
        "category=made_up",
        "review_status=made_up",
        "ocr_status=ready",
        "q=" + "x" * 256,
    ],
)
def test_workspace_rejects_invalid_filters(document_client, query):
    assert document_client.get("/api/workspace/documents?" + query).status_code == 422


def test_stale_approval_is_never_counted_current_and_gets_do_not_write_reviews(
    classification_client, migrated_engine
):
    client = classification_client
    approved_path, pending_path = ready_review(client), ready_review(client)
    confirm_all(client, approved_path)
    assert approve(client, approved_path).status_code == 200
    with Session(migrated_engine) as db:
        events_before = db.scalar(select(func.count()).select_from(ReviewEvent))
    summary = client.get("/api/workspace/summary").json()
    assert summary["total_documents"] == summary["processed_documents"] == 2
    assert summary["approved_documents"] == summary["waiting_for_review"] == 1
    assert client.get("/api/workspace/documents?review_status=approved").json()["total"] == 1
    client.post(approved_path + "/extract-fields?reprocess=true")
    assert client.get("/api/workspace/summary").json()["approved_documents"] == 0
    page = client.get("/api/workspace/documents?review_status=stale&limit=1").json()
    assert page["total"] == 1 and page["items"][0]["id"] == approved_path.rsplit("/", 1)[1]
    assert client.get(pending_path + "/review").json()["revision"] == 0
    with Session(migrated_engine) as db:
        assert db.scalar(select(func.count()).select_from(ReviewEvent)) == events_before
