"""Supervise only this launch's children; preserve existing services and data."""

import argparse
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

import httpx
from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from backend.app.core.config import PROJECT_ROOT, get_settings
from scripts import n8n_local


def listening(port):
    with socket.socket() as probe:
        return probe.connect_ex(("127.0.0.1", port)) == 0


def wait_ready(url, process, timeout=180):
    deadline = time.monotonic() + timeout
    with httpx.Client(timeout=2) as client:
        while time.monotonic() < deadline:
            if process is not None and process.poll() is not None:
                raise RuntimeError("A service exited during startup; inspect data/startup.log.")
            try:
                if client.get(url).status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(0.3)
    raise RuntimeError(f"Service readiness timed out: {url}. Inspect data/startup.log.")


def stop_owned(process):
    if process.poll() is not None:
        return
    if os.name == "nt":
        # The live Popen handle identifies a child we created, never an arbitrary
        # port owner. Include its venv launcher/OCR descendants on Windows.
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, check=False
        )
        process.wait(timeout=15)
    else:
        process.terminate()
        process.wait(timeout=15)


def database_ready(settings):
    engine = create_engine(settings.database_url, connect_args={"connect_timeout": 3})
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        return False
    finally:
        engine.dispose()


def ensure_database(settings, control=None, *, check_only=False):
    if database_ready(settings):
        print(f"PostgreSQL reachable: {settings.postgres_host}:{settings.postgres_port}")
        return
    if check_only:
        raise RuntimeError("Configured PostgreSQL is unavailable; no service was changed.")
    if settings.postgres_host not in ("127.0.0.1", "localhost") or settings.postgres_port != 55432:
        raise RuntimeError(
            "Start the database matching .env manually; this helper starts only "
            "the preserved local 55432 cluster."
        )
    directory = PROJECT_ROOT / "data/postgres"
    if not (directory / "PG_VERSION").is_file():
        raise RuntimeError(
            "Existing PostgreSQL data directory missing. It will never be recreated."
        )
    if listening(55432):
        raise RuntimeError(
            "Database port is occupied but configured access failed. "
            "Check credentials/configuration; the listener was not altered."
        )
    control = (
        control
        or shutil.which("pg_ctl")
        or str(Path(os.getenv("ProgramFiles", "C:/Program Files")) / "PostgreSQL/17/bin/pg_ctl.exe")
    )
    if not Path(control).is_file():
        raise RuntimeError("Pass -PostgresCtl with the existing PostgreSQL 17 pg_ctl.exe path.")
    result = subprocess.run(
        [
            control,
            "-D",
            str(directory),
            "-l",
            str(PROJECT_ROOT / "data/postgres.log"),
            "-o",
            "-h 127.0.0.1 -p 55432",
            "-w",
            "start",
        ],
        # PostgreSQL can inherit a captured pipe on Windows after pg_ctl exits,
        # keeping communicate() blocked even when the database is already ready.
        # Server diagnostics already go to postgres.log; do not capture its pipes.
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=90,
    )
    if result.returncode or not database_ready(settings):
        raise RuntimeError("Existing PostgreSQL did not become ready; inspect data/postgres.log.")
    print("Started the preserved PostgreSQL cluster. It remains running after this helper exits.")


def check_node(configured=None):
    private = dotenv_values(PROJECT_ROOT / ".env")
    node = configured or os.getenv("DOCUMIND_NODE_EXE") or private.get("DOCUMIND_NODE_EXE")
    node = node or shutil.which("node")
    if not node or not Path(node).is_file():
        raise RuntimeError(
            "Node 24 not found. Pass -NodeExe, set DOCUMIND_NODE_EXE, "
            "or use -WithoutAutomation. Nothing will be installed automatically."
        )
    version = subprocess.check_output([node, "--version"], text=True).strip()
    if not version.startswith("v24."):
        raise RuntimeError(
            f"Pinned n8n requires this project's tested Node 24 setup; found {version}."
        )
    print(f"Using Node {version}: {node}")
    if any(marker in str(node).lower() for marker in ("codex-runtimes", "codexprimaryruntime")):
        print(
            "This explicitly selected Codex runtime is temporary. Configure a durable Node 24 "
            "installation for a portable setup; the helper has no hidden Codex fallback."
        )
    os.environ["DOCUMIND_NODE_EXE"] = str(node)
    n8n_local.environment()  # Fail early on missing private configuration, without printing it.
    n8n_local.command("start")
    database = PROJECT_ROOT / "data/n8n-home/.n8n/database.sqlite"
    if not database.is_file():
        raise RuntimeError("Prepare the existing local n8n store using docs/automation.md first.")
    with sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True) as db:
        row = db.execute(
            "SELECT active FROM workflow_entity WHERE id=?", ("DocuMindAutomaticM7",)
        ).fetchone()
    if not row or not row[0]:
        raise RuntimeError(
            "The DocuMind workflow is not published. Follow the documented import "
            "steps; this helper never imports, resets or replaces workflows."
        )


