"""Delivery safety and recovery; real HTTP/OCR verification is recorded separately."""

import hashlib
import json
import logging
from uuid import uuid4

import httpx
import pytest

from backend.app.services.file_validation import MAX_FILE_SIZE
from scripts import folder_automation as folder


@pytest.fixture
def importer(tmp_path):
    return folder.FolderImporter(
        tmp_path / "inbox",
        tmp_path / "state",
        {
            "user_id": str(uuid4()),
            "value": "test-private-key-" + "x" * 35,
            "base_url": "http://127.0.0.1:8000",
        },
    )


def client_for(handler):
    return httpx.Client(base_url="http://127.0.0.1:8000", transport=httpx.MockTransport(handler))


def accepted(request):
    return httpx.Response(200, json={"document_id": str(uuid4())})


def test_settles_input_and_deduplicates_content_even_after_restart(importer):
    original = importer.folder / "invoice.pdf"
    original.write_bytes(b"fictional document")
    requests = []
    with importer.open_ledger() as db, client_for(lambda r: requests.append(r) or accepted(r)) as c:
        assert importer.scan(c, db, timestamp=0)["accepted"] == 0
        assert importer.scan(c, db, timestamp=1)["accepted"] == 0
        assert importer.scan(c, db, timestamp=2)["accepted"] == 1
        assert original.read_bytes() == b"fictional document"
        (importer.folder / "renamed.pdf").write_bytes(original.read_bytes())
        restarted = folder.FolderImporter(
            importer.folder, importer.directory.parent, importer.credential
        )
        restarted.scan(c, db, timestamp=4)
        restarted.scan(c, db, timestamp=6)
        assert len(requests) == 1
        assert len(requests[0].headers["Idempotency-Key"]) <= 128
        assert folder.FolderImporter.summary(db)["deliveries"] == {"accepted": 1}


def test_changing_file_is_not_read_until_it_settles(importer):
    path = importer.folder / "partial.png"
    path.write_bytes(b"part")
    requests = []
    with importer.open_ledger() as db, client_for(lambda r: requests.append(r) or accepted(r)) as c:
        importer.scan(c, db, timestamp=0)
        path.write_bytes(b"completed bytes")
        importer.scan(c, db, timestamp=2)
        assert not requests
        importer.scan(c, db, timestamp=4)
        assert len(requests) == 1


def test_lost_response_retries_same_server_key_without_leaking_input(importer, caplog):
    (importer.folder / "sensitive-name.pdf").write_bytes(b"private source text")
    keys = []

    def handle(request):
        keys.append(request.headers["Idempotency-Key"])
        if len(keys) == 1:
            raise httpx.ReadTimeout("private source text private-token", request=request)
        return accepted(request)

    with caplog.at_level(logging.INFO), importer.open_ledger() as db, client_for(handle) as c:
        importer.scan(c, db, timestamp=0)
        assert importer.scan(c, db, timestamp=2)["retry"] == 1
        importer.scan(c, db, timestamp=3)
        assert len(keys) == 1
        assert importer.scan(c, db, timestamp=7)["accepted"] == 1
        assert keys[0] == keys[1]
    for sensitive in ("sensitive-name", "private source text", "private-token"):
        assert sensitive not in caplog.text


@pytest.mark.parametrize("status", [400, 409, 413, 415, 422])
def test_permanent_rejection_does_not_loop_or_delete_original(importer, status):
    path = importer.folder / "invalid.jpg"
    path.write_bytes(b"invalid input")
    requests = []
    with (
        importer.open_ledger() as db,
        client_for(lambda r: requests.append(r) or httpx.Response(status)) as c,
    ):
        importer.scan(c, db, timestamp=0)
        importer.scan(c, db, timestamp=2)
        importer.scan(c, db, timestamp=100)
        assert len(requests) == 1 and path.exists()
        assert folder.FolderImporter.summary(db)["deliveries"] == {"rejected": 1}


@pytest.mark.parametrize("status", [401, 403])
def test_access_failure_stops_without_spending_attempts(importer, status):
    (importer.folder / "invoice.pdf").write_bytes(b"fictional bytes")
    with importer.open_ledger() as db, client_for(lambda r: httpx.Response(status)) as c:
        importer.scan(c, db, timestamp=0)
        with pytest.raises(folder.ImporterError, match="paused, revoked or unauthorized"):
            importer.scan(c, db, timestamp=2)
        assert db.execute("SELECT attempts FROM receipts").fetchone()[0] == 0


def test_transient_delivery_retries_are_bounded(importer):
    importer.max_attempts = 2
    (importer.folder / "invoice.pdf").write_bytes(b"fictional bytes")
    requests = []
    with (
        importer.open_ledger() as db,
        client_for(lambda r: requests.append(r) or httpx.Response(503)) as c,
    ):
        for timestamp in (0, 2, 7, 100, 1000):
            importer.scan(c, db, timestamp=timestamp)
        assert len(requests) == 2
        assert folder.FolderImporter.summary(db)["deliveries"] == {"failed": 1}


