"""Real Python worker, native OCR/ML/rules and PostgreSQL restart verification.

Adds four synthetic uploads; never modifies old records or human reviews.
Requires stopped application workers and free port 8010. Owns only its children.
"""

import json
import os
import socket
import subprocess
import sys
from datetime import datetime, timezone

import httpx
from streamlit.testing.v1 import AppTest

from backend.app.core.config import PROJECT_ROOT, get_settings
from scripts.evaluate_fields import load_examples
from scripts.phase2_preservation import verify as preserve
from scripts.verify_automation import wait_job
from scripts.verify_classification import stop, wait_ready
from scripts.verify_fields import sample_bytes


def main():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 8010))
    output = PROJECT_ROOT / "data/phase2/worker"
    output.mkdir(parents=True, exist_ok=True)
    environment = os.environ.copy()
    environment["BACKEND_URL"] = "http://127.0.0.1:8010"
    os.environ["BACKEND_URL"] = environment["BACKEND_URL"]
    settings = get_settings()
    report = {
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "method": (
            "Real Python child worker + live HTTP + real OCR/ML/rules + PostgreSQL "
            "+ Streamlit AppTest; no mocks"
        ),
        "before": preserve(),
        "results": [],
    }
    examples = {
        row["id"]: row
        for row in load_examples(PROJECT_ROOT / "datasets/field_extraction/development.json")
    }
    api = worker = None
    with (output / "application.log").open("a", encoding="utf-8") as log:

        def launch(args, broken=False):
            env = environment.copy()
            if broken:
                env["CLASSIFICATION_MODEL_DIR"] = str(output / "intentionally-missing-model")
            return subprocess.Popen(
                [sys.executable, "-m", *args],
                cwd=PROJECT_ROOT,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )

        def start_api(broken=False):
            child = launch(
                ["uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", "8010"], broken
            )
            wait_ready(environment["BACKEND_URL"] + "/health", child)
            return child

        def start_worker():
            return launch(
                ["scripts.automation_worker", "--backend-url", environment["BACKEND_URL"]]
            )

        try:
            api = start_api()
            with httpx.Client(
                base_url=environment["BACKEND_URL"],
                timeout=90,
                headers={"X-Automation-Token": settings.automation_token.get_secret_value()},
            ) as client:

                def upload(label, text):
                    # Exercise actual UI upload/queue; no mocked endpoints.
                    app = AppTest.from_file(str(PROJECT_ROOT / "frontend/app.py")).run(timeout=90)
                    assert not app.exception
                    app.radio[0].set_value("Automatic Processing").run(timeout=90)
                    app.file_uploader[0].set_value(
                        (f"p2-worker-{label}.png", sample_bytes(text), "image/png")
                    ).run(timeout=90)
                    next(b for b in app.button if b.label == "Upload document").click().run(
                        timeout=90
                    )
                    assert not app.exception
                    identifier = app.session_state["selected_document_id"]
                    job = app.session_state[f"automation_job_{identifier}"]
                    assert job["status"] == "pending"
                    return app, identifier, job["id"]

                queued = [
                    (*upload(label, text), label)
                    for label, text in [
                        ("invoice", examples["dev-invoice-en"]["text"]),
                        ("certificate", examples["dev-certificate-en"]["text"]),
                        ("unknown", "ZXQ 123 ABC"),
                    ]
                ]
                stop(api)
                api = start_api()
                assert all(
                    client.get(f"/api/automation/jobs/{job}").json()["status"] == "pending"
                    for _, _, job, _ in queued
                )
                report["queued_jobs_survived_api_restart"] = True
                worker = start_worker()
                for app, identifier, job_id, label in queued:
                    job = wait_job(client, job_id, {"ready_for_review", "needs_review"})
                    prediction = client.get(f"/api/documents/{identifier}/classification").json()
                    assert prediction["category"] == label
                    text = client.get(f"/api/documents/{identifier}/text").json()
                    assert text["method"] == "ocr" and text["ocr_page_count"] == 1
                    next(
                        b for b in app.button if b.label == "Refresh automatic processing status"
                    ).click().run(timeout=90)
                    assert not app.exception
                    assert any(job["status"] in m.value for m in app.markdown)
                    report["results"].append(
                        {
                            "document_id": identifier,
                            "job": job,
                            "prediction": prediction,
                            "ocr_method": text["method"],
                            "streamlit_display_verified": True,
                        }
                    )
                stop(worker)
                worker = None
                stop(api)
                api = start_api(broken=True)
                _, identifier, job_id = upload("recovery", examples["dev-invoice-en"]["text"])
                worker = start_worker()
                retry = wait_job(client, job_id, {"retry_pending"})
                assert retry["current_step"] == "classify"
                timestamp = client.get(f"/api/documents/{identifier}/text").json()["extracted_at"]
                stop(worker)
                worker = None
                stop(api)
                api = start_api()
                worker = start_worker()
                recovered = wait_job(client, job_id, {"ready_for_review", "needs_review"})
                assert recovered["attempts"] == 2
                assert (
                    client.get(f"/api/documents/{identifier}/text").json()["extracted_at"]
                    == timestamp
                )
                report["recovery"] = {
                    "job": recovered,
                    "failure_code": retry["error_code"],
                    "ocr_timestamp_preserved": True,
                }
                report["after"] = preserve()
                assert (
                    report["after"]["document_reviews"]["after"]
                    == report["before"]["document_reviews"]["after"]
                )
                assert (
                    report["after"]["review_events"]["after"]
                    == report["before"]["review_events"]["after"]
                )
                report["no_human_review_writes"] = True
                (PROJECT_ROOT / "docs/phase2-worker-verification.json").write_text(
                    json.dumps(report, indent=2) + "\n"
                )
                print(json.dumps(report, indent=2))
        finally:
            stop(worker)
            stop(api)


if __name__ == "__main__":
    main()
