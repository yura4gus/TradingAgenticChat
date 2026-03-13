from __future__ import annotations

import os
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "schemas" / "avro"


def _load_subject_suffix() -> str:
    return os.environ.get("SCHEMA_REGISTRY_SUBJECT_SUFFIX", "").strip()


def _subject_name(schema_file: Path) -> str:
    base = schema_file.stem
    suffix = _load_subject_suffix()
    return f"{base}{suffix}" if suffix else base


def main() -> int:
    registry = os.environ.get("SCHEMA_REGISTRY_URL", "").strip()
    if not registry:
        print("[schema-compat] SCHEMA_REGISTRY_URL not set, skipping compatibility check")
        return 0

    files = sorted(SCHEMA_DIR.glob("*.avsc"))
    if not files:
        print("[schema-compat] no .avsc files found")
        return 1

    has_error = False
    with httpx.Client(timeout=10.0) as client:
        for schema_file in files:
            subject = _subject_name(schema_file)
            schema_text = schema_file.read_text(encoding="utf-8")
            url = registry.rstrip("/") + f"/compatibility/subjects/{subject}/versions/latest"
            response = client.post(
                url,
                headers={"Content-Type": "application/vnd.schemaregistry.v1+json"},
                json={"schema": schema_text},
            )

            if response.status_code == 404:
                print(f"[schema-compat] subject does not exist yet (acceptable): {subject}")
                continue

            if response.status_code >= 400:
                print(
                    f"[schema-compat] ERROR: registry request failed for {subject}: "
                    f"{response.status_code} {response.text}"
                )
                has_error = True
                continue

            body = response.json() if response.content else {}
            if not body.get("is_compatible", False):
                print(f"[schema-compat] ERROR: incompatible schema for subject {subject}")
                has_error = True
                continue

            print(f"[schema-compat] OK: compatible schema for {subject}")

    return 1 if has_error else 0


if __name__ == "__main__":
    sys.exit(main())
