"""Read-only Phase 3 preservation checks; never change documents or credentials."""

import hashlib
import json

from sqlalchemy import create_engine, text

from backend.app.core.config import PROJECT_ROOT, get_settings
from scripts.check_final_preservation import n8n_snapshot


def verify():
    before = json.loads((PROJECT_ROOT / "data/phase3/before.json").read_text())
    report = {}
    with create_engine(get_settings().database_url).connect() as db:
        for table in (
            "documents",
            "document_reviews",
            "review_events",
            "automation_jobs",
            "automation_events",
        ):
            rows = {
                str(r["id"]): json.loads(json.dumps(dict(r), default=str))
                for r in db.execute(text("SELECT * FROM " + table)).mappings()
            }
            assert all(rows.get(k) == v for k, v in before[table].items()), (
                "Original " + table + " changed"
            )
            report[table] = {
                "before": len(before[table]),
                "after": len(rows),
                "changed_original_rows": 0,
            }
        assert db.scalar(text("SELECT version_num FROM alembic_version")) == before["migration"]
    for name, checksum in before["files"].items():
        assert hashlib.sha256((PROJECT_ROOT / name).read_bytes()).hexdigest() == checksum, (
            "Original upload/model/dataset changed"
        )
    assert (
        hashlib.sha256((PROJECT_ROOT / ".env").read_bytes()).hexdigest() == before["env_sha256"]
    ), "Private configuration changed"
    assert n8n_snapshot() == before["n8n"], "Archived n8n definitions/credentials changed"
    report.update(
        original_file_hashes_checked=len(before["files"]),
        private_env_identical=True,
        published_model_and_old_datasets_identical=True,
        n8n_credentials_and_workflow_identical=True,
    )
    return report


if __name__ == "__main__":
    result = verify()
    destination = PROJECT_ROOT / "docs/generalization/preservation.json"
    destination.parent.mkdir(exist_ok=True)
    destination.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
