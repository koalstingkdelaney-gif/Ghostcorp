#!/usr/bin/env python3
"""Verify an encrypted backup by restoring it to a new, isolated SQLite path."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from backup_db import restore_backup, sha256


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path, help="Existing age-encrypted SQLite backup")
    parser.add_argument("destination", type=Path, help="New destination path; it must not exist")
    args = parser.parse_args()
    identity = os.environ.get("AGE_IDENTITY_FILE", "").strip()
    if not identity:
        print("RESTORE BLOCKED: set AGE_IDENTITY_FILE to an owner-controlled identity file.", file=sys.stderr)
        return 1
    try:
        restored = restore_backup(args.backup, args.destination, Path(identity))
    except Exception as exc:
        print(f"RESTORE FAILED: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({
        "status": "isolated_restore_verified",
        "sha256": sha256(restored),
        "active_source_overwritten": False,
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
