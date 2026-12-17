"""Exercise real PDF/image handling; OCR subprocesses are mocked in this unit module."""

import time
from unittest.mock import Mock

import pytesseract
import pytest
from PIL import Image

from backend.app.services import text_extraction as engine
from backend.app.services.text_extraction import ExtractionError
from tests.extraction_samples import sample_image, sample_pdf


def run_file(tmp_path, settings, content, content_type="application/pdf"):
    path = tmp_path / "source.bin"
    path.write_bytes(content)
    result = engine.extract_text(path, content_type, settings)
    assert path.read_bytes() == content  # Extraction must never alter the uploaded file.
    return result


@pytest.mark.parametrize(
    "text", ["A", "7", "Short document", "First paragraph\n\nSecond paragraph"]
)
def test_digital_pdf_preserves_short_text_without_ocr(tmp_path, test_settings, monkeypatch, text):
    ocr = Mock(side_effect=AssertionError("Digital text must not require Tesseract"))
    monkeypatch.setattr(engine, "recognize_image", ocr)

    result = run_file(tmp_path, test_settings, sample_pdf([("digital", text)]))

    assert text == result.text
    assert result.method == "digital"
    assert result.page_count == 1
    assert result.ocr_page_count == 0
    ocr.assert_not_called()


@pytest.mark.parametrize(
    ("text", "usable"),
    [
        ("A", True),
        ("1", True),
        ("é", True),
        ("文", True),
        ("", False),
        ("\n\t", False),
        ("\ufffd . -", False),
    ],
)
def test_digital_heuristic_has_no_length_threshold(text, usable):
    assert engine.usable_digital_text(text) is usable


def test_multiple_pdf_pages_preserve_order(tmp_path, test_settings):
    result = run_file(
        tmp_path, test_settings, sample_pdf([("digital", "FIRST"), ("digital", "SECOND")])
    )

    assert result.text == "FIRST\n\nSECOND"
    assert result.page_count == 2


@pytest.mark.parametrize(("format_name", "mime"), [("PNG", "image/png"), ("JPEG", "image/jpeg")])
def test_images_are_decoded_and_preprocessed(
    tmp_path, test_settings, monkeypatch, format_name, mime
):
    modes = []

    def ocr(image, settings, deadline):
        modes.append(image.mode)
        return "Recognized image text"

    monkeypatch.setattr(engine, "recognize_image", ocr)
    result = run_file(tmp_path, test_settings, sample_image(format_name=format_name), mime)

    assert modes == ["L"]
    assert result.text == "Recognized image text"
    assert (result.method, result.page_count, result.ocr_page_count) == ("ocr", 1, 1)


def test_exif_rotation_is_respected():
    with Image.new("RGB", (20, 10), "white") as source:
        source.getexif()[274] = 6
        # getexif returns the same EXIF object associated with the in-memory image.
        with engine.preprocess_image(source) as prepared:
            assert prepared.size == (10, 20)
            assert prepared.mode == "L"


def test_transparency_is_flattened_on_white():
    with Image.new("RGBA", (10, 10), (0, 0, 0, 0)) as source:
        with engine.preprocess_image(source) as prepared:
            assert prepared.getpixel((0, 0)) == 255


def test_scanned_pdf_uses_ocr(tmp_path, test_settings, monkeypatch):
    ocr = Mock(return_value="Scanned page")
    monkeypatch.setattr(engine, "recognize_image", ocr)

    result = run_file(tmp_path, test_settings, sample_pdf([("scan", "Scanned page")]))

    assert result.text == "Scanned page"
    assert result.method == "ocr"
    assert result.ocr_page_count == 1
    assert ocr.call_count == 1


def test_mixed_pdf_processes_only_scanned_pages_in_order(tmp_path, test_settings, monkeypatch):
    ocr = Mock(side_effect=["SECOND", "FOURTH"])
    monkeypatch.setattr(engine, "recognize_image", ocr)
    pdf = sample_pdf(
        [("digital", "FIRST"), ("scan", "SECOND"), ("digital", "THIRD"), ("scan", "FOURTH")]
    )

    result = run_file(tmp_path, test_settings, pdf)

    assert result.text == "FIRST\n\nSECOND\n\nTHIRD\n\nFOURTH"
    assert result.method == "mixed"
    assert (result.page_count, result.ocr_page_count, ocr.call_count) == (4, 2, 2)


def test_blank_ocr_result_is_a_successful_empty_result(tmp_path, test_settings, monkeypatch):
    monkeypatch.setattr(engine, "recognize_image", lambda *args: "")
    result = run_file(tmp_path, test_settings, sample_pdf([("blank", "")]))

    assert result.text == ""
    assert result.method == "ocr"


