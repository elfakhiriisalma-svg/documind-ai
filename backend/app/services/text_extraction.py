"""Bounded, local PDF text extraction and image OCR. No document content is logged."""

import math
import os
import shutil
import time
import warnings
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Literal

import pymupdf
import pytesseract
from PIL import Image, ImageOps

from backend.app.core.config import PROJECT_ROOT, Settings
from backend.app.services.file_validation import MAX_FILE_SIZE

# Malformed PDF diagnostics may include source tokens. Return sanitized errors instead.
pymupdf.TOOLS.mupdf_display_errors(False)
pymupdf.TOOLS.mupdf_display_warnings(False)


class ExtractionError(Exception):
    """A sanitized processing error, safe to persist and return to the user."""

    def __init__(self, code: str, message: str, http_status: int = 422):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


@dataclass
class TextResult:
    text: str
    method: Literal["digital", "ocr", "mixed"]
    page_count: int
    ocr_page_count: int


def usable_digital_text(text: str) -> bool:
    """One Unicode letter/digit suffices; there is no minimum text length."""
    return any(character.isalnum() for character in text)


def scan_with_digital_caption(page, direct: str) -> bool:
    """A short footer/title does not make a large scanned page searchable.

    Keep genuinely short digital pages on the direct path. This conservative
    heuristic only invokes OCR when a raster covers at least a quarter of the page and
    the digital layer has fewer than 80 characters. Rich hybrid layouts remain
    a documented limitation rather than a claim of complete layout analysis.
    """
    if len(direct) >= 80 or page.rect.get_area() <= 0:
        return False
    return any(
        (pymupdf.Rect(info["bbox"]) & page.rect).get_area() >= page.rect.get_area() * 0.25
        for info in page.get_image_info(hashes=False)
    )


