"""Small generated documents used only by tests; no demo records are seeded."""

from io import BytesIO

import pymupdf
from PIL import Image, ImageDraw, ImageFont


def sample_image(text: str = "DOCUMIND 12345", format_name: str = "PNG") -> bytes:
    output = BytesIO()
    with Image.new("RGB", (1000, 240), "white") as image:
        ImageDraw.Draw(image).text(
            (50, 75), text, fill="black", font=ImageFont.load_default(size=64)
        )
        image.save(output, format=format_name)
    return output.getvalue()


def sample_pdf(pages: list[tuple[str, str]], *, encrypted: bool = False) -> bytes:
    with pymupdf.open() as document:
        for kind, text in pages:
            page = document.new_page(width=600, height=300)
            if kind == "digital":
                page.insert_text((40, 70), text, fontsize=16)
            elif kind == "scan":
                page.insert_image(page.rect, stream=sample_image(text))
            elif kind != "blank":
                raise ValueError("Unknown test page kind")
        options = {}
        if encrypted:
            options = {
                "encryption": pymupdf.PDF_ENCRYPT_AES_256,
                "owner_pw": "test-owner",
                "user_pw": "test-user",
            }
        return document.tobytes(**options)
