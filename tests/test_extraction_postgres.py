"""Real PostgreSQL result persistence and row-lock concurrency, independent of Tesseract."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.db.session import get_db
from backend.app.main import create_app
from backend.app.models.document import Document
from backend.app.services import extractions
from backend.app.services.identity import require_user
from tests.extraction_samples import sample_pdf

pytestmark = pytest.mark.integration


def build_app(engine, settings):
    app = create_app()
    app.dependency_overrides[require_user] = lambda: None

    def database():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = database
    app.dependency_overrides[get_settings] = lambda: settings
    return app


def test_postgres_extraction_survives_application_and_pool_restart(postgres_engine, test_settings):
    engine = postgres_engine
    with TestClient(build_app(engine, test_settings)) as client:
        document = client.post(
            "/api/documents",
            files={"file": ("persist.pdf", sample_pdf([("digital", "PostgreSQL text")]))},
        ).json()
        response = client.post(f"/api/documents/{document['id']}/extract")
        assert response.status_code == 200
        result = response.json()

    with Session(engine) as session:
        record = session.get(Document, UUID(document["id"]))
        assert record.extracted_text == "PostgreSQL text"
        assert record.extracted_at.tzinfo is not None
        assert record.extraction_method == "digital"
    engine.dispose()
    with TestClient(build_app(engine, test_settings)) as restarted:
        stored = restarted.get(f"/api/documents/{document['id']}/text").json()
        assert stored["extracted_text"] == result["extracted_text"]
        assert stored["extracted_at"] == result["extracted_at"]
        assert stored["cached"] is True


def test_simultaneous_extraction_requests_use_postgres_nowait_lock(
    postgres_engine, test_settings, monkeypatch
):
    entered = Event()
    release = Event()
    real_extract = extractions.extract_text

    def pause_processor(*args):
        entered.set()
        assert release.wait(timeout=10), "Test did not release the extraction worker."
        return real_extract(*args)

    monkeypatch.setattr(extractions, "extract_text", pause_processor)
    with TestClient(build_app(postgres_engine, test_settings)) as client:
        document = client.post(
            "/api/documents",
            files={"file": ("lock.pdf", sample_pdf([("digital", "Locked document")]))},
        ).json()
        path = f"/api/documents/{document['id']}/extract"
        with ThreadPoolExecutor(max_workers=1) as workers:
            first = workers.submit(client.post, path)
            try:
                assert entered.wait(timeout=10)
                second = client.post(path)
                assert second.status_code == 409, second.text
                assert "already being processed" in second.json()["detail"]
            finally:
                release.set()
            assert first.result(timeout=10).status_code == 200
