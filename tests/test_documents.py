"""Upload contracts, validation, persistence, and failure cleanup without PostgreSQL."""

from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from PIL import Image
from pypdf import PdfWriter
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from backend.app.db.session import get_db
from backend.app.models.document import Document
from backend.app.services.file_validation import MAX_FILE_SIZE


def post_file(client, name, data, mime="application/octet-stream"):
    return client.post("/api/documents", files={"file": (name, data, mime)})


@pytest.mark.parametrize(
    ("extension", "mime", "stored_extension"),
    [
        ("pdf", "application/pdf", ".pdf"),
        ("png", "image/png", ".png"),
        ("jpg", "image/jpeg", ".jpg"),
        ("jpeg", "image/jpeg", ".jpg"),
    ],
)
def test_successful_upload(
    document_client, test_settings, migrated_engine, sample_files, extension, mime, stored_extension
):
    data = sample_files["jpg" if extension == "jpeg" else extension]
    response = post_file(document_client, f"scan.{extension}", data, "text/plain")

    assert response.status_code == 201, response.text
    document = response.json()
    document_id = UUID(document["id"])
    assert document_id.version == 4
    assert response.headers["location"] == f"/api/documents/{document_id}"
    assert document["original_filename"] == f"scan.{extension}"
    assert (
        document["content_type"] == mime
    )  # Derived from content, not the MIME supplied by the user.
    assert document["file_size"] == len(data)
    assert document["status"] == "uploaded"
    assert document["stored_path"] == f"{document_id}{stored_extension}"
    assert datetime.fromisoformat(document["created_at"]).utcoffset() == timedelta(0)
    assert (test_settings.upload_directory / document["stored_path"]).read_bytes() == data
    with Session(migrated_engine) as session:
        record = session.get(Document, document_id)
        assert record is not None
        assert record.file_size == len(data)


@pytest.mark.parametrize(
    ("filename", "content", "status"),
    [
        ("notes.txt", b"hello", 415),
        ("scan.gif", b"GIF89a", 415),
        ("empty.pdf", b"", 400),
        ("forged.pdf", b"This is not a PDF", 400),
        ("broken.pdf", b"%PDF-1.7\nbroken\n%%EOF", 400),
        ("broken.png", b"\x89PNG\r\n\x1a\nnot-an-image", 400),
        ("broken.jpg", b"\xff\xd8\xffbroken", 400),
        ("bad\x00name.pdf", b"test", 400),
        ("a" * 256 + ".pdf", b"test", 400),
    ],
)
def test_invalid_uploads_leave_no_files_or_records(
    document_client, test_settings, migrated_engine, filename, content, status
):
    response = post_file(document_client, filename, content)

    assert response.status_code == status, response.text
    assert not test_settings.upload_directory.exists()
    with Session(migrated_engine) as session:
        assert session.scalar(select(func.count()).select_from(Document)) == 0


@pytest.mark.parametrize(
    ("filename", "content_key"),
    [("pretend.pdf", "png"), ("pretend.png", "jpg"), ("pretend.jpg", "gif")],
)
def test_extension_must_match_actual_format(document_client, sample_files, filename, content_key):
    assert post_file(document_client, filename, sample_files[content_key]).status_code == 400


def test_truncated_jpeg_is_rejected(document_client, sample_files):
    assert post_file(document_client, "truncated.jpg", sample_files["jpg"][:-20]).status_code == 400


def test_encrypted_pdf_is_rejected(document_client):
    output = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.encrypt("unit-test-only")
    writer.write(output)

    response = post_file(document_client, "locked.pdf", output.getvalue())

    assert response.status_code == 400
    assert "Encrypted" in response.json()["detail"]


def test_pdf_without_pages_is_rejected(document_client):
    output = BytesIO()
    PdfWriter().write(output)

    assert post_file(document_client, "no-pages.pdf", output.getvalue()).status_code == 400


def test_image_decompression_limit_is_preserved(document_client, sample_files, monkeypatch):
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 50)

    assert post_file(document_client, "too-many-pixels.png", sample_files["png"]).status_code == 400


def test_oversized_file_is_rejected(document_client, test_settings):
    response = post_file(document_client, "large.pdf", b"x" * (MAX_FILE_SIZE + 1))

    assert response.status_code == 413
    assert not test_settings.upload_directory.exists()


def test_exact_size_limit_is_accepted(document_client, sample_files):
    image = sample_files["jpg"]
    response = post_file(document_client, "limit.jpg", image + b"\0" * (MAX_FILE_SIZE - len(image)))

    assert response.status_code == 201, response.text
    assert response.json()["file_size"] == MAX_FILE_SIZE


def test_missing_file_is_rejected(document_client):
    assert document_client.post("/api/documents").status_code == 422


def test_list_empty_documents(document_client):
    response = document_client.get("/api/documents")

    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0, "limit": 20, "offset": 0}


def test_list_is_paginated_and_newest_first(document_client, sample_files, migrated_engine):
    ids = [
        post_file(document_client, f"scan-{number}.pdf", sample_files["pdf"]).json()["id"]
        for number in range(3)
    ]
    # Explicit timestamps keep ordering deterministic on databases with second-level clocks.
    with Session(migrated_engine) as session:
        for number, document_id in enumerate(ids):
            session.get(Document, UUID(document_id)).created_at = datetime(
                2026, 1, 1, number, tzinfo=timezone.utc
            )
        session.commit()

    first = document_client.get("/api/documents", params={"limit": 2}).json()
    second = document_client.get("/api/documents", params={"limit": 2, "offset": 2}).json()

    assert first["total"] == second["total"] == 3
    assert [item["id"] for item in first["items"]] == [ids[2], ids[1]]
    assert [item["id"] for item in second["items"]] == [ids[0]]
    assert document_client.get("/api/documents?offset=100").json()["items"] == []


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1"])
def test_invalid_pagination_is_rejected(document_client, query):
    assert document_client.get(f"/api/documents?{query}").status_code == 422


