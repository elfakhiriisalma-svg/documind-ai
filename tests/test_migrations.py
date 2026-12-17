"""Exercise upgrade/downgrade and model parity using isolated test resources."""

from uuid import uuid4

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

from backend.app.core.config import PROJECT_ROOT
from backend.app.db.base import Base
from backend.app.models.document import Document
from tests.helpers import migrate


def test_migration_matches_models_and_can_be_reapplied(migrated_engine):
    with migrated_engine.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []

    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    with migrated_engine.begin() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, "base")
    assert "documents" not in inspect(migrated_engine).get_table_names()

    migrate(migrated_engine)
    assert "documents" in inspect(migrated_engine).get_table_names()


def test_milestone_two_records_survive_extraction_migration(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'legacy.sqlite3').as_posix()}")
    document_id = uuid4()
    try:
        migrate(engine, "0001_create_documents")
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO documents "
                    "(id, original_filename, content_type, file_size, stored_path) "
                    "VALUES (:id, 'legacy.pdf', 'application/pdf', 123, 'legacy-storage.pdf')"
                ),
                {"id": document_id.hex},
            )
        migrate(engine)
        with Session(engine) as session:
            document = session.get(Document, document_id)
            assert document.original_filename == "legacy.pdf"
            assert document.stored_path == "legacy-storage.pdf"
            assert document.status == "uploaded"
            assert document.extracted_text is None
            assert document.extracted_at is None
    finally:
        engine.dispose()


def test_extraction_records_survive_classification_upgrade_and_downgrade(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'ocr-legacy.sqlite3').as_posix()}")
    document_id = uuid4()
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    try:
        migrate(engine, "0002_document_extraction")
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO documents (id, original_filename, content_type, file_size, "
                    "stored_path, status, extracted_text, extraction_method, "
                    "page_count, ocr_page_count) "
                    "VALUES (:id, 'prior.png', 'image/png', 456, 'prior.png', 'processed', "
                    "'Preserve original OCR', 'ocr', 1, 1)"
                ),
                {"id": document_id.hex},
            )
        migrate(engine)
        with Session(engine) as db:
            document = db.get(Document, document_id)
            assert document.extracted_text == "Preserve original OCR"
            assert document.classification_status is None
            document.classification_category = "other"
            document.classification_status = "classified"
            db.commit()
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.downgrade(config, "0002_document_extraction")
            assert (
                connection.scalar(text("SELECT extracted_text FROM documents"))
                == "Preserve original OCR"
            )
        migrate(engine)
    finally:
        engine.dispose()


def test_milestone_four_data_survives_field_migration_and_downgrade(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'm4-legacy.sqlite3').as_posix()}")
    document_id = uuid4()
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    try:
        migrate(engine, "0003_document_classification")
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO documents (id, original_filename, content_type, file_size, "
                    "stored_path, status, extracted_text, classification_category, "
                    "classification_status) VALUES "
                    "(:id, 'prior.png', 'image/png', 456, 'prior.png', 'processed', "
                    "'Keep prior OCR text', 'invoice', 'classified')"
                ),
                {"id": document_id.hex},
            )
        migrate(engine)
        with Session(engine) as db:
            document = db.get(Document, document_id)
            assert document.extracted_text == "Keep prior OCR text"
            assert document.classification_category == "invoice"
            assert document.fields_status is None
            document.fields_payload = {"data": {"total_amount": "2500.50"}}
            db.commit()
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.downgrade(config, "0003_document_classification")
            assert (
                connection.scalar(text("SELECT extracted_text FROM documents"))
                == "Keep prior OCR text"
            )
            assert (
                connection.scalar(text("SELECT classification_category FROM documents"))
                == "invoice"
            )
        migrate(engine)
    finally:
        engine.dispose()
