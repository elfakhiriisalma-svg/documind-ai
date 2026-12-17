"""Real scheduled n8n -> live API/OCR/ML/fields -> PostgreSQL -> Streamlit.

Adds four clearly named synthetic uploads. Never edits original records/reviews.
Requires a prepared/published local n8n store and free 8000/8501/5678 ports.
Owns and stops only its child processes. No mocked network or processing.
"""

import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

import httpx
from dotenv import dotenv_values
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from streamlit.testing.v1 import AppTest

from backend.app.core.config import PROJECT_ROOT, get_settings
from backend.app.models.automation import AutomationJob
from backend.app.models.document import Document
from scripts.check_automation_preservation import verify as preserve
from scripts.evaluate_fields import load_examples
from scripts.n8n_local import start as start_n8n
from scripts.verify_classification import stop, wait_ready
from scripts.verify_fields import sample_bytes


def execution_records():
    database = PROJECT_ROOT / "data/n8n-home/.n8n/database.sqlite"
    with sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute(
            'SELECT id,status,mode,"startedAt","stoppedAt" FROM execution_entity '
            'WHERE "workflowId"=? ORDER BY id',
            ("DocuMindAutomaticM7",),
        ).fetchall()
        result = []
        for row in rows:
            record = dict(row)
            data = db.execute(
                'SELECT data FROM execution_data WHERE "executionId"=?', (row["id"],)
            ).fetchone()
            record["executed_nodes"] = {}
            if data:
                pool = json.loads(data[0])
                cache = {}

                def expand(value):
                    if isinstance(value, str) and value.isdigit() and int(value) < len(pool):
                        index = int(value)
                        target = pool[index]
                        if isinstance(target, str):
                            return target
                        if index not in cache:
                            cache[index] = {} if isinstance(target, dict) else []
                            decoded = expand(target)
                            if isinstance(decoded, dict):
                                cache[index].update(decoded)
                            else:
                                cache[index].extend(decoded)
                        return cache[index]
                    if isinstance(value, dict):
                        return {key: expand(item) for key, item in value.items()}
                    if isinstance(value, list):
                        return [expand(item) for item in value]
                    return value

                decoded = expand(pool[0])
                for name, runs in decoded.get("resultData", {}).get("runData", {}).items():
                    ids = set()
                    for run in runs:
                        for outputs in run.get("data", {}).get("main", []):
                            for item in outputs or []:
                                job = item.get("json", {}).get("job", {})
                                if job.get("id"):
                                    ids.add(job["id"])
                    record["executed_nodes"][name] = sorted(ids)
            result.append(record)
        return result


def wait_job(client, job_id, statuses, timeout=180):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get(f"/api/automation/jobs/{job_id}")
        response.raise_for_status()
        job = response.json()
        if job["status"] in statuses:
            return job
        if job["status"] == "failed":
            raise RuntimeError(f"Verification job failed: {job['error_code']}")
        time.sleep(0.3)
    raise RuntimeError("Scheduled workflow timed out; inspect local n8n log/executions.")


