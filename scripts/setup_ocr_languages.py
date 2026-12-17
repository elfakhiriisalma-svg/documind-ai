"""Prepare pinned project-local OCR languages; never modify Program Files or .env."""

import argparse
import hashlib
import json
from pathlib import Path

import httpx

from backend.app.core.config import PROJECT_ROOT, get_settings


def prepare(destination: Path):
    metadata = json.loads((PROJECT_ROOT / "datasets/benchmark_v1/ocr-data.json").read_text())
    source = Path(get_settings().tesseract_cmd).parent / "tessdata/eng.traineddata"
    english = source.read_bytes()
    if hashlib.sha256(english).hexdigest() != metadata["eng_sha256"]:
        raise RuntimeError(
            "Installed English data differs from benchmark; do not silently substitute it."
        )
    french = httpx.get(metadata["fra_url"], follow_redirects=True, timeout=60)
    french.raise_for_status()
    if hashlib.sha256(french.content).hexdigest() != metadata["fra_sha256"]:
        raise RuntimeError("French traineddata checksum mismatch")
    destination.mkdir(parents=True, exist_ok=True)
    for language, content in [("eng", english), ("fra", french.content)]:
        target = destination / f"{language}.traineddata"
        if target.exists() and target.read_bytes() != content:
            raise RuntimeError("Existing language file differs; it was preserved")
        target.write_bytes(content)
    print(f"Verified English + French OCR data: {destination}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path, default=PROJECT_ROOT / "data/ocr-languages")
    prepare(parser.parse_args().destination)
