"""Import stable local PDFs/images through the existing user-bound ingress API.

No OCR, model or approval logic lives here. Originals are never moved or deleted.
SQLite holds local delivery receipts; PostgreSQL remains the processing queue.
"""

import argparse
import hashlib
import json
import logging
import os
import sqlite3
import stat
import time
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import UUID

import httpx

from backend.app.core.config import PROJECT_ROOT
from backend.app.services.file_validation import MAX_FILE_SIZE
from scripts.automation_worker import local_url

logger = logging.getLogger(__name__)
EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}
TERMINAL_JOBS = {"ready_for_review", "needs_review", "failed", "unavailable"}


class ImporterError(Exception):
    """An actionable but sanitized local delivery error."""


def linked(path: Path) -> bool:
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    )


def load_credential(path: Path, backend_url: str | None = None) -> dict:
    """Read the existing private operator file; never accept a token on the CLI."""
    try:
        if linked(path) or path.stat().st_size > 4096:
            raise ValueError
        data = json.loads(path.read_text(encoding="utf-8"))
        UUID(data["user_id"])
        token = data["value"]
        if not isinstance(token, str) or not 32 <= len(token) <= 128:
            raise ValueError
        if not token.isascii() or not all(c.isalnum() or c in "_-" for c in token):
            raise ValueError
        endpoint = data["endpoint"]
        suffix = "/api/integrations/documents"
        if not isinstance(endpoint, str) or not endpoint.endswith(suffix):
            raise ValueError
        base = local_url(backend_url if backend_url else endpoint[: -len(suffix)])
        return {"user_id": data["user_id"], "value": token, "base_url": base}
    except (OSError, ValueError, KeyError, TypeError):
        raise ImporterError(
            "Invalid private integration file or non-loopback backend URL."
        ) from None


@contextmanager
def exclusive_runner(path: Path):
    """Prevent competing local readers without deleting another process's lock."""
    with path.open("a+b") as handle:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ImporterError(
                "Another importer is already watching this account/folder."
            ) from None
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == "nt":
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def signature(info):
    return info.st_size, info.st_mtime_ns, info.st_dev, info.st_ino


