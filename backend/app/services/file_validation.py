"""Validate actual PDF/image content before writing any uploaded file."""

import warnings
from io import BytesIO
from pathlib import Path

from fastapi import HTTPException
from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MiB, shown as 10 MB in the interface.
FORMATS = {
    ".pdf": ("application/pdf", ".pdf"),
    ".png": ("image/png", ".png"),
    ".jpg": ("image/jpeg", ".jpg"),
    ".jpeg": ("image/jpeg", ".jpg"),
}


def validate_document(
    filename: str | None, content: bytes, *, max_image_pixels: int = 12_000_000
) -> tuple[str, str, str]:
    """Return a safe display name, verified MIME type, and trusted storage suffix."""
    if not content:
        raise HTTPException(400, "The uploaded file is empty.")
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(413, "The maximum file size is 10 MB (10,485,760 bytes).")

    # Handle both Windows and POSIX path separators, regardless of server OS.
    name = (filename or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not name or len(name) > 255 or any(ord(char) < 32 or ord(char) == 127 for char in name):
        raise HTTPException(400, "Provide a valid filename of at most 255 characters.")
    extension = Path(name).suffix.lower()
    if extension not in FORMATS:
        raise HTTPException(415, "Supported file formats are PDF, PNG, and JPEG (.jpg or .jpeg).")

    if extension == ".pdf":
        _validate_pdf(content)
    else:
        _validate_image(content, "PNG" if extension == ".png" else "JPEG", max_image_pixels)
    content_type, suffix = FORMATS[extension]
    return name, content_type, suffix


def _validate_pdf(content: bytes) -> None:
    if not content.startswith(b"%PDF-") or not content.rstrip().endswith(b"%%EOF"):
        raise HTTPException(400, "The file is not a valid, complete PDF.")
    try:
        with PdfReader(BytesIO(content), strict=True) as reader:
            if reader.is_encrypted:
                raise HTTPException(
                    400, "Encrypted PDFs are not supported. Upload an unlocked PDF."
                )
            if not reader.pages:
                raise HTTPException(400, "The PDF must contain at least one page.")
            # Resolve page/content objects to catch corruption beyond the PDF header.
            for page in reader.pages:
                if page.get("/Contents") is not None:
                    page.get_contents()
    except HTTPException:
        raise
    except Exception as exc:
        # Corrupt PDF objects can also raise built-in decoder/index exceptions.
        # Keep this boundary around parser calls only; never around persistence.
        raise HTTPException(400, "The PDF is malformed or corrupted.") from exc


def _validate_image(content: bytes, expected_format: str, max_image_pixels: int) -> None:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(content), formats=["PNG", "JPEG"]) as image:
                if image.format != expected_format:
                    raise HTTPException(
                        400, "The file content does not match its filename extension."
                    )
                # Check dimensions before verify/load expands compressed pixel data.
                if image.width * image.height > max_image_pixels:
                    raise HTTPException(
                        422,
                        "The image exceeds MAX_IMAGE_PIXELS. Reduce its dimensions before upload.",
                    )
                image.verify()
            # verify() checks structure; load() also detects truncated JPEG pixel data.
            with Image.open(BytesIO(content), formats=["PNG", "JPEG"]) as image:
                image.load()
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as exc:
        raise HTTPException(
            400, "The image is malformed, corrupted, or too large to decode safely."
        ) from exc
