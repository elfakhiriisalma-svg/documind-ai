"""Bounded, re-encoded image thumbnails. Original files are never modified."""

import warnings
from io import BytesIO

from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError

from backend.app.services.extractions import safe_source_path
from backend.app.services.file_validation import MAX_FILE_SIZE
from backend.app.services.text_extraction import ExtractionError


def thumbnail(document, settings):
    if document.content_type not in ("image/png", "image/jpeg"):
        raise HTTPException(
            415, "PDF preview is unavailable. Use extracted text and source evidence."
        )
    try:
        path = safe_source_path(document, settings)
        with path.open("rb") as file:
            content = file.read(MAX_FILE_SIZE + 1)
        if len(content) > MAX_FILE_SIZE:
            raise HTTPException(413, "The original exceeds the preview size limit.")
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(content)) as image:
                if image.format not in ("PNG", "JPEG"):
                    raise HTTPException(415, "Only PNG and JPEG previews are supported.")
                if image.width * image.height > settings.max_image_pixels:
                    raise HTTPException(422, "The image exceeds the preview pixel limit.")
                image = ImageOps.exif_transpose(image)
                image.thumbnail((1100, 800))
                output = BytesIO()
                # Show transparent scans against the same white paper background
                # used by OCR; direct RGB conversion would turn transparency black.
                with image.convert("RGBA") as rgba, Image.new("RGB", image.size, "white") as white:
                    white.paste(rgba, mask=rgba.getchannel("A"))
                    white.save(output, format="PNG")
                return output.getvalue()
    except FileNotFoundError as exc:
        raise HTTPException(404, "The original file is unavailable.") from exc
    except (
        ExtractionError,
        OSError,
        ValueError,
        UnidentifiedImageError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as exc:
        raise HTTPException(422, "The original image cannot be safely previewed.") from exc