@pytest.mark.parametrize("content", [b"", b"not a pdf", b"%PDF-1.7\nbroken\n%%EOF"])
def test_corrupt_pdf_is_rejected(tmp_path, test_settings, content):
    with pytest.raises(ExtractionError):
        run_file(tmp_path, test_settings, content)


def test_encrypted_pdf_is_rejected(tmp_path, test_settings):
    with pytest.raises(ExtractionError, match="Encrypted"):
        run_file(tmp_path, test_settings, sample_pdf([("digital", "Private")], encrypted=True))


def test_corrupt_image_is_rejected(tmp_path, test_settings):
    with pytest.raises(ExtractionError, match="corrupted"):
        run_file(tmp_path, test_settings, b"not a PNG", "image/png")


def test_page_limit_rejects_before_processing(tmp_path, test_settings, monkeypatch):
    test_settings.pdf_max_pages = 1
    ocr = Mock()
    monkeypatch.setattr(engine, "recognize_image", ocr)
    with pytest.raises(ExtractionError, match="PDF_MAX_PAGES"):
        run_file(tmp_path, test_settings, sample_pdf([("scan", "one"), ("scan", "two")]))
    ocr.assert_not_called()


def test_pixel_limit_rejects_images_before_ocr(tmp_path, test_settings, monkeypatch):
    test_settings.max_image_pixels = 100
    ocr = Mock()
    monkeypatch.setattr(engine, "recognize_image", ocr)
    with pytest.raises(ExtractionError, match="MAX_IMAGE_PIXELS"):
        run_file(tmp_path, test_settings, sample_image(), "image/png")
    ocr.assert_not_called()


def test_render_limit_rejects_before_allocating_pixmap(tmp_path, test_settings, monkeypatch):
    test_settings.max_image_pixels = 100
    with pytest.raises(ExtractionError, match="MAX_IMAGE_PIXELS"):
        run_file(tmp_path, test_settings, sample_pdf([("blank", "")]))


def test_embedded_scan_pixel_limit_is_checked_before_rendering(
    tmp_path, test_settings, monkeypatch
):
    test_settings.max_image_pixels = 200_000
    with pytest.raises(ExtractionError, match="MAX_IMAGE_PIXELS"):
        run_file(tmp_path, test_settings, sample_pdf([("scan", "Known sample")]))


def test_ocr_text_normalizes_nul_and_line_endings(tmp_path, test_settings, monkeypatch):
    monkeypatch.setattr(engine, "recognize_image", lambda *args: "First\x00\r\n\r\nSecond")
    result = run_file(tmp_path, test_settings, sample_image(), "image/png")
    assert result.text == "First\n\nSecond"


def test_text_size_limit(tmp_path, test_settings):
    test_settings.max_extracted_characters = 3
    with pytest.raises(ExtractionError, match="MAX_EXTRACTED_CHARACTERS"):
        run_file(tmp_path, test_settings, sample_pdf([("digital", "Longer")]))


def test_missing_tesseract_is_not_an_empty_success(tmp_path, test_settings, monkeypatch):
    monkeypatch.setattr(engine.shutil, "which", lambda command: None)
    with pytest.raises(ExtractionError) as caught:
        run_file(tmp_path, test_settings, sample_image(), "image/png")
    assert caught.value.code == "ocr_unavailable"
    assert caught.value.http_status == 503


@pytest.mark.parametrize(
    ("exception", "code", "status"),
    [
        (RuntimeError("secret timeout details"), "ocr_timeout", 504),
        (pytesseract.TesseractError(1, "secret paths"), "ocr_configuration", 503),
        (pytesseract.TesseractNotFoundError(), "ocr_unavailable", 503),
    ],
)
def test_ocr_errors_are_sanitized_and_command_is_restored(
    test_settings, monkeypatch, exception, code, status
):
    monkeypatch.setattr(engine.shutil, "which", lambda command: command)
    mock = Mock(side_effect=exception)
    monkeypatch.setattr(pytesseract, "image_to_string", mock)
    old_command = pytesseract.pytesseract.tesseract_cmd
    test_settings.tesseract_cmd = "configured-test-tesseract"
    with Image.new("L", (10, 10), 255) as image, pytest.raises(ExtractionError) as caught:
        engine.recognize_image(image, test_settings, time.monotonic() + 5)

    assert caught.value.code == code
    assert caught.value.http_status == status
    assert "secret" not in caught.value.message
    assert pytesseract.pytesseract.tesseract_cmd == old_command
    assert 0 < mock.call_args.kwargs["timeout"] <= 5
    assert mock.call_args.kwargs["lang"] == "eng"


def test_processing_deadline_is_enforced():
    with pytest.raises(ExtractionError) as caught:
        engine.remaining_seconds(time.monotonic() - 1)
    assert caught.value.http_status == 504
