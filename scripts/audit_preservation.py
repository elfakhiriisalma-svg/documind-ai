"""Verify every pre-audit row and original upload/model/dataset without mutations."""

import hashlib
import json
import zipfile

from sqlalchemy import create_engine, text

from backend.app.core.config import PROJECT_ROOT, get_settings
from scripts.check_final_preservation import n8n_snapshot


def verify():
    folder = PROJECT_ROOT / "data/audit-20261129"
    original = json.loads((folder / "database-before.json").read_text(encoding="utf-8"))
    report = {}
    engine = create_engine(get_settings().database_url)
    try:
        with engine.connect() as db:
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
                changed = [key for key, row in original[table].items() if rows.get(key) != row]
                assert not changed, (
                    f"Pre-audit {table} data changed. Investigate before continuing."
                )
                report[table] = {
                    "baseline": len(original[table]),
                    "current": len(rows),
                    "changed_original_rows": 0,
                }
            assert (
                db.scalar(text("SELECT version_num FROM alembic_version")) == original["migration"]
            )
        for name, digest in original["files"].items():
            assert hashlib.sha256((PROJECT_ROOT / name).read_bytes()).hexdigest() == digest, (
                "Original upload/model/dataset bytes changed."
            )
        with zipfile.ZipFile(folder / "source-before.zip") as archive:
            assert archive.read(".env") == (PROJECT_ROOT / ".env").read_bytes()
        previous = json.loads((PROJECT_ROOT / "data/milestone8-n8n-before.json").read_text())
        current = n8n_snapshot()
        for table, values in previous.items():
            assert all(current[table].get(key) == value for key, value in values.items())
        report.update(
            original_files_checked=len(original["files"]),
            private_env_unchanged=True,
            n8n_workflow_and_credentials_unchanged=True,
        )
    finally:
        engine.dispose()
    return report


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