def test_crash_after_recording_final_attempt_does_not_restart_attempt_budget(importer):
    path = importer.folder / "invoice.pdf"
    path.write_bytes(b"fictional bytes")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    event = "folder-" + hashlib.sha256((importer.identity + digest).encode()).hexdigest()
    requests = []
    with importer.open_ledger() as db, client_for(lambda r: requests.append(r) or accepted(r)) as c:
        db.execute(
            "INSERT INTO receipts(event_key,status,attempts,next_attempt) VALUES(?,?,?,?)",
            (event, "retry", importer.max_attempts, 0),
        )
        db.commit()
        importer.scan(c, db, timestamp=0)
        importer.scan(c, db, timestamp=2)
        assert not requests
        assert folder.FolderImporter.summary(db)["deliveries"] == {"failed": 1}


def test_ignores_unsupported_oversized_empty_nested_and_linked_inputs(importer, monkeypatch):
    (importer.folder / "notes.txt").write_text("not a document")
    (importer.folder / "empty.pdf").touch()
    large = importer.folder / "large.pdf"
    with large.open("wb") as stream:
        stream.truncate(MAX_FILE_SIZE + 1)
    nested = importer.folder / "nested"
    nested.mkdir()
    (nested / "nested.pdf").write_bytes(b"not in scope")
    linked = importer.folder / "link.pdf"
    linked.write_bytes(b"pretend reparse point")
    original_linked = folder.linked
    monkeypatch.setattr(folder, "linked", lambda p: p == linked or original_linked(p))
    requests = []
    with importer.open_ledger() as db, client_for(lambda r: requests.append(r) or accepted(r)) as c:
        importer.scan(c, db, timestamp=0)
        importer.scan(c, db, timestamp=2)
        assert not requests


def test_new_content_at_same_path_is_a_new_delivery(importer):
    path = importer.folder / "invoice.pdf"
    path.write_bytes(b"first")
    keys = []
    with (
        importer.open_ledger() as db,
        client_for(lambda r: keys.append(r.headers["Idempotency-Key"]) or accepted(r)) as c,
    ):
        importer.scan(c, db, timestamp=0)
        importer.scan(c, db, timestamp=2)
        path.write_bytes(b"second")
        importer.scan(c, db, timestamp=4)
        importer.scan(c, db, timestamp=6)
        assert len(set(keys)) == 2


def test_status_polling_keeps_only_metadata_and_stops_at_human_review(importer):
    (importer.folder / "invoice.pdf").write_bytes(b"fictional bytes")
    reads = []

    def handle(request):
        if request.method == "POST":
            return accepted(request)
        reads.append(request)
        return httpx.Response(
            200, json={"job_status": "ready_for_review", "fields": {"secret": "not stored locally"}}
        )

    with importer.open_ledger() as db, client_for(handle) as c:
        importer.scan(c, db, timestamp=0)
        importer.scan(c, db, timestamp=2)
        importer.refresh(c, db, timestamp=3)
        importer.refresh(c, db, timestamp=100)
        assert len(reads) == 1
        assert folder.FolderImporter.summary(db)["jobs"] == {"ready_for_review": 1}
        assert "not stored locally" not in str(db.execute("SELECT * FROM receipts").fetchall())


def test_duplicate_runner_lock_released_after_shutdown(importer):
    lock = importer.directory / "runner.lock"
    with folder.exclusive_runner(lock):
        with pytest.raises(folder.ImporterError, match="already watching"):
            with folder.exclusive_runner(lock):
                pytest.fail("Competing importer acquired lock")
    with folder.exclusive_runner(lock):
        pass


@pytest.mark.parametrize(
    "origin",
    ["https://example.org", "http://localhost:8000@evil.test", "http://127.0.0.1:8000/elsewhere"],
)
def test_credential_rejects_external_or_malformed_destination(tmp_path, origin):
    path = tmp_path / "private.json"
    path.write_text(
        json.dumps(
            {
                "user_id": str(uuid4()),
                "value": "x" * 48,
                "endpoint": origin + "/api/integrations/documents",
            }
        )
    )
    with pytest.raises(folder.ImporterError):
        folder.load_credential(path)


def test_private_credential_can_be_rotated_without_changing_receipt_identity(importer, tmp_path):
    payload = {
        "user_id": importer.credential["user_id"],
        "value": "new-key-" + "x" * 48,
        "endpoint": "http://127.0.0.1:8000/api/integrations/documents",
    }
    path = tmp_path / "key.json"
    path.write_text(json.dumps(payload))
    credential = folder.load_credential(path)
    rotated = folder.FolderImporter(importer.folder, importer.directory.parent, credential)
    assert rotated.identity == importer.identity


def test_state_cannot_be_placed_inside_the_watched_inbox(importer):
    with pytest.raises(folder.ImporterError, match="outside"):
        folder.FolderImporter(importer.folder, importer.folder, importer.credential)
