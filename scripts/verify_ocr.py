"""Generate known synthetic documents and benchmark the real configured OCR engine."""

import argparse
import json
import re
import time
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageFont

from backend.app.core.config import get_settings
from backend.app.services.text_extraction import extract_text

INVOICE = (
    "INVOICE\n"
    "Invoice Number: INV-2026-001\n"
    "Company: Atlas Technologies\n"
    "Date: 28/10/2026\n"
    "Total: 2500 MAD"
)
SECOND_PAGE = INVOICE.replace("INVOICE\n", "INVOICE PAGE 2\n", 1)
DIGITAL_COVER = "DocuMind digital cover: INV-2026-001"
EXPECTED_PHRASES = ("INV-2026-001", "Atlas Technologies", "28/10/2026", "2500 MAD")


@dataclass
class Sample:
    filename: str
    content: bytes
    content_type: str
    expected_text: str
    method: str
    page_count: int
    ocr_page_count: int


def invoice_image(text: str, *, format_name: str = "PNG") -> bytes:
    """Large, high-contrast text; Arial on Windows, Pillow's scalable font elsewhere."""
    font_path = Path("C:/Windows/Fonts/arial.ttf")
    font = (
        ImageFont.truetype(str(font_path), 52)
        if font_path.is_file()
        else ImageFont.load_default(size=52)
    )
    output = BytesIO()
    with Image.new("RGB", (1500, 1000), "white") as image:
        draw = ImageDraw.Draw(image)
        for index, line in enumerate(text.splitlines()):
            draw.text((100, 100 + index * 130), line, font=font, fill="black")
        image.save(output, format=format_name, quality=95, dpi=(150, 150))
    return output.getvalue()


def scanned_pdf(texts: list[str], *, digital_cover: bool = False) -> bytes:
    with pymupdf.open() as document:
        if digital_cover:
            document.new_page(width=720, height=480).insert_text(
                (40, 80), DIGITAL_COVER, fontsize=18
            )
        for text in texts:
            page = document.new_page(width=720, height=480)
            page.insert_image(page.rect, stream=invoice_image(text))
        return document.tobytes()


def build_samples() -> list[Sample]:
    return [
        Sample("invoice.png", invoice_image(INVOICE), "image/png", INVOICE, "ocr", 1, 1),
        Sample(
            "invoice.jpg",
            invoice_image(INVOICE, format_name="JPEG"),
            "image/jpeg",
            INVOICE,
            "ocr",
            1,
            1,
        ),
        Sample(
            "scanned-invoice.pdf", scanned_pdf([INVOICE]), "application/pdf", INVOICE, "ocr", 1, 1
        ),
        Sample(
            "multiple-scans.pdf",
            scanned_pdf([INVOICE, SECOND_PAGE]),
            "application/pdf",
            INVOICE + "\n\n" + SECOND_PAGE,
            "ocr",
            2,
            2,
        ),
        Sample(
            "mixed-invoice.pdf",
            scanned_pdf([INVOICE], digital_cover=True),
            "application/pdf",
            DIGITAL_COVER + "\n\n" + INVOICE,
            "mixed",
            2,
            1,
        ),
    ]


def normalize_whitespace(text: str) -> str:
    """Keep case, digits and punctuation significant; normalize layout whitespace only."""
    return re.sub(r"\s+", " ", text).strip()


def character_error_rate(expected: str, actual: str, *, normalize: bool = True) -> float:
    """Levenshtein (substitutions + insertions + deletions) / reference characters."""
    if normalize:
        expected, actual = normalize_whitespace(expected), normalize_whitespace(actual)
    previous = list(range(len(actual) + 1))
    for row, expected_char in enumerate(expected, start=1):
        current = [row]
        for column, actual_char in enumerate(actual, start=1):
            current.append(
                min(
                    current[-1] + 1,
                    previous[column] + 1,
                    previous[column - 1] + (expected_char != actual_char),
                )
            )
        previous = current
    return previous[-1] / max(1, len(expected))


def evaluate(sample: Sample, actual: str) -> dict:
    missing = [phrase for phrase in EXPECTED_PHRASES if phrase not in normalize_whitespace(actual)]
    report = {
        "normalized_cer": character_error_rate(sample.expected_text, actual),
        "raw_cer": character_error_rate(sample.expected_text, actual, normalize=False),
        "missing_expected_phrases": missing,
    }
    if sample.method == "mixed":
        # The fixture's cover is one line; the engine separates PDF pages with two newlines.
        direct, separator, recognized = actual.partition("\n\n")
        report["digital_page_cer"] = character_error_rate(DIGITAL_COVER, direct)
        report["ocr_page_cer"] = character_error_rate(INVOICE, recognized if separator else "")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("data/ocr-verification"))
    parser.add_argument("--generate-only", action="store_true")
    arguments = parser.parse_args()
    arguments.output.mkdir(parents=True, exist_ok=True)
    samples = build_samples()
    reports = []
    for sample in samples:
        path = arguments.output / sample.filename
        path.write_bytes(sample.content)
        path.with_suffix(path.suffix + ".expected.txt").write_text(
            sample.expected_text, encoding="utf-8"
        )
        if arguments.generate_only:
            continue
        started = time.perf_counter()
        try:
            result = extract_text(path, sample.content_type, get_settings())
            duration = time.perf_counter() - started
            path.with_suffix(path.suffix + ".actual.txt").write_text(result.text, encoding="utf-8")
            report = {
                "filename": sample.filename,
                "duration_seconds": duration,
                "method": result.method,
                "page_count": result.page_count,
                "ocr_page_count": result.ocr_page_count,
                **evaluate(sample, result.text),
            }
            report["passed"] = (
                report["normalized_cer"] <= 0.05
                and not report["missing_expected_phrases"]
                and result.method == sample.method
                and result.page_count == sample.page_count
                and result.ocr_page_count == sample.ocr_page_count
            )
        except Exception as exc:
            report = {"filename": sample.filename, "passed": False, "error": str(exc)}
        reports.append(report)
        print(json.dumps(report))
    if not arguments.generate_only:
        (arguments.output / "results.json").write_text(
            json.dumps(reports, indent=2), encoding="utf-8"
        )
        if not all(report["passed"] for report in reports):
            raise SystemExit(1)


if __name__ == "__main__":
    main()
