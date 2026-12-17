"""Live OCR/ML/fields -> explicit Streamlit review -> SQL audit -> JSON/CSV.

Adds four synthetic uploads, preserving all prior documents and review history.
Requires native PostgreSQL and free 8000/8501 ports; stops only its own servers.
"""

import argparse
import csv
import json
import os
import socket
import subprocess
import sys
from datetime import datetime, timezone
from io import StringIO
from uuid import UUID

import httpx
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from streamlit.testing.v1 import AppTest

from backend.app.core.config import PROJECT_ROOT, get_settings
from backend.app.models.document import Document
from backend.app.models.review import DocumentReview, ReviewEvent
from scripts.evaluate_fields import load_examples
from scripts.verify_classification import snapshot, stop, wait_ready
from scripts.verify_fields import sample_bytes


def review_snapshot(engine) -> dict:
    result = {}
    with Session(engine) as db:
        for model in (DocumentReview, ReviewEvent):
            for row in db.scalars(select(model)):
                result[f"{model.__tablename__}/{row.id}"] = json.dumps(
                    {column.name: getattr(row, column.name) for column in model.__table__.columns},
                    default=str,
                    sort_keys=True,
                )
    return result


def click(app, label: str) -> None:
    next(button for button in app.button if button.label == label).click().run(timeout=120)
    assert not app.exception


