"""Real folder importer -> HTTP -> worker -> OCR/ML -> PostgreSQL verification.

Creates and retains a unique test schema and fictional files. Never selects a
production account, modifies its key or consumes its processing queue.
"""

import json
import os
import re
import secrets
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import httpx
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema

from backend.app.core.config import PROJECT_ROOT, get_settings
from backend.app.db.session import get_db
from backend.app.main import create_app
from backend.app.models.document import Document
from backend.app.models.identity import User
from backend.app.models.review import DocumentReview, ReviewEvent
from backend.app.services.identity import PASSWORDS
from scripts.local_stack import stop_owned, wait_ready
from scripts.verify_fields import sample_bytes
from tests.helpers import migrate


def create_verification_app():
    directory = Path(os.environ["FOLDER_AUTOMATION_VERIFICATION_DIR"])
    config = json.loads((directory / "runtime.json").read_text())
    schema = config["schema"]
    if not re.fullmatch(r"folder_verify_[0-9a-f]{32}", schema):
        raise RuntimeError("Invalid isolated folder verification schema.")
    settings = get_settings()
    settings.public_base_url = "http://127.0.0.1:8011"
    settings.uploads_dir = directory / "uploads"
    settings.integration_credentials_dir = directory / "keys"
    engine = create_engine(
        settings.database_url.set(database="documind_test"),
        connect_args={"options": "-csearch_path=" + schema},
    )
    app = create_app()

    def database():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = database
    return app


