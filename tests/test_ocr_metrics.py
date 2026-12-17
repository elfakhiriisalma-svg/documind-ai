"""Check the benchmark metric and separate OCR accuracy from digital cover text."""

import pytest

from scripts.verify_ocr import DIGITAL_COVER, INVOICE, Sample, character_error_rate, evaluate


@pytest.mark.parametrize(
    ("expected", "actual", "rate"),
    [("ABC", "ADC", 1 / 3), ("ABC", "AB", 1 / 3), ("AB", "ABC", 1 / 2), ("ABC", "ABC", 0)],
)
def test_character_error_rate_counts_edits(expected, actual, rate):
    assert character_error_rate(expected, actual) == pytest.approx(rate)


def test_normalization_ignores_spacing_but_preserves_case():
    assert character_error_rate("Atlas Technologies", "Atlas\n\nTechnologies") == 0
    assert character_error_rate("Atlas Technologies", "Atlas\n\nTechnologies", normalize=False) > 0
    assert character_error_rate("Atlas", "atlas") == pytest.approx(1 / 5)


def test_mixed_pdf_reports_ocr_error_independently():
    sample = Sample(
        "mixed.pdf", b"", "application/pdf", DIGITAL_COVER + "\n\n" + INVOICE, "mixed", 2, 1
    )
    actual = DIGITAL_COVER + "\n\n" + INVOICE.replace("2500", "250O")
    report = evaluate(sample, actual)

    assert report["digital_page_cer"] == 0
    assert report["ocr_page_cer"] > report["normalized_cer"] > 0
    assert "2500 MAD" in report["missing_expected_phrases"]
