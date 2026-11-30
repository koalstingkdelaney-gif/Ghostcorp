"""Build a redacted, read-only SQLite-to-Supabase migration manifest.

Consumes output from app.sqlite_inventory; never opens a database or connects
to Supabase. It reports table-level counts and mapping coverage only.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

# Only these source tables are in the documented core migration scope.
CORE_TABLES = {
    "divisions": "gc_divisions",
    "machine_agents": "gc_agents",
    "agent_lifecycle": "gc_agents (lifecycle extension required)",
    "agent_tasks": "gc_tasks",
    "audit_log": "gc_audit_events",
}


def build_manifest(inventory: dict[str, Any]) -> dict[str, Any]:
    if inventory.get("status") != "READ_ONLY_INVENTORY_COMPLETE":
        raise ValueError("input is not a completed read-only SQLite inventory")
    if inventory.get("read_only") is not True or inventory.get("writes_performed") is not False:
        raise ValueError("inventory safety markers are missing or unsafe")
    tables = inventory.get("tables")
    if not isinstance(tables, list):
        raise ValueError("inventory tables must be a list")

    observed: dict[str, int] = {}
    for table in tables:
        if not isinstance(table, dict) or not isinstance(table.get("name"), str):
            raise ValueError("invalid table entry")
        count = table.get("row_count")
        if not isinstance(count, int) or count < 0:
            raise ValueError("invalid table row count")
        name = table["name"]
        if name in observed:
            raise ValueError("duplicate table name in inventory")
        observed[name] = count

    mapped = []
    unmapped = []
    for name, count in sorted(observed.items()):
        entry = {"source_table": name, "source_rows": count}
        if name in CORE_TABLES:
            mapped.append({**entry, "target": CORE_TABLES[name], "status": "MAPPING_DEFINED_REQUIRES_VALIDATION"})
        else:
            unmapped.append({**entry, "status": "NO_CORE_MAPPING_QUARANTINE_FROM_IMPORT"})
    return {
        "status": "DRY_RUN_MANIFEST_ONLY",
        "read_only": True,
        "writes_performed": False,
        "source_fingerprint_sha256": inventory.get("database_fingerprint_sha256"),
        "source_table_count": len(observed),
        "source_row_total": sum(observed.values()),
        "mapped_core_tables": mapped,
        "unmapped_tables": unmapped,
        "import_performed": False,
        "supabase_contacted": False,
        "limitations": [
            "Counts and table names only; no source row contents are read.",
            "Mapping presence is not proof of field-level parity or import readiness.",
            "Unmapped tables must be classified before any importer is authorized.",
            "Live-host inventory is still required for actual GhostCorp counts.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory_json", type=Path, help="JSON output from app.sqlite_inventory")
    args = parser.parse_args()
    try:
        inventory = json.loads(args.inventory_json.read_text(encoding="utf-8"))
        result = build_manifest(inventory)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"status": "MANIFEST_BLOCKED", "reason": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
