"""Isolate backend tests from local .env values and database services."""

import os
from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfWriter
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from backend.app.core.config import Settings, get_settings
from backend.app.db.session import get_db
from backend.app.main import create_app
from backend.app.services.identity import require_admin, require_user
from tests.helpers import migrate


@pytest.fixture(scope="session")
def trained_model(tmp_path_factory):
    from scripts.train_classifier import train

    directory = tmp_path_factory.mktemp("trusted-classifier")
    report = train(output=directory, report_path=None)
    return directory, report


@pytest.fixture
def classification_client(document_client, test_settings, trained_model):
    test_settings.classification_model_dir = trained_model[0]
    return document_client


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("APP_NAME", "DocuMind AI Test")
    get_settings.cache_clear()
    # Inject settings without reading the developer's private .env.
    monkeypatch.setattr("backend.app.main.get_settings", lambda: Settings(_env_file=None))
    application = create_app()
    # Legacy service regressions use an explicit test principal, never a runtime
    # auth bypass. New identity tests use an application with no auth overrides.
    principal = SimpleNamespace(
        id=None, role="admin", name="Legacy test", email="test@example.test"
    )
    application.dependency_overrides[require_user] = lambda: principal
    application.dependency_overrides[require_admin] = lambda: principal
    with TestClient(application) as test_client:
        yield test_client
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def legacy_frontend_principal(monkeypatch):
    # These established UI cases test existing rendering/services. Authentication
    # and ownership are separately exercised without overrides in test_identity.
    monkeypatch.setattr("frontend.identity.ensure_authenticated", lambda url: None)


@pytest.fixture
def sample_files():
    pdf = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.write(pdf)
    files = {"pdf": pdf.getvalue()}
    for format_name, extension in (("PNG", "png"), ("JPEG", "jpg"), ("GIF", "gif")):
        image = BytesIO()
        Image.new("RGB", (16, 16), color="white").save(image, format=format_name)
        files[extension] = image.getvalue()
    return files


@pytest.fixture
def test_settings(tmp_path):
    # Streamlit's dotenv initialization can populate the process environment.
    # Unit tests must not inherit optional machine-specific language settings.
    return Settings(
        _env_file=None,
        app_env="test",
        uploads_dir=tmp_path / "uploads",
        integration_credentials_dir=tmp_path / "private-integrations",
        ocr_additional_language=None,
        ocr_tessdata_dir=None,
    )


@pytest.fixture
def migrated_engine(tmp_path):
    # SQLite is an isolated unit-test resource only; production stays PostgreSQL.
    engine = create_engine(
        f"sqlite:///{(tmp_path / 'metadata.sqlite3').as_posix()}",
        connect_args={"check_same_thread": False},
    )
    migrate(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def document_client(client, migrated_engine, test_settings):
    def override_db():
        with Session(migrated_engine) as session:
            yield session

    client.app.dependency_overrides[get_db] = override_db
    client.app.dependency_overrides[get_settings] = lambda: test_settings
    yield client
    client.app.dependency_overrides.pop(get_db, None)
    client.app.dependency_overrides.pop(get_settings, None)


@pytest.fixture
def postgres_engine():
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip(
            "Set TEST_DATABASE_URL to an isolated PostgreSQL test database to run this test."
        )
    url = make_url(database_url)
    if url.get_backend_name() != "postgresql":
        pytest.fail(
            "TEST_DATABASE_URL must point to PostgreSQL; SQLite is not an integration substitute."
        )

    # A unique schema confines migrations and cleanup to this test's own objects.
    schema = f"documind_test_{uuid4().hex}"
    control_engine = create_engine(url, connect_args={"connect_timeout": 5})
    with control_engine.begin() as connection:
        connection.execute(CreateSchema(schema))
    engine = create_engine(
        url, connect_args={"connect_timeout": 5, "options": f"-csearch_path={schema}"}
    )
    try:
        migrate(engine)
        yield engine
    finally:
        engine.dispose()
        with control_engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
        control_engine.dispose()
