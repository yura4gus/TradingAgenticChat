from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "schemas" / "avro"


def fail(message: str) -> int:
    print(f"[avro-check] ERROR: {message}")
    return 1


def main() -> int:
    if not SCHEMA_DIR.exists():
        return fail(f"schema directory does not exist: {SCHEMA_DIR}")

    files = sorted(SCHEMA_DIR.glob("*.avsc"))
    if not files:
        return fail("no .avsc files found")

    has_error = False
    for file_path in files:
        try:
            data = json.loads(file_path.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"[avro-check] ERROR: invalid JSON in {file_path}: {exc}")
            has_error = True
            continue

        if data.get("type") != "record":
            print(f"[avro-check] ERROR: {file_path.name} must have type=record")
            has_error = True

        name = data.get("name")
        namespace = data.get("namespace")
        fields = data.get("fields")
        if not isinstance(name, str) or not name:
            print(f"[avro-check] ERROR: {file_path.name} missing record name")
            has_error = True
        if not isinstance(namespace, str) or not namespace:
            print(f"[avro-check] ERROR: {file_path.name} missing namespace")
            has_error = True
        if not isinstance(fields, list) or not fields:
            print(f"[avro-check] ERROR: {file_path.name} must define non-empty fields")
            has_error = True
            continue

        field_names = {f.get("name") for f in fields if isinstance(f, dict)}
        for required in ("event_id", "event_type", "occurred_at", "workspace_id"):
            if required not in field_names:
                print(f"[avro-check] ERROR: {file_path.name} missing required field: {required}")
                has_error = True

    if has_error:
        return 1

    print(f"[avro-check] OK: validated {len(files)} schema files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
