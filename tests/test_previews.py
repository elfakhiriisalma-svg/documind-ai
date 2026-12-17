"""UUID-scoped, bounded thumbnails preserve bytes and reject unsafe metadata."""

from io import BytesIO
from uuid import UUID, uuid4

import pytest
from PIL import Image
from sqlalchemy.orm import Session

from backend.app.models.document import Document


@pytest.mark.parametrize("extension", ["png", "jpg"])
def test_preview_reencodes_image_without_changing_original(
    document_client, sample_files, test_settings, extension
):
    original = sample_files[extension]
    doc = document_client.post(
        "/api/documents", files={"file": (f"original.{extension}", original)}
    ).json()
    result = document_client.get(f"/api/documents/{doc['id']}/preview")
    assert result.status_code == 200 and result.headers["content-type"] == "image/png"
    assert result.headers["cache-control"] == "no-store"
    with Image.open(BytesIO(result.content)) as preview:
        assert preview.width <= 1100 and preview.height <= 800
        assert preview.format == "PNG"
    assert (test_settings.upload_directory / doc["stored_path"]).read_bytes() == original


def test_preview_pdf_fallback_unknown_id_and_bad_uuid(document_client, sample_files):
    doc = document_client.post(
        "/api/documents", files={"file": ("safe.pdf", sample_files["pdf"])}
    ).json()
    assert document_client.get(f"/api/documents/{doc['id']}/preview").status_code == 415
    assert document_client.get(f"/api/documents/{uuid4()}/preview").status_code == 404
    assert document_client.get("/api/documents/not-a-uuid/preview").status_code == 422


@pytest.mark.parametrize("path", ["../.env", "C:/Windows/win.ini", "..\\.env"])
def test_preview_never_accepts_a_stored_path_escape(
    document_client, migrated_engine, sample_files, path
):
    doc = document_client.post(
        "/api/documents", files={"file": ("safe.png", sample_files["png"])}
    ).json()
    with Session(migrated_engine) as db:
        db.get(Document, UUID(doc["id"])).stored_path = path
        db.commit()
    result = document_client.get(f"/api/documents/{doc['id']}/preview")
    assert result.status_code == 422 and path not in result.text


def test_preview_pixel_limit_and_missing_original(document_client, sample_files, test_settings):
    doc = document_client.post(
        "/api/documents", files={"file": ("safe.png", sample_files["png"])}
    ).json()
    test_settings.max_image_pixels = 100
    assert document_client.get(f"/api/documents/{doc['id']}/preview").status_code == 422
    (test_settings.upload_directory / doc["stored_path"]).unlink()
    assert document_client.get(f"/api/documents/{doc['id']}/preview").status_code == 404