def verify(
    *,
    resume_existing=False,
    prefix="m7-synthetic",
    output_directory=None,
    preservation_check=preserve,
):
    for port in (8000, 8501, 5678):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", port))
    settings = get_settings()
    private = dotenv_values(PROJECT_ROOT / ".env")
    os.environ["BACKEND_URL"] = "http://127.0.0.1:8000"
    os.environ["AUTOMATION_TOKEN"] = private["AUTOMATION_TOKEN"]
    environment = os.environ.copy()
    output = output_directory or PROJECT_ROOT / "data/automation-verification"
    output.mkdir(parents=True, exist_ok=True)
    engine = create_engine(settings.database_url)
    before = preservation_check()
    records_before = {str(row["id"]) for row in execution_records()}
    report = {
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "method": "Real scheduled n8n; live HTTP; AppTest; native PostgreSQL; no mocks",
        "n8n_version": "2.45.7",
        "before": before,
        "results": [],
    }
    examples = {
        row["id"]: row
        for row in load_examples(PROJECT_ROOT / "datasets/field_extraction/development.json")
    }
    api = ui = worker = None
    with (
        (output / "application.log").open("a", encoding="utf-8") as app_log,
        (output / "n8n.log").open("a", encoding="utf-8") as n8n_log,
    ):

        def launch_api(broken=False):
            env = environment.copy()
            if broken:
                env["CLASSIFICATION_MODEL_DIR"] = str(output / "intentionally-missing-model")
            child = subprocess.Popen(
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
                env=env,
                stdout=app_log,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            wait_ready("http://127.0.0.1:8000/health", child)
            return child

        def upload_via_ui(name, text):
            app = AppTest.from_file(str(PROJECT_ROOT / "frontend/app.py")).run(timeout=90)
            assert not app.exception and app.radio[0].value == "Manual"
            app.radio[0].set_value("Automatic Processing").run(timeout=90)
            app.file_uploader[0].set_value((name, sample_bytes(text), "image/png")).run(timeout=90)
            next(b for b in app.button if b.label == "Upload document").click().run(timeout=90)
            assert not app.exception
            identifier = app.session_state["selected_document_id"]
            job = app.session_state[f"automation_job_{identifier}"]
            assert job["status"] == "pending" and job["attempts"] == 0
            return app, identifier, job["id"]

        try:
            api = launch_api()
            ui = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "streamlit",
                    "run",
                    "frontend/app.py",
                    "--server.address=127.0.0.1",
                    "--server.port=8501",
                    "--server.headless=true",
                ],
                cwd=PROJECT_ROOT,
                env=environment,
                stdout=app_log,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            wait_ready("http://127.0.0.1:8501/_stcore/health", ui)
            with httpx.Client(
                base_url="http://127.0.0.1:8000",
                timeout=90,
                headers={"X-Automation-Token": private["AUTOMATION_TOKEN"]},
            ) as client:
                cases = [
                    ("invoice", examples["dev-invoice-en"]["text"]),
                    ("certificate", examples["dev-certificate-en"]["text"]),
                    ("unknown", "ZXQ 123 ABC"),
                ]
                queued = []
                resumed = False
                for category, text in cases:
                    existing = None
                    if resume_existing:
                        with Session(engine) as db:
                            existing = db.execute(
                                select(Document.id, AutomationJob.id)
                                .join(AutomationJob, AutomationJob.document_id == Document.id)
                                .where(Document.original_filename == f"{prefix}-{category}.png")
                                .order_by(Document.created_at.desc())
                            ).first()
                    if existing:
                        resumed = True
                        identifier, job_id = map(str, existing)
                        app = AppTest.from_file(str(PROJECT_ROOT / "frontend/app.py"))
                        app.session_state["selected_document_id"] = identifier
                        app.run(timeout=90)
                        assert not app.exception
                    else:
                        app, identifier, job_id = upload_via_ui(f"{prefix}-{category}.png", text)
                    queued.append((app, identifier, job_id, category))
                # Browser has no processing loop; jobs survive an API restart while n8n is stopped.
                states_before_restart = {
                    job_id: client.get(f"/api/automation/jobs/{job_id}").json()["status"]
                    for _, _, job_id, _ in queued
                }
                stop(api)
                api = launch_api()
                for _, _, job_id, _ in queued:
                    assert (
                        client.get(f"/api/automation/jobs/{job_id}").json()["status"]
                        == (states_before_restart[job_id])
                    )
                report["resumed_existing_synthetic_cases"] = resumed
                worker = start_n8n(n8n_log)
                wait_ready("http://127.0.0.1:5678/healthz/readiness", worker, timeout=420)
                for app, identifier, job_id, expected in queued:
                    job = wait_job(client, job_id, {"ready_for_review", "needs_review"})
                    classification = client.get(
                        f"/api/documents/{identifier}/classification"
                    ).json()
                    assert classification["category"] == expected, classification
                    text = client.get(f"/api/documents/{identifier}/text").json()
                    assert text["method"] == "ocr" and text["ocr_page_count"] == 1
                    next(
                        b for b in app.button if b.label == ("Refresh automatic processing status")
                    ).click().run(timeout=90)
                    assert not app.exception
                    assert any(job["status"] in item.value for item in app.markdown)
                    review = client.get(f"/api/documents/{identifier}/review")
                    if expected == "unknown":
                        # Unknown documents have no field schema/review form. Inspect
                        # their text/category; do not invent a human field review.
                        assert review.status_code == 409
                    else:
                        assert review.status_code == 200 and review.json()["revision"] == 0
                    report["results"].append(
                        {
                            "document_id": identifier,
                            "job": job,
                            "category": classification["category"],
                            "extraction_method": text["method"],
                        }
                    )
                stop(worker)
                worker = None
                stop(api)
                api = launch_api(broken=True)
                _, identifier, job_id = upload_via_ui(
                    f"{prefix}-recovery.png", examples["dev-invoice-en"]["text"]
                )
                stop(api)
                api = launch_api(broken=True)
                assert client.get(f"/api/automation/jobs/{job_id}").json()["status"] == "pending"
                report["queued_while_n8n_stopped_survived_api_restart"] = True
                worker = start_n8n(n8n_log)
                wait_ready("http://127.0.0.1:5678/healthz/readiness", worker, timeout=420)
                retry = wait_job(client, job_id, {"retry_pending"})
                assert retry["current_step"] == "classify" and retry["completed_steps"] == [
                    "extract"
                ]
                extracted_at = client.get(f"/api/documents/{identifier}/text").json()[
                    "extracted_at"
                ]
                stop(worker)
                worker = None
                stop(api)
                api = launch_api()
                worker = start_n8n(n8n_log)
                wait_ready("http://127.0.0.1:5678/healthz/readiness", worker, timeout=420)
                recovered = wait_job(client, job_id, {"ready_for_review", "needs_review"})
                assert recovered["attempts"] == 2
                assert (
                    client.get(f"/api/documents/{identifier}/text").json()["extracted_at"]
                    == extracted_at
                )
                report["recovery"] = {
                    "job": recovered,
                    "ocr_timestamp_preserved": True,
                    "failure_code": retry["error_code"],
                }
                with Session(engine) as db:
                    for result in report["results"]:
                        saved = db.get(AutomationJob, UUID(str(result["job"]["id"])))
                        assert saved.status == result["job"]["status"]
                        assert db.get(Document, saved.document_id).extracted_text
                    assert len(db.scalars(select(AutomationJob)).all()) >= 4
                stop(worker)
                worker = None
                relevant_jobs = {job_id for _, _, job_id, _ in queued} | {job_id}
                report["executions"] = [
                    r
                    for r in execution_records()
                    if (
                        str(r["id"]) not in records_before
                        or any(
                            relevant_jobs.intersection(ids) for ids in r["executed_nodes"].values()
                        )
                    )
                ]
                assert any(
                    r["status"] == "success" and r["mode"] == "trigger"
                    for r in report["executions"]
                )
                for _, _, job_id, category in queued:
                    for node in ("Extract text", "Classify document", "Ready for human review"):
                        assert any(
                            job_id in r["executed_nodes"].get(node, [])
                            for r in report["executions"]
                        ), (job_id, node)
                    fields_executed = any(
                        job_id in r["executed_nodes"].get("Extract fields", [])
                        for r in report["executions"]
                    )
                    assert fields_executed == (category != "unknown")
                report["after"] = preservation_check()
                assert (
                    report["after"]["document_reviews"]["current"]
                    == (before["document_reviews"]["current"])
                )
                assert (
                    report["after"]["review_events"]["current"]
                    == before["review_events"]["current"]
                )
                (output / "report.json").write_text(
                    json.dumps(report, indent=2, default=str), encoding="utf-8"
                )
                print(json.dumps(report, indent=2, default=str))
        finally:
            stop(worker)
            stop(ui)
            stop(api)
            engine.dispose()
    return report


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--resume-existing",
        action="store_true",
        help="Reuse this script's previously uploaded named synthetic cases.",
    )
    parser.add_argument("--prefix", default="m7-synthetic")
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--audit-preservation",
        action="store_true",
        help="Use the November audit's all-row/file baseline after its authorized engine fixes.",
    )
    args = parser.parse_args()
    if not args.prefix.replace("-", "").isalnum() or len(args.prefix) > 64:
        parser.error("Prefix must be 1-64 letters/numbers/hyphens.")
    checker = preserve
    if args.audit_preservation:
        from scripts.audit_preservation import verify as checker
    verify(
        resume_existing=args.resume_existing,
        prefix=args.prefix,
        output_directory=args.output,
        preservation_check=checker,
    )
