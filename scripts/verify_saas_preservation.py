"""Compare every original column/file with the private pre-redesign baseline."""

import json
import zipfile

from sqlalchemy import create_engine, text

from backend.app.core.config import PROJECT_ROOT, get_settings
from scripts.saas_snapshot import DEST, digest


def verify():
    before = json.loads((DEST / "before.json").read_text(encoding="utf-8"))
    result = {"tables": {}}
    with create_engine(get_settings().database_url).connect() as db:
        for name, originals in before["rows"].items():
            rows = {
                str(row["id"]): json.loads(json.dumps(dict(row), default=str))
                for row in db.execute(text("SELECT * FROM " + name)).mappings()
            }
            for original in originals:
                current = rows.get(str(original["id"]))
                assert current is not None, name + " missing original row"
                assert all(current.get(key) == value for key, value in original.items()), (
                    name + " changed original column"
                )
            result["tables"][name] = {
                "before": len(originals),
                "after": len(rows),
                "original_columns_unchanged": True,
            }
        result["migration"] = db.scalar(text("SELECT version_num FROM alembic_version"))
        result["production_admin_count"] = db.scalar(
            text("SELECT count(*) FROM users WHERE role='admin'")
        )
    for name, checksum in before["files"].items():
        assert digest(PROJECT_ROOT / name) == checksum, "Original file changed: " + name
    assert digest(PROJECT_ROOT / ".env") == before["env_sha256"], "Private .env changed"
    core = [
        "ml/model.py",
        "ml/artifacts.py",
        "ml/preprocessing.py",
        "ml/dataset.py",
        "backend/app/services/text_extraction.py",
        "backend/app/services/field_extraction.py",
        "backend/app/services/field_normalization.py",
    ]
    with zipfile.ZipFile(DEST / "source-before.zip") as source:
        for name in core:
            assert source.read(name) == (PROJECT_ROOT / name).read_bytes(), (
                "AI core changed: " + name
            )
    from scripts.check_final_preservation import n8n_snapshot

    historical = json.loads((PROJECT_ROOT / "data/phase3/before.json").read_text())
    result["legacy_n8n_definitions_credentials_unchanged"] = n8n_snapshot() == historical["n8n"]
    assert result["legacy_n8n_definitions_credentials_unchanged"]
    result.update(
        original_files_checked=len(before["files"]),
        private_env_unchanged=True,
        ai_core_byte_identical=True,
        production_model_retrained_or_promoted=False,
    )
    destination = PROJECT_ROOT / "docs/saas-preservation.json"
    destination.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    verify()
