"""Deterministic fictional document fixtures; annotations predate model evaluation."""

import textwrap
from io import BytesIO

import pymupdf
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont


def document_bytes(row):
    lines = [
        part
        for line in row["text"].splitlines()
        for part in (textwrap.wrap(line, 69, replace_whitespace=False) or [""])
    ]
    width, height = 1500, max(1000, 180 + len(lines) * 62)
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    regular = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 36)
    bold = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 40)
    draw.line((65, 45, width - 65, 45), fill="#0f766e", width=5)
    for i, line in enumerate(lines):
        draw.text((65, 85 + i * 62), line, font=bold if i == 0 else regular, fill="#172a3a")
    if row["layout"] == "degraded":
        image = image.resize((660, int(height * 660 / width)))
        image = ImageEnhance.Contrast(image.filter(ImageFilter.GaussianBlur(0.5))).enhance(0.55)
    output = BytesIO()
    image.save(output, format="PNG")
    image.close()
    return output.getvalue()


def scanned_pdf(content):
    with Image.open(BytesIO(content)) as image:
        width, height = image.size
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=width * 72 / 150, height=height * 72 / 150)
        page.insert_image(page.rect, stream=content)
        return pdf.tobytes()
