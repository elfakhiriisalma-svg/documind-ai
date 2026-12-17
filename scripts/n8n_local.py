"""Project-local n8n launcher and first-time credential/workflow setup.

No global installs or PATH changes. Keep the ignored data/n8n-home directory
and private .env encryption key together; never reset a pre-existing n8n store.
"""

import argparse
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import httpx
from dotenv import dotenv_values

from backend.app.core.config import PROJECT_ROOT
from scripts.build_automation_workflow import CREDENTIAL_ID, OUTPUT, WORKFLOW_ID


def environment():
    private = dotenv_values(PROJECT_ROOT / ".env")
    if any(
        len(private.get(key, "")) < 32
        for key in ("N8N_ENCRYPTION_KEY", "AUTOMATION_TOKEN", "N8N_RUNNERS_AUTH_TOKEN")
    ):
        raise RuntimeError("Run python -m scripts.configure_automation first.")
    env = os.environ.copy()
    env.update(
        {
            "N8N_USER_FOLDER": str(PROJECT_ROOT / "data/n8n-home"),
            "N8N_ENCRYPTION_KEY": private["N8N_ENCRYPTION_KEY"],
            "N8N_HOST": "127.0.0.1",
            "N8N_LISTEN_ADDRESS": "127.0.0.1",
            "N8N_PORT": "5678",
            "N8N_PROTOCOL": "http",
            "N8N_SECURE_COOKIE": "false",
            "N8N_DIAGNOSTICS_ENABLED": "false",
            "N8N_VERSION_NOTIFICATIONS_ENABLED": "false",
            "N8N_TEMPLATES_ENABLED": "false",
            "N8N_PERSONALIZATION_ENABLED": "false",
            "N8N_COMMUNITY_PACKAGES_ENABLED": "false",
            # A five-second queue poll need not be replayed after weeks offline.
            # The native durable timer was slowly materializing obsolete polls,
            # leaving real PostgreSQL jobs pending despite HTTP readiness.
            # Supported n8n switch: use its in-memory timer; jobs/checkpoints
            # remain durable in PostgreSQL. Never edit/delete scheduler rows.
            "N8N_SCHEDULER_ENABLED": "false",
            # Workflow uses only built-in HTTP/IF/Loop nodes, never Code nodes.
            "N8N_RUNNERS_MODE": "external",
            "N8N_RUNNERS_AUTH_TOKEN": private.get("N8N_RUNNERS_AUTH_TOKEN", ""),
            "GENERIC_TIMEZONE": "Africa/Casablanca",
            "EXECUTIONS_DATA_MAX_AGE": "168",
            "N8N_LOG_LEVEL": "warn",
        }
    )
    return env


def command(*args):
    configured = os.getenv("DOCUMIND_NODE_EXE") or dotenv_values(PROJECT_ROOT / ".env").get(
        "DOCUMIND_NODE_EXE"
    )
    node = str(configured) if configured else shutil.which("node")
    script = PROJECT_ROOT / "data/n8n-runtime/node_modules/n8n/bin/n8n"
    if not node or not Path(node).is_file() or not script.is_file():
        raise RuntimeError(
            "Compatible Node 24 and project-local n8n are required. "
            "Set DOCUMIND_NODE_EXE explicitly or put Node on this shell's PATH."
        )
    return [node, str(script), *args]


def start(log):
    return subprocess.Popen(
        command("start"),
        cwd=PROJECT_ROOT,
        env=environment(),
        stdout=log,
        stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def prepare():
    from scripts.verify_classification import stop, wait_ready

    output = PROJECT_ROOT / "data/n8n-tools"
    output.mkdir(parents=True, exist_ok=True)
    private = dotenv_values(PROJECT_ROOT / ".env")
    # Refuse to attach to or stop someone else's process on this port.
    import socket

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 5678))
    with (output / "setup.log").open("a", encoding="utf-8") as log:
        process = start(log)
        try:
            wait_ready("http://127.0.0.1:5678/healthz/readiness", process, timeout=420)
            with httpx.Client(base_url="http://127.0.0.1:5678", timeout=30) as client:
                settings = client.get("/rest/settings").json()["data"]
                if settings.get("userManagement", {}).get("showSetupOnFirstLoad"):
                    response = client.post(
                        "/rest/owner/setup",
                        json={
                            "email": "local-owner@documind.invalid",
                            "firstName": "Local",
                            "lastName": "Owner",
                            "password": private["N8N_OWNER_PASSWORD"],
                        },
                    )
                    response.raise_for_status()
                else:
                    response = client.post(
                        "/rest/login",
                        json={
                            "emailOrLdapLoginId": "local-owner@documind.invalid",
                            "password": private["N8N_OWNER_PASSWORD"],
                        },
                    )
                    if response.status_code != 200:
                        raise RuntimeError(
                            "Existing n8n owner differs; use its editor to set credentials."
                        )
                print("Local n8n owner available; no existing user or workflow store reset.")
        finally:
            stop(process)
    credential = output / "credential-import.private.json"
    credential.write_text(
        json.dumps(
            [
                {
                    "id": CREDENTIAL_ID,
                    "name": "DocuMind automation header",
                    "type": "httpHeaderAuth",
                    "data": {"name": "X-Automation-Token", "value": private["AUTOMATION_TOKEN"]},
                }
            ]
        ),
        encoding="utf-8",
    )
    try:
        subprocess.run(
            command("import:credentials", "--input=" + str(credential)),
            cwd=PROJECT_ROOT,
            env=environment(),
            check=True,
        )
    finally:
        credential.unlink(missing_ok=True)
    subprocess.run(
        command("import:workflow", "--input=" + str(PROJECT_ROOT / OUTPUT)),
        cwd=PROJECT_ROOT,
        env=environment(),
        check=True,
    )
    subprocess.run(
        command("publish:workflow", "--id=" + WORKFLOW_ID),
        cwd=PROJECT_ROOT,
        env=environment(),
        check=True,
    )
    print("Workflow imported and published. Start the API, then run n8n_local start.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["start", "prepare"])
    args = parser.parse_args()
    if args.action == "prepare":
        prepare()
    else:
        process = subprocess.Popen(command("start"), cwd=PROJECT_ROOT, env=environment())
        try:
            while process.poll() is None:
                time.sleep(0.5)
        except KeyboardInterrupt:
            from scripts.verify_classification import stop

            stop(process)
        raise SystemExit(process.wait())
