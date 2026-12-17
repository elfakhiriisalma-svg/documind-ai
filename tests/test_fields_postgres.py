"""Real JSONB durability and cross-stage PostgreSQL NOWAIT locking."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session

from backend.app.models.document import Document
from backend.app.services import structured_fields
from tests.test_extraction_postgres import build_app
from tests.test_fields_api import ready_fields_document

pytestmark = pytest.mark.integration


def test_jsonb_fields_persist_across_pool_and_application_restart(
    postgres_engine,
    test_settings,
    trained_model,
):
    test_settings.classification_model_dir = trained_model[0]
    with TestClient(build_app(postgres_engine, test_settings)) as client:
        path = ready_fields_document(client)
        result = client.post(path + "/extract-fields")
        assert result.status_code == 200, result.text
        before = client.get(path + "/fields").json()
    with Session(postgres_engine) as db:
        row = db.get(Document, UUID(path.rsplit("/", 1)[1]))
        assert row.fields_payload["data"]["total_amount"] == "2500"
        assert row.fields_payload["data"]["invoice_date"] == "2026-10-28"
        assert row.fields_extracted_at.tzinfo is not None
        assert row.extracted_text and row.classification_category == "invoice"
    column = next(
        item
        for item in inspect(postgres_engine).get_columns("documents")
        if item["name"] == "fields_payload"
    )
    assert isinstance(column["type"], JSONB)
    postgres_engine.dispose()
    with TestClient(build_app(postgres_engine, test_settings)) as restarted:
        assert restarted.get(path + "/fields").json() == before
        assert restarted.post(path + "/extract-fields").json() == before


def test_structured_requests_lock_against_all_three_processing_stages(
    postgres_engine,
    test_settings,
    trained_model,
    monkeypatch,
):
    test_settings.classification_model_dir = trained_model[0]
    entered, release = Event(), Event()
    original = structured_fields.extract_fields

    def delayed(*args):
        entered.set()
        assert release.wait(timeout=15)
        return original(*args)

    monkeypatch.setattr(structured_fields, "extract_fields", delayed)
    with TestClient(build_app(postgres_engine, test_settings)) as client:
        path = ready_fields_document(client)
        with ThreadPoolExecutor(max_workers=1) as workers:
            first = workers.submit(client.post, path + "/extract-fields")
            try:
                assert entered.wait(timeout=15)
                for endpoint in ("extract-fields", "extract", "classify"):
                    response = client.post(path + f"/{endpoint}?reprocess=true")
                    assert response.status_code == 409, response.text
            finally:
                release.set()
            assert first.result(timeout=15).status_code == 200
