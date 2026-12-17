"""Compare original rows and upload bytes with the saved pre-M7 baseline."""

import hashlib
import json

from sqlalchemy import create_engine, text

from backend.app.core.config import PROJECT_ROOT, get_settings


def verify():
    settings = get_settings()
    baseline = json.loads((PROJECT_ROOT / "data/milestone7-before.json").read_text())
    report = {}
    engine = create_engine(settings.database_url, connect_args={"connect_timeout": 5})
    with engine.connect() as connection:
        for table in ("documents", "document_reviews", "review_events"):
            rows = {
                str(row["id"]): json.loads(json.dumps(dict(row), default=str))
                for row in connection.execute(text("SELECT * FROM " + table)).mappings()
            }
            original = baseline[table]
            changed = [key for key, row in original.items() if rows.get(key) != row]
            report[table] = {
                "baseline": len(original),
                "current": len(rows),
                "changed_original_rows": len(changed),
            }
            assert not changed, f"Original {table} changed; investigate before continuing."
    changed_files = []
    for identifier, expected in baseline["file_hashes"].items():
        path = settings.upload_directory / baseline["documents"][identifier]["stored_path"]
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            changed_files.append(identifier)
    assert not changed_files, "Original upload bytes changed."
    report["original_files_checked"] = len(baseline["file_hashes"])
    artifacts = json.loads((PROJECT_ROOT / "data/milestone6-source-hashes.json").read_text())
    checked = []
    for name, expected in artifacts.items():
        if name == ".env":  # Missing M7 private keys were deliberately appended.
            continue
        assert hashlib.sha256((PROJECT_ROOT / name).read_bytes()).hexdigest() == expected, (
            f"Published model, dataset or extraction engine changed: {name}"
        )
        checked.append(name)
    report["preserved_artifacts"] = checked
    engine.dispose()
    return report


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