def test_get_document_returns_saved_metadata(document_client, sample_files):
    document = post_file(document_client, "certificate.png", sample_files["png"]).json()
    response = document_client.get(f"/api/documents/{document['id']}")

    assert response.status_code == 200
    assert response.json() == document


def test_nonexistent_document_returns_404(document_client):
    assert document_client.get(f"/api/documents/{uuid4()}").status_code == 404


def test_invalid_document_id_returns_422(document_client):
    assert document_client.get("/api/documents/not-a-uuid").status_code == 422


@pytest.mark.parametrize("stage", ["flush", "refresh", "commit"])
def test_database_failure_rolls_back_and_cleans_file(
    document_client, test_settings, migrated_engine, sample_files, monkeypatch, stage
):
    def fail(*args, **kwargs):
        raise OperationalError("test statement", {}, Exception("test database outage"))

    with monkeypatch.context() as scoped:
        scoped.setattr(Session, stage, fail)
        response = post_file(document_client, "invoice.pdf", sample_files["pdf"])

    assert response.status_code == 503
    assert "not confirmed" in response.json()["detail"]
    assert list(test_settings.upload_directory.iterdir()) == []
    with Session(migrated_engine) as session:
        assert session.scalar(select(func.count()).select_from(Document)) == 0


def test_cleanup_still_runs_if_rollback_fails(document_client, sample_files, test_settings):
    db = MagicMock(spec=Session)
    db.flush.side_effect = OperationalError("", {}, Exception("offline"))
    db.rollback.side_effect = OperationalError("", {}, Exception("offline"))
    document_client.app.dependency_overrides[get_db] = lambda: db

    response = post_file(document_client, "scan.pdf", sample_files["pdf"])

    assert response.status_code == 503
    assert list(test_settings.upload_directory.iterdir()) == []


def test_cleanup_failure_is_reported(document_client, sample_files, test_settings, monkeypatch):
    db = MagicMock(spec=Session)
    db.flush.side_effect = OperationalError("", {}, Exception("offline"))
    document_client.app.dependency_overrides[get_db] = lambda: db

    def cannot_remove(*args, **kwargs):
        raise PermissionError("Test cleanup failure")

    with monkeypatch.context() as scoped:
        scoped.setattr(Path, "unlink", cannot_remove)
        response = post_file(document_client, "scan.pdf", sample_files["pdf"])

    assert response.status_code == 503
    assert "cleanup also failed" in response.json()["detail"]
    assert len(list(test_settings.upload_directory.iterdir())) == 1


@pytest.mark.parametrize("path", ["/api/documents", f"/api/documents/{uuid4()}"])
def test_read_database_outage_returns_safe_503(document_client, path):
    db = MagicMock(spec=Session)
    error = OperationalError("SELECT private_data", {}, Exception("private-password"))
    db.scalar.side_effect = error
    db.get.side_effect = error
    document_client.app.dependency_overrides[get_db] = lambda: db

    response = document_client.get(path)

    assert response.status_code == 503
    assert "PostgreSQL" in response.json()["detail"]
    assert "private-password" not in response.text
    assert "SELECT" not in response.text


@pytest.mark.parametrize(
    "unsafe_name", ["../../outside.pdf", "..\\..\\outside.pdf", "C:\\temp\\outside.pdf"]
)
def test_unsafe_filename_cannot_escape_upload_directory(
    document_client, test_settings, sample_files, tmp_path, unsafe_name
):
    sentinel = tmp_path / "outside.pdf"
    sentinel.write_bytes(b"existing unrelated file")

    response = post_file(document_client, unsafe_name, sample_files["pdf"])

    assert response.status_code == 201, response.text
    document = response.json()
    assert document["original_filename"] == "outside.pdf"
    assert Path(document["stored_path"]).name == document["stored_path"]
    stored = test_settings.upload_directory / document["stored_path"]
    assert stored.resolve().parent == test_settings.upload_directory
    assert sentinel.read_bytes() == b"existing unrelated file"


def test_repeated_names_get_unique_storage_paths(document_client, sample_files):
    first = post_file(document_client, "same.pdf", sample_files["pdf"]).json()
    second = post_file(document_client, "same.pdf", sample_files["pdf"]).json()

    assert first["id"] != second["id"]
    assert first["stored_path"] != second["stored_path"]


def test_storage_collision_does_not_overwrite_or_delete_existing_file(
    document_client, test_settings, sample_files, monkeypatch
):
    document_id = uuid4()
    monkeypatch.setattr("backend.app.services.documents.uuid4", lambda: document_id)
    test_settings.upload_directory.mkdir()
    existing = test_settings.upload_directory / f"{document_id}.pdf"
    existing.write_bytes(b"preserve me")

    response = post_file(document_client, "same.pdf", sample_files["pdf"])

    assert response.status_code == 500
    assert existing.read_bytes() == b"preserve me"


def test_unwritable_storage_does_not_save_metadata(
    document_client, test_settings, sample_files, migrated_engine
):
    test_settings.upload_directory.write_bytes(b"This path is a file, not a directory.")

    response = post_file(document_client, "scan.pdf", sample_files["pdf"])

    assert response.status_code == 500
    with Session(migrated_engine) as session:
        assert session.scalar(select(func.count()).select_from(Document)) == 0
