"""Small local HTTP worker over the existing authenticated durable job protocol.

No business logic, OCR, model training or review writes live here. A stopped
worker leaves queued jobs in PostgreSQL; crashed leases are reclaimed by the
existing backend. Start with python -m scripts.automation_worker.
"""

import argparse
import json
import logging
import os
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from backend.app.core.config import get_settings

logger = logging.getLogger(__name__)
STEPS = {"extract", "classify", "fields", "complete"}


def local_url(value: str) -> str:
    parsed = urlsplit(value)
    if (
        parsed.scheme != "http"
        or parsed.hostname not in {"127.0.0.1", "localhost"}
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path not in {"", "/"}
    ):
        raise ValueError("The worker requires a loopback HTTP backend URL.")
    return value.rstrip("/")


def process_pending(client: httpx.Client, worker_id: str, limit: int = 5, on_ready=None) -> int:
    """Claim a bounded batch; execute only each saved next stage, once per poll."""
    jobs = client.get("/api/automation/jobs/pending", params={"limit": limit})
    jobs.raise_for_status()
    pending = jobs.json()["jobs"]
    if not isinstance(pending, list) or any(
        not isinstance(item, dict) or not item.get("id") for item in pending
    ):
        raise ValueError("Invalid queue response")
    if on_ready:
        on_ready()
    claimed = 0
    for queued in pending:
        path = f"/api/automation/jobs/{queued['id']}"
        lease = None
        try:
            response = client.post(path + "/claim", json={"worker_id": worker_id})
            response.raise_for_status()
            state = response.json()
            if not state["claimed"]:
                continue
            claimed += 1
            lease = state["lease_token"]
            # A resumed job may begin after OCR/classification. Follow the
            # server's checkpoint; never rerun completed processing ourselves.
            for _ in range(4):
                job = state["job"]
                if not state["ok"] or job["status"] != "processing":
                    break
                step = job["current_step"]
                if step not in STEPS:
                    raise ValueError("Unrecognized persisted job step.")
                response = client.post(path + "/steps/" + step, json={"lease_token": lease})
                response.raise_for_status()
                state = response.json()
            logger.info("Job %s: %s", queued["id"], state["job"]["status"])
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            # Neither exception text nor response bodies can leak source text,
            # credentials or lease capabilities into the console.
            logger.warning("Job %s: request was not confirmed; checkpoint retained", queued["id"])
            if lease:
                try:
                    client.post(
                        path + "/failure",
                        json={
                            "lease_token": lease,
                            "error_code": "worker_request_failed",
                        },
                    ).raise_for_status()
                except httpx.HTTPError:
                    # An expired lease / unavailable API is recovered by the
                    # backend lease policy after connectivity returns.
                    logger.warning("Failure notification unavailable; lease recovery will apply")
    return claimed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend-url", default="http://127.0.0.1:8000")
    parser.add_argument("--once", action="store_true", help="Process one available batch and exit")
    parser.add_argument("--ready-file", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    settings = get_settings()
    token = settings.automation_token.get_secret_value()
    if len(token) < 32:
        parser.error("Configure a strong private AUTOMATION_TOKEN first.")
    try:
        base = local_url(args.backend_url)
    except ValueError as exc:
        parser.error(str(exc))
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    worker_id = f"python-local-{os.getpid()}"

    def ready():
        if args.ready_file:
            args.ready_file.write_text(
                json.dumps({"worker": worker_id, "authenticated_queue": True})
            )

    with httpx.Client(
        base_url=base,
        headers={"X-Automation-Token": token},
        timeout=610,
        trust_env=False,  # A system HTTP proxy must never receive the loopback capability.
    ) as client:
        try:
            while True:
                try:
                    process_pending(client, worker_id, on_ready=ready)
                except (httpx.HTTPError, ValueError, KeyError, TypeError):
                    logger.warning("Queue unavailable; saved jobs retained, retrying next poll")
                    if args.once:
                        return 1
                if args.once:
                    return 0
                time.sleep(settings.automation_poll_seconds)
        except KeyboardInterrupt:
            logger.info("Worker stopped; queued jobs and checkpoints remain in PostgreSQL")
        finally:
            if args.ready_file:
                args.ready_file.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
