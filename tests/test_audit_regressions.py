"""Audit regressions exercise real boundaries, never substitute production results."""

from decimal import Decimal
from io import BytesIO
from unittest.mock import Mock

import pytest
from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.models.document import Document
from backend.app.services import text_extraction
from backend.app.services.field_extraction import extract_fields
from backend.app.services.field_normalization import parse_money
from scripts.verify_fields import sample_bytes


@pytest.mark.parametrize("format_name,suffix", [("PNG", "png"), ("JPEG", "jpg")])
def test_upload_rejects_configured_pixel_limit_before_decoding_or_storage(
    document_client, test_settings, migrated_engine, monkeypatch, format_name, suffix
):
    content = BytesIO()
    Image.new("RGB", (30, 30), "white").save(content, format=format_name)
    test_settings.max_image_pixels = 800
    decode = Mock(side_effect=AssertionError("Oversized image must not decode"))
    monkeypatch.setattr(Image.Image, "load", decode)
    response = document_client.post(
        "/api/documents", files={"file": (f"oversized.{suffix}", content.getvalue())}
    )
    assert response.status_code == 422 and "MAX_IMAGE_PIXELS" in response.text
    decode.assert_not_called()
    assert not test_settings.upload_directory.exists()
    with Session(migrated_engine) as db:
        assert db.scalar(select(func.count()).select_from(Document)) == 0


def test_image_at_configured_pixel_limit_remains_uploadable(document_client, test_settings):
    content = BytesIO()
    Image.new("RGB", (30, 30), "white").save(content, format="PNG")
    test_settings.max_image_pixels = 900
    response = document_client.post(
        "/api/documents", files={"file": ("boundary.png", content.getvalue())}
    )
    assert response.status_code == 201


def test_scanned_pdf_with_digital_footer_runs_ocr_and_keeps_missing_caption(
    tmp_path, test_settings, monkeypatch
):
    import pymupdf

    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_image(page.rect, stream=sample_bytes("INVOICE\nTotal: 2400.00 MAD"))
        page.insert_text((40, 820), "Page 1", fontsize=9)
        content = pdf.tobytes()
    path = tmp_path / "scan-with-footer.pdf"
    path.write_bytes(content)
    ocr = Mock(return_value="INVOICE\nTotal: 2400.00 MAD")
    monkeypatch.setattr(text_extraction, "recognize_image", ocr)
    result = text_extraction.extract_text(path, "application/pdf", test_settings)
    assert result.text == "INVOICE\nTotal: 2400.00 MAD\nPage 1"
    assert (result.method, result.page_count, result.ocr_page_count) == ("mixed", 1, 1)
    ocr.assert_called_once()
    assert path.read_bytes() == content


@pytest.mark.parametrize(
    "raw,expected",
    [("2400.00 MAD.", "2400.00"), ("1.250 MAD.", None), ("2400.00.", None), ("240O.00 MAD.", None)],
)
def test_currency_sentence_punctuation_keeps_ambiguous_numbers_null(raw, expected):
    assert parse_money(raw) == (Decimal(expected) if expected else None)


def test_money_punctuation_keeps_original_source_evidence():
    text = "INVOICE\nInvoice Number: AUD-901\nTotal: 2400.00 MAD."
    result = extract_fields(text, "invoice")
    assert result.data.total_amount == Decimal("2400.00")
    evidence = next(e for e in result.evidence if e.field == "total_amount")
    assert evidence.raw_value == "2400.00 MAD."
    assert text[evidence.start : evidence.end] == evidence.snippet


def test_transparent_preview_uses_white_paper_and_preserves_original(
    document_client, test_settings
):
    content = BytesIO()
    with Image.new("RGBA", (30, 30), (0, 0, 0, 0)) as image:
        image.putpixel((5, 5), (0, 0, 0, 255))
        image.save(content, format="PNG")
    document = document_client.post(
        "/api/documents", files={"file": ("transparent.png", content.getvalue())}
    ).json()
    preview = document_client.get(f"/api/documents/{document['id']}/preview")
    assert preview.status_code == 200
    with Image.open(BytesIO(preview.content)) as image:
        assert image.getpixel((0, 0)) == (255, 255, 255)
        assert image.getpixel((5, 5)) == (0, 0, 0)
    assert (
        test_settings.upload_directory / document["stored_path"]
    ).read_bytes() == content.getvalue()


@pytest.mark.parametrize(
    "origin",
    [
        "https://attacker.invalid",
        "null",
        "http://127.0.0.1.attacker.invalid:8501",
    ],
)
def test_cross_site_upload_is_rejected_before_storage(document_client, sample_files, origin):
    result = document_client.post(
        "/api/documents",
        headers={"Origin": origin},
        files={"file": ("blocked.png", sample_files["png"])},
    )
    assert result.status_code == 403
    assert document_client.get("/api/documents").json()["total"] == 0


def test_local_swagger_origin_and_native_clients_remain_supported(document_client, sample_files):
    for headers in ({}, {"Origin": "http://127.0.0.1:8000"}):
        assert (
            document_client.post(
                "/api/documents",
                headers=headers,
                files={"file": ("allowed.png", sample_files["png"])},
            ).status_code
            == 201
        )


def test_untrusted_host_cannot_read_local_documents(document_client):
    assert (
        document_client.get("/api/documents", headers={"Host": "attacker.invalid"}).status_code
        == 400
    )


def test_n8n_poll_timer_does_not_replay_missed_ticks_or_expose_services(monkeypatch):
    from scripts import n8n_local

    monkeypatch.setattr(
        n8n_local,
        "dotenv_values",
        lambda _: {
            "N8N_ENCRYPTION_KEY": "a" * 40,
            "AUTOMATION_TOKEN": "b" * 40,
            "N8N_RUNNERS_AUTH_TOKEN": "c" * 40,
        },
    )
    env = n8n_local.environment()
    assert env["N8N_SCHEDULER_ENABLED"] == "false"
    assert env["N8N_LISTEN_ADDRESS"] == "127.0.0.1"
    assert env["N8N_COMMUNITY_PACKAGES_ENABLED"] == "false"
    assert env["N8N_RUNNERS_MODE"] == "external"