def verify() -> dict:
    settings = get_settings()
    for port in (8000, 8501):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", port))
    engine = create_engine(settings.database_url, connect_args={"connect_timeout": 5})
    before, before_reviews = snapshot(engine, settings), review_snapshot(engine)
    examples = {
        row["id"]: row
        for row in load_examples(PROJECT_ROOT / "datasets/field_extraction/development.json")
    }
    output = PROJECT_ROOT / "data/review-verification"
    output.mkdir(parents=True, exist_ok=True)
    prior_url = os.environ.get("BACKEND_URL")
    base = "http://127.0.0.1:8000"
    os.environ["BACKEND_URL"] = base
    environment = os.environ.copy()
    api = ui = None
    report = {
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "database_port": settings.postgres_port,
        "method": (
            "Streamlit AppTest explicit forms -> live HTTP -> real OCR/ML/rules -> "
            "native SQL review/audit -> backend exports; no mocks"
        ),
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
            for source_id, pdf in (
                ("dev-invoice-en", False),
                ("dev-certificate-en", False),
                ("dev-contract-en", True),
                ("dev-form-blank", False),
            ):
                row = examples[source_id]
                text = row["text"]
                if row["category"] == "contract":
                    text = text.replace("Expiration Date: 2027-10-31\n", "")
                content = sample_bytes(text, pdf)
                filename = f"m6-review-{source_id}.{'pdf' if pdf else 'png'}"
                (output / filename).write_bytes(content)
                app = AppTest.from_file(str(PROJECT_ROOT / "frontend/app.py")).run(timeout=120)
                assert not app.exception
                app.file_uploader[0].set_value(
                    (filename, content, "application/pdf" if pdf else "image/png")
                ).run(timeout=120)
                click(app, "Upload document")
                identifier = app.session_state["selected_document_id"]
                path = f"/api/documents/{identifier}"
                click(app, "Extract Text")
                ocr = httpx.get(base + path + "/text").raise_for_status().json()
                assert ocr["status"] == "processed" and ocr["method"] == "ocr"
                click(app, "Classify Document")
                classification = (
                    httpx.get(base + path + "/classification").raise_for_status().json()
                )
                assert (
                    classification["status"] == "classified"
                    and classification["category"] == row["category"]
                ), classification
                click(app, "Extract Information")
                machine = httpx.get(base + path + "/fields").raise_for_status().json()
                opened = httpx.get(base + path + "/review").raise_for_status().json()
                assert opened["revision"] == 0 and opened["status"] == "pending_review"
                for widget in app.selectbox:
                    if widget.label.startswith("Decision:"):
                        widget.set_value("Confirm machine value")
                correction = None
                if row["category"] == "invoice":
                    correction = ("total_amount", "2450.00")
                elif row["category"] == "certificate":
                    correction = ("recipient_name", "Omar Valé")
                if correction:
                    field, value = correction
                    next(w for w in app.selectbox if w.label == f"Decision: {field}").set_value(
                        "Correct value"
                    )
                    next(w for w in app.text_area if w.label == f"Review value: {field}").set_value(
                        value
                    )
                    next(w for w in app.text_input if w.label == f"Explanation: {field}").set_value(
                        "Fictional human correction for verification"
                    )
                if row["category"] == "contract":
                    assert machine["data"]["expiration_date"] is None
                    next(
                        w for w in app.text_input if w.label == "Explanation: expiration_date"
                    ).set_value("Reviewed optional date: genuinely absent")
                if row["category"] == "form":
                    next(
                        w for w in app.selectbox if w.label == "Decision: applicant_name"
                    ).set_value("Unresolved")
                click(app, "Save review draft")
                draft = httpx.get(base + path + "/review").raise_for_status().json()
                assert draft["revision"] == 1 and draft["status"] != "approved"
                click(app, "Approve saved review")
                current = httpx.get(base + path + "/review").raise_for_status().json()
                expected_approved = row["category"] != "form"
                assert current["status"] == ("approved" if expected_approved else "needs_review"), (
                    current
                )
                if not expected_approved:
                    assert any(
                        "unresolved fields block approval" in item.value for item in app.error
                    )
                click(app, "Prepare JSON and CSV exports")
                assert any(w.label == "Download reviewed JSON" for w in app.get("download_button"))
                assert any(w.label == "Download reviewed CSV" for w in app.get("download_button"))
                params = {"approved": str(expected_approved).lower()}
                json_response = httpx.get(
                    base + path + "/export/json", params=params
                ).raise_for_status()
                csv_response = httpx.get(
                    base + path + "/export/csv", params=params
                ).raise_for_status()
                json_path, csv_path = (
                    output / f"{row['category']}.json",
                    output / f"{row['category']}.csv",
                )
                json_path.write_bytes(json_response.content)
                csv_path.write_bytes(csv_response.content)
                exported = json.loads(json_path.read_text(encoding="utf-8"))
                exported_csv = next(
                    csv.DictReader(StringIO(csv_path.read_text(encoding="utf-8-sig")))
                )
                assert exported["machine_fields"] == machine["data"]
                assert exported["value_basis"] == (
                    "human_approved" if expected_approved else "review_draft"
                )
                if correction:
                    field, value = correction
                    assert exported["effective_fields"][field] == value
                    assert exported_csv[field] == (
                        "\t" + value if field == "total_amount" else value
                    )
                    assert machine["data"][field] != value
                if row["category"] == "contract":
                    assert (
                        exported["effective_fields"]["expiration_date"] is None
                        and exported_csv["expiration_date"] == ""
                    )
                if row["category"] == "form":
                    assert exported["effective_fields"]["applicant_name"] is None
                    assert exported_csv["review_status"] == "needs_review"
                    assert httpx.get(base + path + "/export/json?approved=true").status_code == 409
                history = (
                    httpx.get(base + path + "/review/history?limit=100").raise_for_status().json()
                )
                assert history["total"] >= len(current["fields"]) + 2
                with Session(engine) as db:
                    doc = db.get(Document, UUID(identifier))
                    saved = db.scalar(
                        select(DocumentReview).where(DocumentReview.document_id == doc.id)
                    )
                    events = db.scalars(
                        select(ReviewEvent).where(ReviewEvent.document_id == doc.id)
                    ).all()
                    assert (
                        doc.fields_payload["data"]
                        == saved.machine_snapshot["data"]
                        == machine["data"]
                    )
                    assert saved.status == current["status"] and len(events) == history["total"]
                    assert (settings.upload_directory / doc.stored_path).read_bytes() == content
                    assert doc.extracted_text == ocr["extracted_text"]
                    assert all(event.created_at.tzinfo for event in events)
                assert httpx.get(base + path + "/fields").json() == machine
                report["results"].append(
                    {
                        "document_id": identifier,
                        "filename": filename,
                        "category": row["category"],
                        "ocr": ocr,
                        "classification": classification,
                        "machine": machine,
                        "review": current,
                        "history": history,
                        "json_export": exported,
                        "csv_export": exported_csv,
                        "export_files_read_back": True,
                        "sql_and_original_preservation_verified": True,
                        "ui_review_and_export_controls_verified": True,
                    }
                )
                print(
                    f"Verified {filename}: {current['status']}, {history['total']} audit events",
                    flush=True,
                )
            stop(api)
            api = launch(
                ["uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", "8000"]
            )
            wait_ready(base + "/health", api)
            report["backend_pid_after"] = api.pid
            assert report["backend_pid_after"] != report["backend_pid_before"]
            for row in report["results"]:
                path = f"/api/documents/{row['document_id']}"
                assert httpx.get(base + path + "/review").json() == row["review"]
                assert httpx.get(base + path + "/fields").json() == row["machine"]
                assert httpx.get(base + path + "/review/history?limit=100").json() == row["history"]
                exported = httpx.get(base + path + "/export/json").raise_for_status().json()
                assert exported["effective_fields"] == row["json_export"]["effective_fields"]
                assert exported["review"] == row["json_export"]["review"]
            fresh = AppTest.from_file(str(PROJECT_ROOT / "frontend/app.py")).run(timeout=120)
            assert not fresh.exception and any(
                "Review state:" in item.value for item in fresh.caption
            )
            after, after_reviews = snapshot(engine, settings), review_snapshot(engine)
            assert all(after[key] == value for key, value in before.items())
            assert all(after_reviews[key] == value for key, value in before_reviews.items())
            report.update(
                previous_documents_preserved=len(before),
                previous_review_records_preserved=len(before_reviews),
                documents_after=len(after),
                restart_verified=True,
                fresh_streamlit_session_verified=True,
            )
            (PROJECT_ROOT / "docs/human-review-verification.json").write_text(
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


def verify_source_guard() -> dict:
    """Additional live first-save race check after the four-category verification."""
    settings = get_settings()
    base = "http://127.0.0.1:8000"
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 8000))
    report_path = PROJECT_ROOT / "docs/human-review-verification.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    engine = create_engine(settings.database_url, connect_args={"connect_timeout": 5})
    before, before_reviews = snapshot(engine, settings), review_snapshot(engine)
    prior = os.environ.get("BACKEND_URL")
    os.environ["BACKEND_URL"] = base
    output = PROJECT_ROOT / "data/review-verification"
    api = None
    with (output / "source-guard.log").open("a", encoding="utf-8") as log:

        def launch():
            return subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "backend.app.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "8000",
                ],
                cwd=PROJECT_ROOT,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )

        try:
            api = launch()
            wait_ready(base + "/health", api)
            first_pid = api.pid
            row = next(
                row
                for row in load_examples(
                    PROJECT_ROOT / "datasets/field_extraction/development.json"
                )
                if row["id"] == "dev-invoice-en"
            )
            content = sample_bytes(row["text"])
            app = AppTest.from_file(str(PROJECT_ROOT / "frontend/app.py")).run(timeout=120)
            app.file_uploader[0].set_value(("m6-source-guard.png", content, "image/png")).run(
                timeout=120
            )
            for label in (
                "Upload document",
                "Extract Text",
                "Classify Document",
                "Extract Information",
            ):
                click(app, label)
            identifier = app.session_state["selected_document_id"]
            path = f"/api/documents/{identifier}"
            opened = httpx.get(base + path + "/review").raise_for_status().json()
            assert httpx.post(base + path + "/extract-fields?reprocess=true").status_code == 200
            stale = httpx.patch(
                base + path + "/review",
                json={
                    "expected_revision": 0,
                    "expected_source_fingerprint": opened["source_fingerprint"],
                    "changes": {"total_amount": {"action": "confirm"}},
                },
            )
            assert stale.status_code == 409
            fresh = httpx.get(base + path + "/review").raise_for_status().json()
            assert (
                fresh["revision"] == 0
                and fresh["source_fingerprint"] != opened["source_fingerprint"]
            )
            app.run(timeout=120)
            for widget in app.selectbox:
                if widget.label.startswith("Decision:"):
                    widget.set_value("Confirm machine value")
            next(w for w in app.selectbox if w.label == "Decision: total_amount").set_value(
                "Correct value"
            )
            next(w for w in app.text_area if w.label == "Review value: total_amount").set_value(
                "2450.00"
            )
            for label in (
                "Save review draft",
                "Approve saved review",
                "Prepare JSON and CSV exports",
            ):
                click(app, label)
            saved = httpx.get(base + path + "/review").raise_for_status().json()
            assert saved["status"] == "approved" and not saved["stale"]
            json_response = httpx.get(base + path + "/export/json?approved=true").raise_for_status()
            csv_response = httpx.get(base + path + "/export/csv?approved=true").raise_for_status()
            (output / "source-guard.json").write_bytes(json_response.content)
            (output / "source-guard.csv").write_bytes(csv_response.content)
            assert (
                json.loads((output / "source-guard.json").read_text(encoding="utf-8"))[
                    "effective_fields"
                ]["total_amount"]
                == "2450.00"
            )
            parsed_csv = next(
                csv.DictReader(
                    StringIO((output / "source-guard.csv").read_text(encoding="utf-8-sig"))
                )
            )
            assert parsed_csv["total_amount"] == "\t2450.00"
            stop(api)
            api = launch()
            wait_ready(base + "/health", api)
            assert api.pid != first_pid
            assert httpx.get(base + path + "/review").json() == saved
            for case in report["results"]:
                current = (
                    httpx.get(base + f"/api/documents/{case['document_id']}/review")
                    .raise_for_status()
                    .json()
                )
                old = case["review"]
                assert {key: current[key] for key in old} == old
                case["review"] = current
            after, after_reviews = snapshot(engine, settings), review_snapshot(engine)
            assert all(after[key] == value for key, value in before.items())
            assert all(after_reviews[key] == value for key, value in before_reviews.items())
            report["source_guard_verification"] = {
                "document_id": identifier,
                "stale_first_save_http_status": stale.status_code,
                "revision_after_rejection": fresh["revision"],
                "final_review": saved,
                "exports_read_back": True,
                "restart_verified": True,
                "prior_documents_preserved": len(before),
                "prior_review_rows_and_events_preserved": len(before_reviews),
                "documents_after": len(after),
                "all_four_main_results_rechecked_on_final_backend": True,
            }
            report_path.write_text(
                json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            return report
        finally:
            stop(api)
            engine.dispose()
            if prior is None:
                os.environ.pop("BACKEND_URL", None)
            else:
                os.environ["BACKEND_URL"] = prior


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-guard-only", action="store_true")
    args = parser.parse_args()
    result = verify_source_guard() if args.source_guard_only else verify()
    print(
        json.dumps(
            {
                "cases": len(result["results"]),
                "preserved": result["previous_documents_preserved"],
                "restart_verified": result["restart_verified"],
            },
            indent=2,
        )
    )
