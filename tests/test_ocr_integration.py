"""Real OCR only: skipped when the native engine is absent, never replaced with a mock."""

import shutil

import pytest

from backend.app.core.config import get_settings
from backend.app.services.text_extraction import extract_text
from scripts.verify_ocr import build_samples, evaluate
from tests.extraction_samples import sample_image


@pytest.mark.ocr_integration
def test_real_tesseract_recognizes_known_english_sample(tmp_path):
    settings = get_settings()
    if not shutil.which(settings.tesseract_cmd):
        pytest.skip("Tesseract is not installed/configured; real OCR has not been verified.")
    image = tmp_path / "known-english.png"
    image.write_bytes(sample_image())

    result = extract_text(image, "image/png", settings)

    normalized = result.text.upper()
    assert "DOCUMIND" in normalized
    assert "12345" in normalized
    assert result.method == "ocr"


@pytest.mark.ocr_integration
@pytest.mark.parametrize("sample", build_samples(), ids=lambda sample: sample.filename)
def test_real_invoice_ocr_across_supported_formats(tmp_path, sample):
    settings = get_settings()
    if not shutil.which(settings.tesseract_cmd):
        pytest.skip("Tesseract is not installed/configured; real OCR has not been verified.")
    path = tmp_path / sample.filename
    path.write_bytes(sample.content)
    result = extract_text(path, sample.content_type, settings)
    accuracy = evaluate(sample, result.text)

    assert result.method == sample.method
    assert result.page_count == sample.page_count
    assert result.ocr_page_count == sample.ocr_page_count
    assert accuracy["normalized_cer"] <= 0.05
    assert accuracy["missing_expected_phrases"] == []
    if sample.method == "mixed":
        assert accuracy["digital_page_cer"] == 0
        assert accuracy["ocr_page_cer"] <= 0.05
    assert path.read_bytes() == sample.content