class FolderImporter:
    def __init__(
        self, folder: Path, state_dir: Path, credential: dict, *, settle_seconds=2, max_attempts=5
    ):
        if str(folder).startswith(("\\\\", "//")):
            raise ImporterError("Use a local folder; network shares are not supported.")
        folder.mkdir(parents=True, exist_ok=True)
        if linked(folder):
            raise ImporterError("The inbox must be a real folder, not a symlink or junction.")
        self.folder = folder.resolve()
        self.credential = credential
        self.settle_seconds = settle_seconds
        self.max_attempts = max_attempts
        identity = f"{credential['base_url']}|{credential['user_id']}|{self.folder}"
        self.identity = hashlib.sha256(identity.encode()).hexdigest()
        self.directory = state_dir.resolve() / self.identity
        if self.directory == self.folder or self.directory.is_relative_to(self.folder):
            raise ImporterError("Keep importer state outside the inbox.")
        self.directory.mkdir(parents=True, exist_ok=True)
        self.observed = {}
        self.invalid_sizes = {}

    def open_ledger(self):
        db = sqlite3.connect(self.directory / "receipts.sqlite3")
        db.row_factory = sqlite3.Row
        db.execute(
            "CREATE TABLE IF NOT EXISTS receipts ("
            "event_key TEXT PRIMARY KEY, status TEXT NOT NULL, attempts INTEGER NOT NULL, "
            "next_attempt REAL NOT NULL, document_id TEXT, job_status TEXT, "
            "last_code TEXT, next_check REAL NOT NULL DEFAULT 0)"
        )
        db.commit()
        return db

    def scan(self, client, db, *, timestamp=None):
        """Two observations and an unchanged bounded read precede each submission."""
        timestamp = time.time() if timestamp is None else timestamp
        counts = {"accepted": 0, "duplicate": 0, "retry": 0, "rejected": 0, "skipped": 0}
        present = set()
        for path in sorted(self.folder.iterdir()):
            if path.name.startswith(".") or path.suffix.lower() not in EXTENSIONS:
                continue
            present.add(path)
            try:
                info = path.lstat()
                if linked(path) or not stat.S_ISREG(info.st_mode):
                    continue
                fingerprint = signature(info)
                previous = self.observed.get(path)
                if previous is None or previous[0] != fingerprint:
                    self.observed[path] = fingerprint, timestamp
                    continue
                if timestamp - previous[1] < self.settle_seconds:
                    continue
                if not 0 < info.st_size <= MAX_FILE_SIZE:
                    counts["skipped"] += 1
                    if self.invalid_sizes.get(path) != fingerprint:
                        logger.warning("Inbox item skipped: empty or larger than 10 MB; retained")
                        self.invalid_sizes[path] = fingerprint
                    continue
                with path.open("rb") as stream:
                    if signature(os.fstat(stream.fileno())) != fingerprint:
                        continue
                    content = stream.read(MAX_FILE_SIZE + 1)
                if linked(path) or signature(path.stat()) != fingerprint:
                    continue
                if len(content) != info.st_size:
                    continue
            except OSError:
                continue  # Locked/incomplete input is reconsidered next scan, never removed.
            digest = hashlib.sha256(content).hexdigest()
            event = "folder-" + hashlib.sha256((self.identity + digest).encode()).hexdigest()
            receipt = db.execute("SELECT * FROM receipts WHERE event_key=?", (event,)).fetchone()
            if receipt and receipt["status"] in {"accepted", "rejected", "failed"}:
                if receipt["status"] == "accepted":
                    counts["duplicate"] += 1
                continue
            if receipt and receipt["next_attempt"] > timestamp:
                continue
            if receipt and receipt["attempts"] >= self.max_attempts:
                # A process may have died after recording its last HTTP attempt.
                db.execute("UPDATE receipts SET status='failed' WHERE event_key=?", (event,))
                db.commit()
                counts["rejected"] += 1
                continue
            self.deliver(client, db, event, path.name, content, timestamp, counts)
        self.observed = {p: value for p, value in self.observed.items() if p in present}
        self.invalid_sizes = {p: value for p, value in self.invalid_sizes.items() if p in present}
        return counts

    def deliver(self, client, db, event, filename, content, timestamp, counts):
        row = db.execute("SELECT attempts FROM receipts WHERE event_key=?", (event,)).fetchone()
        attempts = (row["attempts"] if row else 0) + 1
        # Commit before the HTTP request. If delivery succeeds but its reply is lost,
        # the same server idempotency key safely recovers the existing document/job.
        db.execute(
            "INSERT INTO receipts(event_key,status,attempts,next_attempt) VALUES(?,?,?,?) "
            "ON CONFLICT(event_key) DO UPDATE SET attempts=?,status='retry',next_attempt=?",
            (event, "retry", attempts, timestamp, attempts, timestamp),
        )
        db.commit()
        code, retryable = "network_unavailable", True
        try:
            response = client.post(
                "/api/integrations/documents",
                headers={"Idempotency-Key": event},
                files={"file": (filename, content)},
            )
            if response.status_code in {401, 403}:
                # Pausing or revoking access must not exhaust delivery attempts.
                db.execute("UPDATE receipts SET attempts=attempts-1 WHERE event_key=?", (event,))
                db.commit()
                raise ImporterError(
                    "Integration paused, revoked or unauthorized. No files changed."
                )
            if response.is_success:
                identifier = str(UUID(response.json()["document_id"]))
                db.execute(
                    "UPDATE receipts SET status='accepted',document_id=?,job_status='pending',"
                    "last_code=NULL WHERE event_key=?",
                    (identifier, event),
                )
                db.commit()
                counts["accepted"] += 1
                logger.info("Delivery %s accepted; human approval remains manual", event[-12:])
                return
            code = "http_" + str(response.status_code)
            retryable = response.status_code in {408, 429} or response.status_code >= 500
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            # Never log HTTP bodies, keys, filenames, OCR text or native exception text.
            pass
        status = (
            ("retry" if attempts < self.max_attempts else "failed") if retryable else "rejected"
        )
        db.execute(
            "UPDATE receipts SET status=?,last_code=?,next_attempt=? WHERE event_key=?",
            (status, code, timestamp + min(300, 5 * 2 ** (attempts - 1)), event),
        )
        db.commit()
        counts["retry" if status == "retry" else "rejected"] += 1
        logger.warning("Delivery %s: %s (%s)", event[-12:], status, code)

    def refresh(self, client, db, *, timestamp=None):
        timestamp = time.time() if timestamp is None else timestamp
        rows = db.execute(
            "SELECT event_key,document_id FROM receipts WHERE status='accepted' "
            "AND job_status NOT IN ('ready_for_review','needs_review','failed','unavailable') "
            "AND next_check<=? ORDER BY next_check LIMIT 10",
            (timestamp,),
        ).fetchall()
        for row in rows:
            db.execute(
                "UPDATE receipts SET next_check=? WHERE event_key=?",
                (timestamp + 10, row["event_key"]),
            )
            db.commit()
            try:
                response = client.get("/api/integrations/documents/" + row["document_id"])
                if response.status_code in {401, 403}:
                    raise ImporterError(
                        "Integration access unavailable; restore access and restart."
                    )
                if response.status_code == 404:
                    status = "unavailable"
                else:
                    response.raise_for_status()
                    status = response.json()["job_status"]
                    if status not in TERMINAL_JOBS | {
                        "pending",
                        "processing",
                        "retry_pending",
                        "not_queued",
                    }:
                        raise ValueError
                db.execute(
                    "UPDATE receipts SET job_status=? WHERE event_key=?", (status, row["event_key"])
                )
                db.commit()
            except (httpx.HTTPError, ValueError, KeyError, TypeError):
                continue

    @staticmethod
    def summary(db):
        return {
            "deliveries": dict(db.execute("SELECT status,count(*) FROM receipts GROUP BY status")),
            "jobs": dict(
                db.execute(
                    "SELECT job_status,count(*) FROM receipts "
                    "WHERE status='accepted' GROUP BY job_status"
                )
            ),
            "approval": "manual",
        }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=PROJECT_ROOT / "data/automation-inbox")
    parser.add_argument("--credential-file", type=Path, required=True)
    parser.add_argument("--state-dir", type=Path, default=PROJECT_ROOT / "data/folder-automation")
    parser.add_argument("--backend-url", help="Optional loopback origin override")
    parser.add_argument("--once", action="store_true", help="Settle, scan once and exit")
    parser.add_argument("--poll-seconds", type=float, default=3)
    parser.add_argument("--settle-seconds", type=float, default=2)
    parser.add_argument(
        "--retry-failed", action="store_true", help="Retry exhausted local deliveries"
    )
    args = parser.parse_args(argv)
    if not 1 <= args.poll_seconds <= 60 or not 1 <= args.settle_seconds <= 30:
        parser.error("Poll must be 1-60 seconds; settle must be 1-30 seconds.")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        credential = load_credential(args.credential_file, args.backend_url)
        importer = FolderImporter(
            args.folder, args.state_dir, credential, settle_seconds=args.settle_seconds
        )
        with exclusive_runner(importer.directory / "runner.lock"):
            with (
                closing(importer.open_ledger()) as db,
                httpx.Client(
                    base_url=credential["base_url"],
                    headers={"X-Integration-Key": credential["value"]},
                    timeout=60,
                    trust_env=False,
                    follow_redirects=False,
                ) as client,
            ):
                if args.retry_failed:
                    db.execute(
                        "UPDATE receipts SET status='retry',attempts=0,next_attempt=0 "
                        "WHERE status='failed'"
                    )
                    db.commit()
                logger.info("Folder importer started; originals retained; no automatic approval")
                if args.once:
                    importer.scan(client, db)
                    time.sleep(args.settle_seconds)
                while True:
                    scan = importer.scan(client, db)
                    importer.refresh(client, db)
                    if args.once:
                        result = importer.summary(db)
                        result["last_scan"] = scan
                        print(json.dumps(result))
                        return int(
                            any(s != "accepted" for s in result["deliveries"])
                            or scan["skipped"] > 0
                        )
                    time.sleep(args.poll_seconds)
    except KeyboardInterrupt:
        logger.info("Importer stopped; originals and delivery receipts retained")
        return 0
    except ImporterError as exc:
        logger.error("%s", exc)
        return 2
    except (OSError, sqlite3.Error):
        logger.error("Local inbox/state unavailable. Check permissions; no files were removed.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
