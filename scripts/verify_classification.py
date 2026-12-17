"""Live Streamlit -> HTTP FastAPI -> real OCR/ML -> PostgreSQL verification.

Creates two synthetic uploads in the configured application database. It never
deletes or edits existing documents. Requires free ports 8000 and 8501; starts
and stops only its own API/UI child processes. No mocked requests or predictions.
"""

import hashlib
import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from uuid import UUID

import httpx
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from streamlit.testing.v1 import AppTest

from backend.app.core.config import PROJECT_ROOT, get_settings
from backend.app.models.document import Document
from ml.artifacts import load_current
from scripts.verify_ocr import INVOICE, character_error_rate, invoice_image

CERTIFICATE = (
    "CERTIFICATE OF COMPLETION\n"
    "This certifies that Omar Vale completed\n"
    "the data science training course.\n"
    "Awarded by Coral Academy on 30 October.\n"
    "Director signature and official seal."
)


def wait_ready(url: str, process: subprocess.Popen, *, timeout: int = 90) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("Verification child process stopped; inspect the local log.")
        try:
            if httpx.get(url, timeout=2).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.2)
    raise RuntimeError("Verification server startup timed out.")


def stop(process: subprocess.Popen | None) -> None:
    if process is not None and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)


def snapshot(engine, settings) -> dict:
    """Hash existing rows/files, including extraction and classification metadata."""
    with Session(engine) as db:
        return {
            str(doc.id): {
                "row": json.dumps(
                    {
                        column.name: getattr(doc, column.name)
                        for column in Document.__table__.columns
                    },
                    default=str,
                    sort_keys=True,
                ),
                "file_sha256": hashlib.sha256(
                    (settings.upload_directory / doc.stored_path).read_bytes()
                ).hexdigest(),
            }
            for doc in db.scalars(select(Document)).all()
        }


def verify() -> dict:
    settings = get_settings()
    _, metadata = load_current(settings.model_directory)
    for port in (8000, 8501):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", port))  # Fail safely if an existing application owns the port.
    engine = create_engine(settings.database_url, connect_args={"connect_timeout": 5})
    before = snapshot(engine, settings)
    output = PROJECT_ROOT / "data/classification-verification"
    output.mkdir(parents=True, exist_ok=True)
    base_url = "http://127.0.0.1:8000"
    original_url = os.environ.get("BACKEND_URL")
    os.environ["BACKEND_URL"] = base_url
    environment = os.environ.copy()
    api = ui = None
    report = {
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "model_version": metadata["version"],
        "verification_method": (
            "Streamlit AppTest controls with live HTTP servers and native PostgreSQL; no mocks"
        ),
        "database": {
            "host": settings.postgres_host,
            "port": settings.postgres_port,
            "name": settings.postgres_db,
        },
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
            wait_ready(base_url + "/health", api)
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
            for category, expected in (("invoice", INVOICE), ("certificate", CERTIFICATE)):
                content = invoice_image(expected)
                filename = f"m4-verification-{category}.png"
                (output / filename).write_bytes(content)
                app = AppTest.from_file(str(PROJECT_ROOT / "frontend/app.py")).run(timeout=60)
                assert not app.exception
                app.file_uploader[0].set_value((filename, content, "image/png")).run(timeout=60)
                next(b for b in app.button if b.label == "Upload document").click().run(timeout=60)
                assert not app.exception and any("metadata saved" in x.value for x in app.success)
                document_id = app.session_state["selected_document_id"]
                path = f"/api/documents/{document_id}"
                next(b for b in app.button if b.label == "Extract Text").click().run(timeout=60)
                assert not app.exception and app.code
                text_result = httpx.get(base_url + path + "/text").raise_for_status().json()
                assert text_result["status"] == "processed" and text_result["method"] == "ocr"
                assert text_result["ocr_page_count"] == 1
                assert app.code[0].value == text_result["extracted_text"]
                next(b for b in app.button if b.label == "Classify Document").click().run(
                    timeout=60
                )
                assert not app.exception
                result = httpx.get(base_url + path + "/classification").raise_for_status().json()
                assert result["category"] == category and result["status"] == "classified", result
                assert any("Predicted category:" in item.value for item in app.success)
                metric = next(
                    item for item in app.metric if item.label == "Model confidence estimate"
                )
                assert metric.value == f"{result['confidence']:.1%}"
                assert category in app.dataframe[0].value["Classification"].tolist()
                assert httpx.get(base_url + path + "/text").json() == text_result
                with Session(engine) as db:
                    saved = db.get(Document, UUID(document_id))
                    assert saved.classification_category == category
                    assert saved.classification_confidence == result["confidence"]
                    assert saved.extracted_text == text_result["extracted_text"]
                    assert saved.classified_at.tzinfo is not None
                    assert (settings.upload_directory / saved.stored_path).read_bytes() == content
                report["results"].append(
                    {
                        "document_id": document_id,
                        "filename": filename,
                        "expected_category": category,
                        "expected_text": expected,
                        "extraction": text_result,
                        "classification": result,
                        "normalized_cer": character_error_rate(
                            expected, text_result["extracted_text"]
                        ),
                        "ui_display_verified": True,
                        "sql_persistence_verified": True,
                    }
                )
            stop(api)
            api = launch(
                ["uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", "8000"]
            )
            wait_ready(base_url + "/health", api)
            report["backend_pid_after"] = api.pid
            assert report["backend_pid_after"] != report["backend_pid_before"]
            for row in report["results"]:
                path = f"/api/documents/{row['document_id']}"
                assert (
                    httpx.get(base_url + path + "/classification").json() == row["classification"]
                )
                assert httpx.get(base_url + path + "/text").json() == row["extraction"]
                cached = (
                    httpx.post(base_url + path + "/classify", timeout=30).raise_for_status().json()
                )
                assert cached == row["classification"] and cached["cached"]
            fresh = AppTest.from_file(str(PROJECT_ROOT / "frontend/app.py")).run(timeout=60)
            assert not fresh.exception and any(
                "Predicted category:" in x.value for x in fresh.success
            )
            after = snapshot(engine, settings)
            assert all(after[key] == value for key, value in before.items())
            report["previous_records_preserved"] = len(before)
            report["backend_restart_persistence_verified"] = True
            report["fresh_streamlit_session_verified"] = True
            report["streamlit_server_health_verified"] = True
            report["total_records_after"] = len(after)
            (PROJECT_ROOT / "docs/classification-verification.json").write_text(
                json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            return report
        finally:
            stop(ui)
            stop(api)
            engine.dispose()
            if original_url is None:
                os.environ.pop("BACKEND_URL", None)
            else:
                os.environ["BACKEND_URL"] = original_url


if __name__ == "__main__":
    result = verify()
    print(
        json.dumps(
            {
                "model": result["model_version"],
                "preserved": result["previous_records_preserved"],
                "restart_verified": result["backend_restart_persistence_verified"],
                "predictions": [
                    {
                        "category": row["classification"]["category"],
                        "confidence": row["classification"]["confidence"],
                        "ocr_cer": row["normalized_cer"],
                    }
                    for row in result["results"]
                ],
            },
            indent=2,
        )
    )