def run(args):
    if not (PROJECT_ROOT / ".env").is_file():
        raise RuntimeError(
            "Private .env missing. Configure it manually; it will not be overwritten."
        )
    values = dotenv_values(PROJECT_ROOT / ".env")
    if values.get("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/") != "http://127.0.0.1:8000":
        raise RuntimeError(
            "This helper uses the documented loopback ports. Use manual commands "
            "for custom BACKEND_URL; .env was not changed."
        )
    legacy = getattr(args, "legacy_n8n", False)
    if not args.without_automation and legacy:
        print(
            "WARNING: Legacy n8n retains known dependency advisories. "
            "Default Python worker is recommended."
        )
        check_node(args.node_exe)
    elif (
        not args.without_automation and len(get_settings().automation_token.get_secret_value()) < 32
    ):
        raise RuntimeError(
            "Configure a strong private AUTOMATION_TOKEN before starting the worker."
        )
    settings = get_settings()
    ensure_database(settings, args.postgres_ctl, check_only=args.check_only)
    owned = []
    report = {"mode": "manual" if args.without_automation else "automatic", "services": {}}
    output = PROJECT_ROOT / "data"
    output.mkdir(exist_ok=True)
    with (output / "startup.log").open("a", encoding="utf-8") as log:

        def launch(module_args):
            process = subprocess.Popen(
                [sys.executable, "-m", *module_args],
                cwd=PROJECT_ROOT,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            owned.append(process)
            return process

        try:
            if args.check_only:
                print("Read-only configuration checks passed. No migrations or services started.")
                return
            print("Applying pending migrations to the configured existing database...")
            migration = subprocess.run(
                [sys.executable, "-m", "alembic", "upgrade", "head"],
                cwd=PROJECT_ROOT,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            if migration.returncode:
                raise RuntimeError(
                    "Migration failed; services were not started. See data/startup.log."
                )
            if listening(8000):
                try:
                    health = httpx.get("http://127.0.0.1:8000/health", timeout=3)
                    identified = health.headers.get("X-DocuMind-Application") == "1"
                except (httpx.HTTPError, ValueError):
                    identified = False
                if not identified:
                    raise RuntimeError(
                        "Port 8000 belongs to an unidentified service; it was not altered."
                    )
                api = None
                report["services"]["api"] = "existing; not owned"
            else:
                api = launch(
                    ["uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", "8000"]
                )
                report["services"]["api"] = "started"
            wait_ready("http://127.0.0.1:8000/health", api)
            index = PROJECT_ROOT / settings.frontend_build_dir / "index.html"
            if not index.is_file():
                raise RuntimeError("Build the frontend first: cd web; npm ci; npm run build.")
            wait_ready("http://127.0.0.1:8000/", api)
            report["services"]["frontend"] = "React build served on API origin; no Node runtime"
            if not args.without_automation and not legacy:
                if listening(5678):
                    raise RuntimeError(
                        "Legacy n8n is still running on port 5678. Stop that instance before "
                        "starting the replacement worker, or select --legacy-n8n explicitly."
                    )
                ready_file = output / ("worker-ready-" + uuid4().hex + ".json")
                print("Starting the local Python queue worker (no Node/n8n required)...")
                worker = launch(["scripts.automation_worker", "--ready-file", str(ready_file)])
                deadline = time.monotonic() + 180
                while not ready_file.exists():
                    if worker.poll() is not None or time.monotonic() > deadline:
                        raise RuntimeError(
                            "Worker did not authenticate to the queue; see data/startup.log."
                        )
                    time.sleep(0.2)
                ready_file.unlink(missing_ok=True)
                report["services"]["worker"] = "started; authenticated queue poll verified"
            if not args.without_automation and legacy:
                if listening(5678):
                    try:
                        data = httpx.get("http://127.0.0.1:5678/rest/settings", timeout=3).json()[
                            "data"
                        ]
                        identified = bool(data.get("versionCli"))
                    except (httpx.HTTPError, ValueError, KeyError):
                        identified = False
                    if not identified:
                        raise RuntimeError(
                            "Port 5678 is occupied by an unidentified service; it was not altered."
                        )
                    worker = None
                    report["services"]["n8n"] = (
                        "existing; not owned; inspect its published workflow"
                    )
                else:
                    print(
                        "Starting local n8n; cold initialization may take several minutes "
                        "(up to seven minutes allowed)."
                    )
                    worker = n8n_local.start(log)
                    owned.append(worker)
                    report["services"]["n8n"] = "started"
                wait_ready("http://127.0.0.1:5678/healthz/readiness", worker, timeout=420)
            print("Ready: http://127.0.0.1:8000 | API/docs: /docs (sign in required)")
            print(
                "First administrator: python -m scripts.init_admin "
                "(interactive, no default password)"
            )
            if not args.without_automation and legacy:
                print(
                    "n8n: http://127.0.0.1:5678 (inspect execution records for processing evidence)"
                )
            print("Ctrl+C stops only this helper's application children. PostgreSQL is retained.")
            if args.smoke_test:
                (output / "startup-verification.json").write_text(json.dumps(report, indent=2))
                print("Startup smoke test passed; stopping owned application children.")
                return
            while True:
                if any(process.poll() is not None for process in owned):
                    raise RuntimeError("An owned service stopped. See data/startup.log.")
                time.sleep(0.5)
        except KeyboardInterrupt:
            print("Stopping owned application services.")
        finally:
            for process in reversed(owned):
                stop_owned(process)


def main():
    sys.stdout.reconfigure(line_buffering=True)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node-exe")
    parser.add_argument(
        "--legacy-n8n",
        action="store_true",
        help="Explicit opt-in to the archived n8n runtime; default uses Python worker",
    )
    parser.add_argument("--postgres-ctl")
    parser.add_argument("--without-automation", action="store_true")
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--smoke-test", action="store_true")
    args = parser.parse_args()
    try:
        run(args)
    except (RuntimeError, OSError, subprocess.SubprocessError, sqlite3.Error) as exc:
        print(f"Startup failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
