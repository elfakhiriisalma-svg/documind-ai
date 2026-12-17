"""Opt-in PostgreSQL verification; no implicit connection to the developer database."""

from uuid import UUID

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.db.base import Base
from backend.app.db.session import get_db
from backend.app.main import create_app
from backend.app.models.document import Document
from backend.app.services.identity import require_user

pytestmark = pytest.mark.integration


def test_postgres_migration_upload_and_persistence(postgres_engine, sample_files, test_settings):
    engine = postgres_engine
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT 1")) == 1
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
        columns = {
            column["name"]: column for column in inspect(connection).get_columns("documents")
        }
        assert columns["created_at"]["type"].timezone is True

    def build_app():
        application = create_app()
        application.dependency_overrides[require_user] = lambda: None

        def override_db():
            with Session(engine) as session:
                yield session

        application.dependency_overrides[get_db] = override_db
        application.dependency_overrides[get_settings] = lambda: test_settings
        return application

    with TestClient(build_app()) as client:
        response = client.post(
            "/api/documents",
            files={"file": ("postgres-check.pdf", sample_files["pdf"], "application/pdf")},
        )
        assert response.status_code == 201, response.text
        document = response.json()

    with Session(engine) as session:
        stored = session.get(Document, UUID(document["id"]))
        assert stored is not None
        assert stored.original_filename == "postgres-check.pdf"
        assert stored.created_at.tzinfo is not None
    assert (test_settings.upload_directory / document["stored_path"]).read_bytes() == sample_files[
        "pdf"
    ]

    # New application and a new connection pool must see committed records.
    engine.dispose()
    with TestClient(build_app()) as restarted_client:
        assert restarted_client.get(f"/api/documents/{document['id']}").json() == document
        assert restarted_client.get("/api/documents").json()["total"] == 1
