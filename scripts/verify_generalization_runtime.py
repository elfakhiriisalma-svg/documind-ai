"""Live unchanged production pipeline after research dependencies were added.

Adds two labelled fictional functional samples. Does not train, promote, save
human corrections or approve reviews. Requires running API/UI/Python worker.
"""

import json
import os
from datetime import datetime, timezone

import httpx
from streamlit.testing.v1 import AppTest

from backend.app.core.config import PROJECT_ROOT, get_settings
from scripts.check_generalization_preservation import verify
from scripts.evaluate_fields import load_examples
from scripts.verify_automation import wait_job
from scripts.verify_fields import sample_bytes


def main():
    os.environ["BACKEND_URL"] = "http://127.0.0.1:8000"
    report = {
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "method": (
            "Actual Streamlit AppTest upload/queue -> live worker/FastAPI -> "
            "real OCR/published ML/fields -> PostgreSQL; no mocks"
        ),
        "before": verify(),
        "samples": [],
    }
    examples = {
        r["id"]: r
        for r in load_examples(PROJECT_ROOT / "datasets/field_extraction/development.json")
    }
    token = get_settings().automation_token.get_secret_value()
    with httpx.Client(
        base_url=os.environ["BACKEND_URL"],
        headers={"X-Automation-Token": token},
        timeout=90,
        trust_env=False,
    ) as client:
        for label in ("invoice", "certificate"):
            app = AppTest.from_file(str(PROJECT_ROOT / "frontend/app.py")).run(timeout=120)
            assert not app.exception
            app.radio[0].set_value("Automatic Processing").run(timeout=120)
            app.file_uploader[0].set_value(
                (
                    f"phase3-runtime-{label}.png",
                    sample_bytes(examples[f"dev-{label}-en"]["text"]),
                    "image/png",
                )
            ).run(timeout=120)
            next(b for b in app.button if b.label == "Upload document").click().run(timeout=120)
            assert not app.exception
            identifier = app.session_state["selected_document_id"]
            job = app.session_state[f"automation_job_{identifier}"]
            finished = wait_job(client, job["id"], {"ready_for_review", "needs_review"})
            path = f"/api/documents/{identifier}"
            extraction = client.get(path + "/text").json()
            prediction = client.get(path + "/classification").json()
            fields = client.get(path + "/fields").json()
            review = client.get(path + "/review").json()
            assert extraction["method"] == "ocr" and extraction["ocr_page_count"] == 1
            assert prediction["category"] == label and fields["data"]
            assert review["revision"] == 0
            next(
                b for b in app.button if b.label == "Refresh automatic processing status"
            ).click().run(timeout=120)
            assert not app.exception
            assert any(finished["status"] in m.value for m in app.markdown)
            report["samples"].append(
                {
                    "document_id": identifier,
                    "job": finished,
                    "category": prediction["category"],
                    "model_version": prediction["model_version"],
                    "ocr_method": extraction["method"],
                    "review_revision": review["revision"],
                    "streamlit_display_confirmed": True,
                    "persisted_fields": fields["data"],
                }
            )
    report["after"] = verify()
    assert (
        report["before"]["document_reviews"]["after"]
        == report["after"]["document_reviews"]["after"]
    )
    assert report["before"]["review_events"]["after"] == report["after"]["review_events"]["after"]
    report["human_reviews_and_events_unchanged"] = True
    (PROJECT_ROOT / "docs/generalization/runtime-verification.json").write_text(
        json.dumps(report, indent=2) + "\n"
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