def remaining_seconds(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ExtractionError("processing_timeout", "The extraction time limit was exceeded.", 504)
    return remaining


def check_pixels(width: float, height: float, settings: Settings) -> None:
    if (
        not math.isfinite(width * height)
        or width <= 0
        or height <= 0
        or width * height > settings.max_image_pixels
    ):
        raise ExtractionError("pixel_limit", "The image or rendered page exceeds MAX_IMAGE_PIXELS.")


def preprocess_image(image: Image.Image) -> Image.Image:
    """Respect EXIF rotation and use grayscale; preserve contrast without aggressive filters."""
    oriented = ImageOps.exif_transpose(image)
    try:
        if oriented.mode in ("RGBA", "LA") or "transparency" in oriented.info:
            with oriented.convert("RGBA") as rgba, Image.new("RGB", rgba.size, "white") as white:
                white.paste(rgba, mask=rgba.getchannel("A"))
                return ImageOps.grayscale(white)
        return ImageOps.grayscale(oriented)
    finally:
        oriented.close()


def recognize_image(image: Image.Image, settings: Settings, deadline: float) -> str:
    if not shutil.which(settings.tesseract_cmd):
        raise ExtractionError(
            "ocr_unavailable",
            "Tesseract OCR is unavailable. Install Tesseract and configure TESSERACT_CMD or PATH.",
            503,
        )
    timeout = min(float(settings.ocr_timeout_seconds), remaining_seconds(deadline))
    # API extraction is serialized per process, protecting pytesseract's global command setting.
    previous_command = pytesseract.pytesseract.tesseract_cmd
    previous_prefix = os.environ.get("TESSDATA_PREFIX")
    languages = settings.ocr_language.split("+")
    if settings.ocr_additional_language and settings.ocr_additional_language not in languages:
        languages.append(settings.ocr_additional_language)
    try:
        if settings.ocr_tessdata_dir is not None:
            # TESSDATA_PREFIX handles Windows spaces without passing literal
            # quotes through pytesseract's platform-specific config splitting.
            os.environ["TESSDATA_PREFIX"] = str(
                (PROJECT_ROOT / settings.ocr_tessdata_dir).resolve()
            )
        pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd
        return pytesseract.image_to_string(
            image, lang="+".join(languages), config="--psm 3", timeout=timeout
        ).strip()
    except pytesseract.TesseractNotFoundError as exc:
        raise ExtractionError(
            "ocr_unavailable", "Tesseract OCR executable could not be started.", 503
        ) from exc
    except pytesseract.TesseractError as exc:
        raise ExtractionError(
            "ocr_configuration",
            "Tesseract failed. Check the configured language data and engine.",
            503,
        ) from exc
    except RuntimeError as exc:
        raise ExtractionError(
            "ocr_timeout", "Tesseract exceeded the OCR operation timeout.", 504
        ) from exc
    finally:
        pytesseract.pytesseract.tesseract_cmd = previous_command
        if previous_prefix is None:
            os.environ.pop("TESSDATA_PREFIX", None)
        else:
            os.environ["TESSDATA_PREFIX"] = previous_prefix


def extract_text(path: Path, content_type: str, settings: Settings) -> TextResult:
    """Read bounded source bytes; process pages one at a time without modifying the source."""
    deadline = time.monotonic() + settings.extraction_timeout_seconds
    try:
        with path.open("rb") as source:
            content = source.read(MAX_FILE_SIZE + 1)
    except OSError as exc:
        raise ExtractionError(
            "file_unavailable", "The original uploaded file is missing or unreadable."
        ) from exc
    if not content or len(content) > MAX_FILE_SIZE:
        raise ExtractionError(
            "invalid_file", "The stored file is empty or exceeds the upload size limit."
        )
    if content_type == "application/pdf":
        result = _extract_pdf(content, settings, deadline)
    elif content_type in ("image/png", "image/jpeg"):
        result = _extract_image(content, content_type, settings, deadline)
    else:
        raise ExtractionError(
            "unsupported_format", "Only PDF, PNG, and JPEG text extraction is supported."
        )
    # PostgreSQL text cannot contain NUL; normalize line endings without flattening paragraphs.
    result.text = result.text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    if len(result.text) > settings.max_extracted_characters:
        raise ExtractionError("text_limit", "Extracted text exceeds MAX_EXTRACTED_CHARACTERS.")
    remaining_seconds(deadline)
    return result


def _extract_pdf(content: bytes, settings: Settings, deadline: float) -> TextResult:
    if not content.startswith(b"%PDF-") or not content.rstrip().endswith(b"%%EOF"):
        raise ExtractionError("invalid_pdf", "The stored PDF is malformed or incomplete.")
    try:
        with pymupdf.open(stream=content, filetype="pdf") as document:
            if document.needs_pass or document.is_encrypted:
                raise ExtractionError(
                    "encrypted_pdf", "Encrypted PDFs must be unlocked before extraction."
                )
            if document.is_repaired or document.page_count < 1:
                raise ExtractionError(
                    "invalid_pdf", "The stored PDF is malformed or contains no pages."
                )
            if document.page_count > settings.pdf_max_pages:
                raise ExtractionError(
                    "page_limit", "The PDF exceeds PDF_MAX_PAGES; split it before processing."
                )
            pages = []
            ocr_pages = 0
            used_digital = False
            characters = 0
            for page in document:
                remaining_seconds(deadline)
                direct = page.get_text("text", sort=True).strip()
                has_direct = usable_digital_text(direct)
                if has_direct and not scan_with_digital_caption(page, direct):
                    text = direct
                    used_digital = True
                else:
                    # Includes inline images, without extracting their compressed byte streams.
                    for info in page.get_image_info(hashes=False):
                        check_pixels(info["width"], info["height"], settings)
                    scale = settings.pdf_render_dpi / 72
                    check_pixels(
                        math.ceil(page.rect.width * scale),
                        math.ceil(page.rect.height * scale),
                        settings,
                    )
                    pixmap = page.get_pixmap(
                        dpi=settings.pdf_render_dpi,
                        colorspace=pymupdf.csGRAY,
                        alpha=False,
                        annots=False,
                    )
                    with Image.frombytes(
                        "L", (pixmap.width, pixmap.height), pixmap.samples
                    ) as image:
                        text = recognize_image(image, settings, deadline)
                    del pixmap
                    ocr_pages += 1
                    if has_direct:
                        used_digital = True
                        # Retain source digital lines OCR omitted, without duplicating
                        # captions already recognized. Never discard the saved source.
                        recognized = " ".join(text.split()).casefold()
                        missing = [
                            line
                            for line in direct.splitlines()
                            if line.strip() and " ".join(line.split()).casefold() not in recognized
                        ]
                        if missing:
                            text += ("\n" if text else "") + "\n".join(missing)
                characters += len(text) + (2 if pages else 0)
                if characters > settings.max_extracted_characters:
                    raise ExtractionError(
                        "text_limit", "Extracted text exceeds MAX_EXTRACTED_CHARACTERS."
                    )
                pages.append(text)
            if ocr_pages == 0:
                method = "digital"
            elif used_digital:
                method = "mixed"
            else:
                method = "ocr"
            # Blank pages retain their position as empty sections; no invented page content.
            return TextResult("\n\n".join(pages), method, document.page_count, ocr_pages)
    except ExtractionError:
        raise
    except Exception as exc:
        # Native parser exceptions may contain document data; expose only this fixed message.
        raise ExtractionError(
            "invalid_pdf", "The PDF could not be safely opened or rendered."
        ) from exc


def _extract_image(
    content: bytes, content_type: str, settings: Settings, deadline: float
) -> TextResult:
    expected_format = "PNG" if content_type == "image/png" else "JPEG"
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(content), formats=["PNG", "JPEG"]) as image:
                if image.format != expected_format:
                    raise ExtractionError(
                        "invalid_image", "Stored image content does not match its metadata."
                    )
                check_pixels(image.width, image.height, settings)
                image.load()
                with preprocess_image(image) as prepared:
                    text = recognize_image(prepared, settings, deadline)
    except ExtractionError:
        raise
    except Exception as exc:
        raise ExtractionError(
            "invalid_image", "The image is corrupted or cannot be decoded safely."
        ) from exc
    return TextResult(text, "ocr", 1, 1)
