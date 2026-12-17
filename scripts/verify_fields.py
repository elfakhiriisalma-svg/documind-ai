"""Live HTTP/Streamlit/native PostgreSQL verification of OCR -> ML -> fields.

Creates six clearly named synthetic application uploads; preserves existing rows.
Uses the current trained model without retraining. Requires free ports 8000/8501.
"""

import json
import os
import socket
import subprocess
import sys
import textwrap
from datetime import datetime, timezone
from io import BytesIO
from uuid import UUID

import httpx
import pymupdf
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from streamlit.testing.v1 import AppTest

from backend.app.core.config import PROJECT_ROOT, get_settings
from backend.app.models.document import Document
from scripts.evaluate_fields import count_fields, load_examples
from scripts.verify_classification import snapshot, stop, wait_ready
from scripts.verify_ocr import character_error_rate


def sample_bytes(text: str, pdf: bool = False) -> bytes:
    lines = [
        part
        for line in text.splitlines()
        for part in (textwrap.wrap(line, width=78, replace_whitespace=False) or [""])
    ]
    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 38)
    output = BytesIO()
    width, height = 1700, max(900, 160 + len(lines) * 62)
    with Image.new("RGB", (width, height), "white") as image:
        draw = ImageDraw.Draw(image)
        for index, line in enumerate(lines):
            draw.text((70, 70 + index * 62), line, fill="black", font=font)
        image.save(output, format="PNG", dpi=(150, 150))
    if not pdf:
        return output.getvalue()
    with pymupdf.open() as document:
        page = document.new_page(width=width * 72 / 150, height=height * 72 / 150)
        page.insert_image(page.rect, stream=output.getvalue())
        return document.tobytes()


