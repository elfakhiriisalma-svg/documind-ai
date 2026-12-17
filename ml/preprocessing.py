"""Conservative normalization shared by training and prediction."""

import re
import unicodedata


def normalize_text(text: str) -> str:
    if not isinstance(text, str):
        raise TypeError("Document text must be a string.")
    text = unicodedata.normalize("NFKC", text)
    # Join words broken by OCR line wrapping; preserve ordinary hyphens and numbers.
    text = re.sub(r"(?<=[^\W\d_])-\r?\n(?=[^\W\d_])", "", text)
    text = "".join(
        char if not unicodedata.category(char).startswith("C") else (" " if char.isspace() else "")
        for char in text
    )
    return " ".join(text.split())


def normalize_for_model(text: str) -> str:
    """Case folding affects ML features only; stored OCR text is never edited."""
    return normalize_text(text).casefold()
