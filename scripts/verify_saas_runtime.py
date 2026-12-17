"""Real HTTP/worker/OCR/ML/review/export verification in a new test schema.

Retains verification data and private browser credentials under ignored data/.
No originals are uploaded, modified, approved, archived or removed.
"""

import json
import os
import secrets
import subprocess
import sys
import time
from uuid import uuid4

import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema

from backend.app.core.config import PROJECT_ROOT, get_settings
from backend.app.models.identity import User
from backend.app.services.identity import PASSWORDS
from tests.helpers import migrate

DEST = PROJECT_ROOT / "data/saas-redesign"


def prepare():
    schema = "saas_verify_" + uuid4().hex
    settings = get_settings()
    url = settings.database_url.set(database="documind_test")
    control = create_engine(url, connect_args={"connect_timeout": 5})
    with control.begin() as connection:
        connection.execute(CreateSchema(schema))
    engine = create_engine(url, connect_args={"options": "-csearch_path=" + schema})
    migrate(engine)
    password = secrets.token_urlsafe(22)
    with Session(engine) as db:
        for name, role in [("demoadmin", "admin"), ("demouser", "user")]:
            db.add(
                User(
                    email=name + "@example.test",
                    name="Demo " + ("Administrator" if role == "admin" else "Reviewer"),
                    password_hash=PASSWORDS.hash(password),
                    role=role,
                    active=True,
                )
            )
        db.commit()
    DEST.mkdir(exist_ok=True)
    (DEST / "runtime.json").write_text(json.dumps({"schema": schema}), encoding="utf-8")
    (DEST / "browser-access.json").write_text(
        json.dumps({"email": "demoadmin@example.test", "password": password}), encoding="utf-8"
    )
    engine.dispose()
    control.dispose()
    return password


def launch():
    password = prepare()
    log = (DEST / "runtime.log").open("a", encoding="utf-8")
    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "scripts.saas_verification_server:create_verification_app",
            "--factory",
            "--host",
            "127.0.0.1",
            "--port",
            "8010",
        ],
        cwd=PROJECT_ROOT,
        stdout=log,
        stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    with httpx.Client(base_url="http://127.0.0.1:8010", timeout=160) as client:
        for _ in range(100):
            if server.poll() is not None:
                raise RuntimeError("Verification API exited. See private runtime log.")
            try:
                if client.get("/health", timeout=2).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.3)
        csrf = client.get("/api/auth/csrf").json()["csrf_token"]
        login = client.post(
            "/api/auth/login",
            json={"email": "demoadmin@example.test", "password": password},
            headers={"X-CSRF-Token": csrf},
        )
        login.raise_for_status()
        client.headers["X-CSRF-Token"] = login.json()["csrf_token"]
        source = PROJECT_ROOT / "output/pdf/Facture_Test_DocuMind_AI.pdf"
        upload = client.post(
            "/api/documents",
            files={
                "file": ("saas-verification-invoice.pdf", source.read_bytes(), "application/pdf")
            },
        )
        upload.raise_for_status()
        identifier = upload.json()["id"]
        queued = client.post("/api/platform/documents/" + identifier + "/queue")
        queued.raise_for_status()
        env = dict(os.environ, BACKEND_URL="http://127.0.0.1:8010")
        worker = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "scripts.automation_worker",
                "--backend-url",
                "http://127.0.0.1:8010",
            ],
            cwd=PROJECT_ROOT,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        (DEST / "owned-processes.json").write_text(
            json.dumps({"server_pid": server.pid, "worker_pid": worker.pid, "port": 8010}),
            encoding="utf-8",
        )
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            jobs = client.get("/api/platform/jobs").json()["items"]
            job = jobs[0]
            if job["status"] in ("ready_for_review", "needs_review", "failed"):
                break
            time.sleep(1)
        assert job["status"] == "ready_for_review", job["status"]
        base = "/api/documents/" + identifier
        text = client.get(base + "/text").json()
        classification = client.get(base + "/classification").json()
        fields = client.get(base + "/fields").json()
        review = client.get(base + "/review").json()
        assert text["method"] == "ocr" and text["ocr_page_count"] == 1
        assert classification["category"] == "invoice"
        assert fields["data"]["total_amount"] == "2400.00"
        assert review["revision"] == 0
        changes = {name: {"action": "confirm"} for name in review["fields"]}
        changes["customer_name"] = {
            "action": "correct",
            "value": "Horizon Conseil - QA",
            "note": "Fictional verification correction.",
        }
        save = client.patch(
            base + "/review",
            json={
                "expected_revision": 0,
                "expected_source_fingerprint": review["source_fingerprint"],
                "changes": changes,
            },
        )
        save.raise_for_status()
        approve = client.post(
            base + "/review/approve", json={"expected_revision": save.json()["revision"]}
        )
        approve.raise_for_status()
        exported = client.get(base + "/export/json?approved=true")
        exported.raise_for_status()
        csv = client.get(base + "/export/csv?approved=true")
        csv.raise_for_status()
        assert client.get(base + "/fields").json()["data"]["customer_name"] == "Horizon Conseil"
        assert (
            client.get(base + "/review").json()["fields"]["customer_name"]["value"]
            == "Horizon Conseil - QA"
        )
        history = client.get(base + "/review/history").json()
        result = {
            "verification_schema": json.loads((DEST / "runtime.json").read_text())["schema"],
            "document_id": identifier,
            "job_id": job["id"],
            "real_http": True,
            "real_python_worker": True,
            "ocr_method": text["method"],
            "ocr_pages": text["ocr_page_count"],
            "category": classification["category"],
            "total_amount": fields["data"]["total_amount"],
            "review_status": approve.json()["status"],
            "machine_customer_preserved": True,
            "human_correction_saved": True,
            "json_export_status": exported.status_code,
            "csv_export_status": csv.status_code,
            "review_events": history["total"],
            "production_records_touched": False,
            "server_running_for_browser_verification": True,
        }
        # Restart only the verification API; the worker and DB remain unchanged.
        from scripts.local_stack import stop_owned

        stop_owned(server)
        restarted = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "scripts.saas_verification_server:create_verification_app",
                "--factory",
                "--host",
                "127.0.0.1",
                "--port",
                "8010",
            ],
            cwd=PROJECT_ROOT,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        for _ in range(100):
            try:
                response = client.get(base + "/review", timeout=3)
                if response.status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.3)
        assert response.json()["status"] == "approved"
        result["session_review_persisted_after_api_restart"] = True
        (DEST / "owned-processes.json").write_text(
            json.dumps({"server_pid": restarted.pid, "worker_pid": worker.pid, "port": 8010}),
            encoding="utf-8",
        )
        (DEST / "runtime-verification.json").write_text(
            json.dumps(result, indent=2), encoding="utf-8"
        )
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    launch()
