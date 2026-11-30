"""Build a redacted, read-only SQLite-to-Supabase migration manifest.

Consumes aggregate output from app.sqlite_inventory and validates a fixed set
of synthetic fixtures through the pure row planners. It never opens SQLite,
reads live row values, contacts Supabase, or imports records.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from app.supabase_migration import (  # noqa: E402
    MigrationMappingError,
    LIFECYCLE_STATES,
    plan_agent,
    plan_audit_event,
    plan_division,
    plan_task,
)

CORE_TABLES = {
    "divisions": "gc_divisions",
    "machine_agents": "gc_agents",
    "agent_lifecycle": "gc_agents (lifecycle extension required)",
    "agent_tasks": "gc_tasks",
    "audit_log": "gc_audit_events",
}

SOURCE_COLUMN_POLICY = {
    "divisions": {
        "mapped": {"id", "slug", "display_name", "purpose", "status", "created_at"},
        "excluded": {},
    },
    "machine_agents": {
        "mapped": {"id", "machine_id", "division_slug", "role", "status", "created_at"},
        "excluded": {"token_hash": "credential hashes are never migrated"},
    },
    "agent_lifecycle": {
        "mapped": {
            "machine_id", "mode", "cycle", "last_transition", "current_goal",
            "sleep_reason", "updated_at",
        },
        "excluded": {},
    },
    "agent_tasks": {
        "mapped": {
            "id", "task_key", "division_slug", "required_role", "task_type",
            "payload", "status", "result", "created_at", "updated_at",
            "attempt_count", "max_attempts", "last_error",
        },
        "excluded": {
            "claimed_by": "old worker assignments are cleared",
            "lease_token_hash": "lease credentials are never migrated",
            "lease_until": "old lease expirations are cleared",
        },
    },
    "audit_log": {
        "mapped": {"id", "at", "actor", "action", "detail"},
        "excluded": {},
    },
}

STATUS_ENUMS = {
    "divisions.status": {"ACTIVE", "PAUSED", "ARCHIVED", "PROVISIONED"},
    "machine_agents.status": {"PROVISIONED", "ACTIVE", "PAUSED", "REVOKED"},
    "agent_lifecycle.mode": set(LIFECYCLE_STATES),
    "agent_tasks.status": {
        "queued", "claimed", "completed", "dead_letter", "failed", "cancelled"
    },
}

EXPECTED_SOURCE_FOREIGN_KEYS = (
    ("machine_agents", "division_slug", "divisions", "slug"),
    ("agent_lifecycle", "machine_id", "machine_agents", "machine_id"),
    ("agent_tasks", "division_slug", "divisions", "slug"),
)


def _safe_identifier(value: str) -> str:
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", value):
        return value
    return "[REDACTED_IDENTIFIER]"


def _synthetic_fixtures() -> dict[str, list[dict[str, Any]]]:
    """Fixed, obviously synthetic fixtures; never populated from a database."""
    return {
        "divisions": [
            {
                "id": 1, "slug": "research-lab", "display_name": "Synthetic Research",
                "purpose": "Fixture only", "status": "PROVISIONED",
                "created_at": "2026-01-01T00:00:00Z",
            },
            {
                "id": 2, "slug": "unknown-lab", "display_name": "Synthetic Unknown",
                "purpose": "Fixture only", "status": "UNRECOGNIZED",
            },
        ],
        "machine_agents": [
            {
                "id": 1, "machine_id": "gca_synthetic_agent_001",
                "division_slug": "research-lab", "role": "researcher",
                "token_hash": "synthetic-only-never-export", "status": "PROVISIONED",
            },
            {
                "id": 2, "machine_id": "gca_synthetic_agent_002",
                "division_slug": "research-lab", "role": "tester",
                "token_hash": "synthetic-only-never-export", "status": "PROVISIONED",
            },
            {
                "id": 3, "machine_id": "gca_synthetic_bad_status",
                "division_slug": "research-lab", "role": "analyst", "status": "MYSTERY",
            },
            {
                "id": 4, "machine_id": "gca_synthetic_orphan",
                "division_slug": "missing-lab", "role": "builder", "status": "PROVISIONED",
            },
        ],
        "agent_lifecycle": [
            {
                "machine_id": "gca_synthetic_agent_001", "mode": "DREAMING",
                "cycle": 2, "current_goal": "Synthetic fixture",
            },
            {
                "machine_id": "gca_synthetic_agent_002", "mode": "UNKNOWN_MODE",
                "cycle": 3,
            },
            {"machine_id": "gca_missing_agent", "mode": "WORKING", "cycle": 1},
        ],
        "agent_tasks": [
            {
                "id": 1, "task_key": "synthetic-task-001", "division_slug": "research-lab",
                "task_type": "research", "payload": {"query": "synthetic"},
                "status": "queued", "attempt_count": 0, "max_attempts": 3,
            },
            {
                "id": 2, "task_key": "synthetic-task-claimed", "division_slug": "research-lab",
                "task_type": "research", "payload": {}, "status": "claimed",
            },
            {
                "id": 3, "task_key": "synthetic-task-bad-status", "division_slug": "research-lab",
                "task_type": "research", "payload": {}, "status": "mystery",
            },
            {
                "id": 4, "task_key": "synthetic-task-bad-json", "division_slug": "research-lab",
                "task_type": "research", "payload": "{invalid", "status": "queued",
            },
            {
                "id": 5, "task_key": "synthetic-task-too-large", "division_slug": "research-lab",
                "task_type": "research", "payload": {"blob": "x" * 70000}, "status": "queued",
            },
            {
                "id": 6, "task_key": "synthetic-task-orphan", "division_slug": "missing-lab",
                "task_type": "research", "payload": {}, "status": "queued",
            },
        ],
        "audit_log": [
            {
                "id": 1, "at": "2026-01-01T00:00:00Z", "actor": "synthetic-system",
                "action": "fixture-check", "detail": "Synthetic audit detail",
            }
        ],
    }


def _canonical_checksum(records: list[dict[str, Any]]) -> str:
    canonical_records = sorted(
        records,
        key=lambda row: json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=False),
    )
    canonical = json.dumps(
        canonical_records, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def idempotency_report(fixtures: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Report duplicate/missing source keys without returning key values."""
    fields = {
        "divisions": {"slug": lambda value: isinstance(value, str) and bool(value.strip())},
        "machine_agents": {"machine_id": lambda value: isinstance(value, str) and bool(value.strip())},
        "agent_lifecycle": {"machine_id": lambda value: isinstance(value, str) and bool(value.strip())},
        "agent_tasks": {
            "id": lambda value: type(value) is int and value > 0,
            "task_key": lambda value: isinstance(value, str) and bool(value.strip()),
        },
        "audit_log": {"id": lambda value: type(value) is int and value > 0},
    }
    report = {}
    for table_name, key_fields in fields.items():
        rows = fixtures.get(table_name, [])
        field_report = {}
        blocked = False
        for field, valid in key_fields.items():
            values = []
            missing = 0
            for row in rows:
                value = row.get(field)
                if not valid(value):
                    missing += 1
                else:
                    values.append(value)
            counts: dict[Any, int] = {}
            for value in values:
                counts[value] = counts.get(value, 0) + 1
            duplicates = sum(count - 1 for count in counts.values() if count > 1)
            field_report[field] = {
                "missing_key_rows": missing,
                "duplicate_key_rows": duplicates,
                "unique_key_count": len(counts),
            }
            blocked = blocked or missing > 0 or duplicates > 0
        report[table_name] = {
            "source_fixture_rows": len(rows),
            "key_fields": field_report,
            "status": "BLOCKED" if blocked else "READY",
        }
    return {
        "status": "BLOCKED" if any(item["status"] == "BLOCKED" for item in report.values()) else "READY",
        "entities": report,
    }


