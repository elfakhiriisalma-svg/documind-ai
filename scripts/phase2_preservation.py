"""Compare all Phase 2 originals, including secret values without printing them."""

import hashlib
import json
import zipfile
from io import StringIO

from dotenv import dotenv_values
from sqlalchemy import create_engine, text

from backend.app.core.config import PROJECT_ROOT, get_settings
from scripts.check_final_preservation import n8n_snapshot


def verify():
    baseline = json.loads((PROJECT_ROOT / "data/phase2/before.json").read_text())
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
                current = {
                    str(r["id"]): json.loads(json.dumps(dict(r), default=str))
                    for r in db.execute(text("SELECT * FROM " + table)).mappings()
                }
                assert all(current.get(k) == v for k, v in baseline[table].items()), (
                    table + " original rows changed"
                )
                report[table] = {
                    "before": len(baseline[table]),
                    "after": len(current),
                    "changed_original_rows": 0,
                }
            assert (
                db.scalar(text("SELECT version_num FROM alembic_version")) == baseline["migration"]
            )
        for name, digest in baseline["files"].items():
            assert hashlib.sha256((PROJECT_ROOT / name).read_bytes()).hexdigest() == digest, (
                "Original file changed"
            )
        with zipfile.ZipFile(PROJECT_ROOT / "data/phase2/checkpoint.zip") as archive:
            previous = dotenv_values(stream=StringIO(archive.read(".env").decode("utf-8-sig")))
        current_env = dotenv_values(PROJECT_ROOT / ".env")
        assert all(current_env.get(k) == v for k, v in previous.items()), (
            "Original .env value changed"
        )
        current_n8n = n8n_snapshot()
        # Baseline key name is discovered from the recorded checkpoint.
        previous_n8n = baseline["n8n"]
        assert previous_n8n == current_n8n, "Legacy workflow/credential changed"
        report.update(
            original_files_checked=len(baseline["files"]),
            original_env_values_preserved=True,
            added_nonsecret_env_keys=sorted(set(current_env) - set(previous)),
            legacy_workflow_and_encrypted_credentials_preserved=True,
        )
    finally:
        engine.dispose()
    return report


if __name__ == "__main__":
    result = verify()
    (PROJECT_ROOT / "docs/phase2-preservation.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