def verify():
    # Refuse to interfere with a listener, even if it happens to be another test.
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 8011))
    directory = PROJECT_ROOT / "data/folder-automation-verification" / uuid4().hex
    directory.mkdir(parents=True)
    schema = "folder_verify_" + uuid4().hex
    url = get_settings().database_url.set(database="documind_test")
    control = create_engine(url, connect_args={"connect_timeout": 5})
    with control.begin() as db:
        db.execute(CreateSchema(schema))
    control.dispose()
    engine = create_engine(url, connect_args={"options": "-csearch_path=" + schema})
    migrate(engine)
    password = secrets.token_urlsafe(24)
    with Session(engine) as db:
        for name in ("folder-owner", "folder-outsider"):
            db.add(
                User(
                    email=name + "@example.test",
                    name=name,
                    role="user",
                    active=True,
                    password_hash=PASSWORDS.hash(password),
                )
            )
        db.commit()
    (directory / "runtime.json").write_text(json.dumps({"schema": schema}))
    (directory / "browser-access.json").write_text(
        json.dumps({"email": "folder-owner@example.test", "password": password})
    )
    inbox = directory / "inbox"
    inbox.mkdir()
    examples = json.loads((PROJECT_ROOT / "datasets/field_extraction/development.json").read_text())
    examples = {row["id"]: row for row in examples["documents"]}
    for category in ("invoice", "certificate"):
        (inbox / ("fictional-" + category + ".png")).write_bytes(
            sample_bytes(examples["dev-" + category + "-en"]["text"])
        )
    (inbox / "fictional-unknown.png").write_bytes(sample_bytes("ZXQ 123 ABC"))
    environment = dict(os.environ, FOLDER_AUTOMATION_VERIFICATION_DIR=str(directory))
    children = []
    report = {
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "schema": schema,
        "real_http_worker_ocr": True,
        "mocked_ocr": False,
        "results": [],
    }
    with (directory / "runtime.log").open("a", encoding="utf-8") as log:

        def launch(module, *args):
            child = subprocess.Popen(
                [sys.executable, "-m", module, *args],
                cwd=PROJECT_ROOT,
                env=environment,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            children.append(child)
            return child

        def api():
            child = launch(
                "uvicorn",
                "scripts.verify_folder_automation:create_verification_app",
                "--factory",
                "--host",
                "127.0.0.1",
                "--port",
                "8011",
            )
            wait_ready("http://127.0.0.1:8011/health", child)
            return child

        try:
            server = api()
            with httpx.Client(
                base_url="http://127.0.0.1:8011", timeout=60, trust_env=False
            ) as owner:

                def signin(client, name):
                    csrf = client.get("/api/auth/csrf").json()["csrf_token"]
                    response = client.post(
                        "/api/auth/login",
                        json={"email": name + "@example.test", "password": password},
                        headers={"X-CSRF-Token": csrf},
                    )
                    response.raise_for_status()
                    client.headers["X-CSRF-Token"] = response.json()["csrf_token"]

                signin(owner, "folder-owner")
                owner.post("/api/platform/workflow/ingress-key").raise_for_status()
                credential = next((directory / "keys").glob("*.json"))

                def importer():
                    child = launch(
                        "scripts.folder_automation",
                        "--folder",
                        str(inbox),
                        "--credential-file",
                        str(credential),
                        "--state-dir",
                        str(directory / "state"),
                        "--once",
                    )
                    assert child.wait(timeout=90) == 0, "Importer failed; inspect private log."

                importer()
                assert owner.get("/api/platform/jobs").json()["total"] == 3
                assert all(
                    j["status"] == "pending"
                    for j in owner.get("/api/platform/jobs").json()["items"]
                )
                # There was no worker: jobs must survive both importer and API restart.
                stop_owned(server)
                server = api()
                importer()
                assert owner.get("/api/platform/jobs").json()["total"] == 3
                report["queued_jobs_survived_api_restart"] = True
                report["importer_restart_no_duplicate_jobs"] = True
                worker = launch(
                    "scripts.automation_worker", "--backend-url", "http://127.0.0.1:8011"
                )
                deadline = time.monotonic() + 160
                while time.monotonic() < deadline:
                    assert worker.poll() is None, "Verification worker exited unexpectedly."
                    jobs = owner.get("/api/platform/jobs").json()["items"]
                    if all(
                        j["status"] in {"ready_for_review", "needs_review", "failed"} for j in jobs
                    ):
                        break
                    time.sleep(0.5)
                assert all(j["status"] != "failed" for j in jobs)
                assert all(j["status"] in {"ready_for_review", "needs_review"} for j in jobs)
                for job in jobs:
                    base = "/api/documents/" + job["document_id"]
                    text = owner.get(base + "/text").json()
                    prediction = owner.get(base + "/classification").json()
                    fields = owner.get(base + "/fields").json()
                    expected = next(
                        c for c in ("invoice", "certificate", "unknown") if c in job["filename"]
                    )
                    assert prediction["category"] == expected
                    assert text["method"] == "ocr" and text["ocr_page_count"] == 1
                    if expected == "invoice":
                        assert fields["data"]["total_amount"] == "2400.00"
                    if expected == "unknown":
                        assert job["status"] == "needs_review"
                    report["results"].append(
                        {
                            "category": prediction["category"],
                            "job_status": job["status"],
                            "ocr_method": text["method"],
                            "ocr_pages": text["ocr_page_count"],
                            "document_id": job["document_id"],
                            "field_count": len(fields.get("data") or {}),
                            "extraction_seconds": text["processing_time_seconds"],
                        }
                    )
                importer()  # Refresh persisted delivery metadata from terminal server states.
                with httpx.Client(base_url="http://127.0.0.1:8011", trust_env=False) as outsider:
                    signin(outsider, "folder-outsider")
                    assert outsider.get("/api/platform/documents").json()["total"] == 0
                    assert outsider.get("/api/platform/jobs").json()["total"] == 0
                with Session(engine) as db:
                    assert db.scalar(select(func.count()).select_from(Document)) == 3
                    assert db.scalar(select(func.count()).select_from(DocumentReview)) == 0
                    assert db.scalar(select(func.count()).select_from(ReviewEvent)) == 0
                report.update(
                    no_automatic_approval=True,
                    account_isolation_verified=True,
                    original_inbox_files_retained=len(list(inbox.glob("*.png"))) == 3,
                    existing_production_processes_untouched=True,
                    production_credentials_rotated=False,
                    n8n_executed=False,
                )
                report["success"] = True
        finally:
            for child in reversed(children):
                stop_owned(child)
            engine.dispose()
            report["owned_processes_stopped"] = True
            (directory / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    (PROJECT_ROOT / "docs/folder-automation-verification.json").write_text(
        json.dumps(report, indent=2) + "\n"
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    verify()