def verify() -> dict:
    settings = get_settings()
    for port in (8000, 8501):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", port))
    engine = create_engine(settings.database_url, connect_args={"connect_timeout": 5})
    before = snapshot(engine, settings)
    output = PROJECT_ROOT / "data/field-verification"
    output.mkdir(parents=True, exist_ok=True)
    examples = {
        row["id"]: row
        for row in load_examples(PROJECT_ROOT / "datasets/field_extraction/development.json")
    }
    selections = [
        ("dev-invoice-en", False),
        ("dev-invoice-en", True),
        ("dev-certificate-en", False),
        ("dev-contract-en", False),
        ("dev-form-en", False),
        ("dev-form-blank", False),
    ]
    prior_url = os.environ.get("BACKEND_URL")
    base = "http://127.0.0.1:8000"
    os.environ["BACKEND_URL"] = base
    environment = os.environ.copy()
    api = ui = None
    report = {
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "method": (
            "Streamlit AppTest controls -> live HTTP -> "
            "actual Tesseract/ML/rules -> native PostgreSQL; no mocks"
        ),
        "database_port": settings.postgres_port,
        "results": [],
    }
    with (output / "application.log").open("a", encoding="utf-8") as log:

        def launch(arguments):
            return subprocess.Popen(
                [sys.executable, "-m", *arguments],
                cwd=PROJECT_ROOT,
                env=environment,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )

        try:
            api = launch(
                ["uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", "8000"]
            )
            wait_ready(base + "/health", api)
            report["backend_pid_before"] = api.pid
            ui = launch(
                [
                    "streamlit",
                    "run",
                    "frontend/app.py",
                    "--server.headless=true",
                    "--server.address=127.0.0.1",
                    "--server.port=8501",
                ]
            )
            wait_ready("http://127.0.0.1:8501/_stcore/health", ui)
            for identifier, pdf in selections:
                row = examples[identifier]
                extension = "pdf" if pdf else "png"
                name = f"m5-verification-{identifier}.{extension}"
                content = sample_bytes(row["text"], pdf)
                (output / name).write_bytes(content)
                app = AppTest.from_file(str(PROJECT_ROOT / "frontend/app.py")).run(timeout=90)
                assert not app.exception
                app.file_uploader[0].set_value(
                    (name, content, "application/pdf" if pdf else "image/png")
                ).run(timeout=90)
                next(b for b in app.button if b.label == "Upload document").click().run(timeout=90)
                assert not app.exception and any("metadata saved" in x.value for x in app.success)
                identifier = app.session_state["selected_document_id"]
                path = f"/api/documents/{identifier}"
                next(b for b in app.button if b.label == "Extract Text").click().run(timeout=90)
                assert not app.exception
                extraction = httpx.get(base + path + "/text").raise_for_status().json()
                assert extraction["status"] == "processed" and extraction["method"] == "ocr"
                assert extraction["ocr_page_count"] == extraction["page_count"] == 1
                next(b for b in app.button if b.label == "Classify Document").click().run(
                    timeout=90
                )
                assert not app.exception
                classification = (
                    httpx.get(base + path + "/classification").raise_for_status().json()
                )
                assert (
                    classification["status"] == "classified"
                    and classification["category"] == row["category"]
                ), classification
                next(b for b in app.button if b.label == "Extract Information").click().run(
                    timeout=90
                )
                assert not app.exception
                fields = httpx.get(base + path + "/fields").raise_for_status().json()
                assert fields["status"] in ("extracted", "needs_review"), fields
                comparison = count_fields(row["ground_truth"], fields["data"])
                assert not comparison["errors"], comparison["errors"]
                for item in fields["evidence"]:
                    assert (
                        extraction["extracted_text"][item["start"] : item["end"]] == item["snippet"]
                    )
                assert any(
                    "Field" in frame.value.columns and "Value" in frame.value.columns
                    for frame in app.dataframe
                )
                assert any(
                    button.label == "Download extracted information (.json)"
                    for button in app.get("download_button")
                )
                if row["id"] == "dev-form-blank":
                    assert fields["review_required"] and any(
                        "Review required" in x.value for x in app.warning
                    )
                with Session(engine) as db:
                    saved = db.get(Document, UUID(identifier))
                    assert saved.fields_payload["data"] == fields["data"]
                    assert saved.fields_extracted_at.tzinfo is not None
                    assert (settings.upload_directory / saved.stored_path).read_bytes() == content
                assert httpx.get(base + path + "/text").json() == extraction
                assert httpx.get(base + path + "/classification").json() == classification
                report["results"].append(
                    {
                        "id": identifier,
                        "filename": name,
                        "ground_truth": row["ground_truth"],
                        "ocr": extraction,
                        "classification": classification,
                        "fields": fields,
                        "normalized_cer": character_error_rate(
                            row["text"], extraction["extracted_text"]
                        ),
                        "field_comparison": comparison,
                        "ui_display_and_json_download_verified": True,
                        "sql_persistence_and_original_file_verified": True,
                    }
                )
                print(f"Verified {name}: {fields['status']}", flush=True)
            stop(api)
            api = launch(
                ["uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", "8000"]
            )
            wait_ready(base + "/health", api)
            report["backend_pid_after"] = api.pid
            assert report["backend_pid_after"] != report["backend_pid_before"]
            for row in report["results"]:
                path = f"/api/documents/{row['id']}"
                assert httpx.get(base + path + "/fields").json() == row["fields"]
                assert (
                    httpx.post(base + path + "/extract-fields", timeout=30).json() == row["fields"]
                )
                assert httpx.get(base + path + "/text").json() == row["ocr"]
                assert httpx.get(base + path + "/classification").json() == row["classification"]
            fresh = AppTest.from_file(str(PROJECT_ROOT / "frontend/app.py")).run(timeout=90)
            assert not fresh.exception and any(
                button.label == "Download extracted information (.json)"
                for button in fresh.get("download_button")
            )
            after = snapshot(engine, settings)
            assert all(after[key] == value for key, value in before.items())
            report.update(
                previous_records_preserved=len(before),
                records_after=len(after),
                restart_persistence_verified=True,
                fresh_streamlit_session_verified=True,
                streamlit_server_health_verified=True,
            )
            (PROJECT_ROOT / "docs/field-extraction-verification.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            return report
        finally:
            stop(ui)
            stop(api)
            engine.dispose()
            if prior_url is None:
                os.environ.pop("BACKEND_URL", None)
            else:
                os.environ["BACKEND_URL"] = prior_url


if __name__ == "__main__":
    result = verify()
    print(
        json.dumps(
            {
                "verified_cases": len(result["results"]),
                "preserved": result["previous_records_preserved"],
                "restart_verified": result["restart_persistence_verified"],
            },
            indent=2,
        )
    )