def validate_synthetic_fixtures(
    fixtures: dict[str, list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Validate synthetic rows and return aggregate counts/checksums only."""
    fixtures = _synthetic_fixtures() if fixtures is None else fixtures
    if not isinstance(fixtures, dict):
        raise ValueError("synthetic fixtures must be an object")
    for table_name, rows in fixtures.items():
        if table_name not in CORE_TABLES or not isinstance(rows, list):
            raise ValueError("synthetic fixture table is unknown or not a list")
        if any(not isinstance(row, dict) for row in rows):
            raise ValueError("synthetic fixture rows must be objects")

    divisions = fixtures.get("divisions", [])
    agents = fixtures.get("machine_agents", [])
    lifecycles = fixtures.get("agent_lifecycle", [])
    tasks = fixtures.get("agent_tasks", [])
    audit_rows = fixtures.get("audit_log", [])

    division_slugs = {
        row.get("slug") for row in divisions
        if isinstance(row.get("slug"), str) and row.get("slug")
    }
    machine_ids = {
        row.get("machine_id") for row in agents
        if isinstance(row.get("machine_id"), str) and row.get("machine_id")
    }
    lifecycle_by_agent = {
        row.get("machine_id"): row for row in lifecycles
        if isinstance(row.get("machine_id"), str)
    }

    mapped: dict[str, list[dict[str, Any]]] = {
        "divisions": [], "machine_agents": [], "agent_tasks": [], "audit_log": []
    }
    quarantined = {"agent_tasks": 0}
    missing_fk = {"machine_agents": 0, "agent_lifecycle": 0, "agent_tasks": 0}
    invalid_status = 0
    invalid_json = 0
    payload_size = 0
    other_invalid = 0

    for row in divisions:
        try:
            mapped["divisions"].append(plan_division(row))
        except MigrationMappingError as exc:
            if "status" in str(exc):
                invalid_status += 1
            else:
                other_invalid += 1

    for row in agents:
        if row.get("division_slug") not in division_slugs:
            missing_fk["machine_agents"] += 1
            continue
        lifecycle = lifecycle_by_agent.get(row.get("machine_id"))
        try:
            mapped["machine_agents"].append(plan_agent(row, lifecycle))
        except MigrationMappingError as exc:
            if "status" in str(exc) or "lifecycle" in str(exc):
                invalid_status += 1
            else:
                other_invalid += 1

    for row in lifecycles:
        if row.get("machine_id") not in machine_ids:
            missing_fk["agent_lifecycle"] += 1

    for row in tasks:
        if row.get("division_slug") not in division_slugs:
            missing_fk["agent_tasks"] += 1
            continue
        try:
            planned = plan_task(row, claimed_policy="quarantine")
            if planned.get("action") == "quarantine":
                quarantined["agent_tasks"] += 1
            else:
                mapped["agent_tasks"].append(planned)
        except MigrationMappingError as exc:
            message = str(exc)
            if "status" in message:
                invalid_status += 1
            elif "valid JSON" in message or "JSON serializable" in message:
                invalid_json += 1
            elif "64 KiB" in message:
                payload_size += 1
            else:
                other_invalid += 1

    for row in audit_rows:
        try:
            mapped["audit_log"].append(plan_audit_event(row))
        except MigrationMappingError:
            other_invalid += 1

    source_idempotency = idempotency_report(fixtures)
    return {
        "mode": "SYNTHETIC_FIXTURES_ONLY",
        "source_idempotency": source_idempotency,
        "idempotency_ready": source_idempotency["status"] == "READY",
        "live_source_rows_read": 0,
        "row_payloads_emitted": False,
        "fixture_rows": {
            "divisions": len(divisions),
            "machine_agents": len(agents),
            "agent_lifecycle": len(lifecycles),
            "agent_tasks": len(tasks),
            "audit_log": len(audit_rows),
        },
        "mapped_rows": {name: len(rows) for name, rows in mapped.items()},
        "quarantined_rows": quarantined,
        "missing_foreign_key_rows": missing_fk,
        "invalid_status_rows": invalid_status,
        "invalid_json_rows": invalid_json,
        "payload_size_violations": payload_size,
        "other_invalid_rows": other_invalid,
        "canonical_checksums_sha256": {
            name: _canonical_checksum(rows) for name, rows in mapped.items()
        },
    }


def _column_findings(tables: list[dict[str, Any]]) -> list[dict[str, Any]]:
    findings = []
    for table in tables:
        name = table["name"]
        columns = table.get("columns")
        if not isinstance(columns, list):
            findings.append({
                "source_table": _safe_identifier(name),
                "status": "COLUMN_METADATA_UNAVAILABLE",
            })
            continue
        names = {
            column.get("name") for column in columns
            if isinstance(column, dict) and isinstance(column.get("name"), str)
        }
        policy = SOURCE_COLUMN_POLICY.get(name)
        if policy is None:
            unknown = names
            excluded = {}
            missing = set()
            status = "NO_TABLE_MAPPING"
        else:
            known = policy["mapped"] | set(policy["excluded"])
            unknown = names - known
            excluded = {column: policy["excluded"][column] for column in names & set(policy["excluded"])}
            missing = policy["mapped"] - names
            status = "FIELD_MAPPING_REQUIRES_REVIEW"
        if unknown or excluded or missing or policy is None:
            findings.append({
                "source_table": _safe_identifier(name),
                "status": status,
                "unmapped_columns": sorted(_safe_identifier(value) for value in unknown),
                "intentionally_excluded_columns": sorted(
                    _safe_identifier(value) for value in excluded
                ),
                "missing_expected_columns": sorted(
                    _safe_identifier(value) for value in missing
                ),
            })
    return findings


def _status_findings(tables: list[dict[str, Any]]) -> list[dict[str, Any]]:
    findings = []
    for table in tables:
        table_name = table["name"]
        for summary in table.get("status_values", []):
            if not isinstance(summary, dict):
                continue
            column = summary.get("column")
            allowed = STATUS_ENUMS.get(f"{table_name}.{column}")
            observed = []
            for item in summary.get("values", []):
                if not isinstance(item, dict):
                    continue
                raw_value = item.get("value")
                safe_value = (
                    isinstance(raw_value, str)
                    and re.fullmatch(r"[A-Za-z0-9_.:-]{1,64}", raw_value)
                    and item.get("redacted") is not True
                )
                if safe_value:
                    value = raw_value
                    value_hash = None
                elif raw_value is None:
                    value = None
                    value_hash = None
                else:
                    value = "[REDACTED_NON_ENUM]"
                    supplied_hash = item.get("value_sha256")
                    value_hash = (
                        supplied_hash
                        if isinstance(supplied_hash, str) and re.fullmatch(r"[0-9a-f]{64}", supplied_hash)
                        else hashlib.sha256(str(raw_value).encode("utf-8", errors="replace")).hexdigest()
                    )
                count = item.get("row_count", 0)
                if allowed is None:
                    state = "NO_ENUM_POLICY_REQUIRES_REVIEW"
                elif not safe_value or value not in allowed:
                    state = "UNMAPPED_STATUS_REQUIRES_REVIEW"
                else:
                    state = "MAPPED_STATUS"
                observed.append({
                    "value": value,
                    "value_sha256": value_hash,
                    "row_count": count if type(count) is int and count >= 0 else None,
                    "state": state,
                })
            if observed:
                findings.append({
                    "source_table": _safe_identifier(table_name),
                    "source_column": _safe_identifier(str(column)),
                    "distinct_value_count": summary.get("distinct_value_count"),
                    "truncated": summary.get("truncated") is True,
                    "values": observed,
                })
    return findings


def _foreign_key_gaps(tables: list[dict[str, Any]]) -> list[dict[str, str]]:
    by_name = {table["name"]: table for table in tables}
    gaps = []
    for source_table, source_column, parent_table, parent_column in EXPECTED_SOURCE_FOREIGN_KEYS:
        table = by_name.get(source_table)
        if table is None:
            continue
        declared = table.get("foreign_keys")
        if not isinstance(declared, list):
            gaps.append({
                "source_table": source_table,
                "source_column": source_column,
                "parent_table": parent_table,
                "parent_column": parent_column,
                "status": "FOREIGN_KEY_METADATA_UNAVAILABLE",
            })
            continue
        present = any(
            isinstance(fk, dict)
            and fk.get("table") == parent_table
            and fk.get("from") == source_column
            and fk.get("to") == parent_column
            for fk in declared
        )
        if not present:
            gaps.append({
                "source_table": source_table,
                "source_column": source_column,
                "parent_table": parent_table,
                "parent_column": parent_column,
                "status": "MISSING_SOURCE_FOREIGN_KEY_DECLARATION",
            })
    return gaps


def build_manifest(inventory: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(inventory, dict):
        raise ValueError("inventory must be an object")
    if inventory.get("status") != "READ_ONLY_INVENTORY_COMPLETE":
        raise ValueError("input is not a completed read-only SQLite inventory")
    if inventory.get("read_only") is not True or inventory.get("writes_performed") is not False:
        raise ValueError("inventory safety markers are missing or unsafe")
    source_fingerprint = inventory.get("database_fingerprint_sha256")
    if not isinstance(source_fingerprint, str) or not re.fullmatch(r"[0-9a-f]{64}", source_fingerprint):
        raise ValueError("inventory source fingerprint must be a lowercase SHA-256 hex digest")
    tables = inventory.get("tables")
    if not isinstance(tables, list):
        raise ValueError("inventory tables must be a list")

    observed: dict[str, int] = {}
    for table in tables:
        if not isinstance(table, dict) or not isinstance(table.get("name"), str):
            raise ValueError("invalid table entry")
        name = table["name"]
        if not name or len(name) > 128 or any(ord(ch) < 32 or ord(ch) == 127 for ch in name):
            raise ValueError("table name is empty, oversized, or contains control characters")
        count = table.get("row_count")
        if type(count) is not int or count < 0:
            raise ValueError("invalid table row count")
        if name in observed:
            raise ValueError("duplicate table name in inventory")
        observed[name] = count

    mapped = []
    unmapped = []
    for name, count in sorted(observed.items()):
        entry = {"source_table": _safe_identifier(name), "source_rows": count}
        if name in CORE_TABLES:
            mapped.append({**entry, "target": CORE_TABLES[name], "status": "MAPPING_DEFINED_REQUIRES_VALIDATION"})
        else:
            unmapped.append({**entry, "status": "NO_CORE_MAPPING_QUARANTINE_FROM_IMPORT"})

    manifest = {
        "status": "DRY_RUN_MANIFEST_ONLY",
        "read_only": True,
        "writes_performed": False,
        "source_fingerprint_sha256": source_fingerprint,
        "source_table_count": len(observed),
        "source_row_total": sum(observed.values()),
        "mapped_core_tables": mapped,
        "unmapped_tables": unmapped,
        "unmapped_columns": _column_findings(tables),
        "status_value_findings": _status_findings(tables),
        "missing_source_foreign_keys": _foreign_key_gaps(tables),
        "synthetic_validation": validate_synthetic_fixtures(),
        "import_performed": False,
        "supabase_contacted": False,
        "limitations": [
            "Source inventory contains schema metadata, aggregate counts, and bounded status enums only.",
            "Synthetic validation exercises the pure planners; it does not validate live source rows.",
            "Canonical checksums cover redacted synthetic mapped fixtures, not live source contents.",
            "Missing source foreign-key declarations and unmapped fields require review before any import.",
            "Unmapped tables and columns remain excluded from import.",
            "A live-host inventory and separately approved isolated restore are still required.",
        ],
    }
    canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    manifest["manifest_fingerprint_sha256"] = hashlib.sha256(canonical).hexdigest()
    return manifest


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
