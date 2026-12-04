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
import uuid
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




_DESTINATION_SCHEMA_CONTRACT_VERSION = "2026-11-30.2"
_SYNTHETIC_NAMESPACE = uuid.UUID("9d4dbda2-6d8e-4a1c-92e6-4e4c37a92e4f")

# This policy mirrors the two checked-in Supabase migrations. It is a local
# contract only; it does not introspect or contact the Supabase project.
_DESTINATION_SCHEMA_POLICY = {
    "gc_divisions": {
        "columns": {
            "id": ("uuid", False), "slug": ("text", False),
            "display_name": ("text", False), "status": ("text", False),
            "created_at": ("timestamptz", False), "purpose": ("text", False),
            "source_status": ("text", True),
        },
        "unique_constraints": (("slug",),),
        "unique_indexes": (),
        "foreign_keys": (),
        "security": {
            "rls_enabled": True, "browser_role_privileges": False,
            "browser_role_policies": 0, "service_role_access": True,
        },
        "enum_checks": {"status": frozenset({"active", "paused", "archived"})},
        "text_checks": {
            "slug": {"min": 2, "max": 40, "pattern": "^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$"},
            "display_name": {"min": 1, "max": 100},
        },
        "range_checks": {},
    },
    "gc_agents": {
        "columns": {
            "id": ("uuid", False), "machine_id": ("text", False),
            "division_id": ("uuid", False), "role": ("text", False),
            "token_hash": ("text", True), "status": ("text", False),
            "lifecycle_state": ("text", False), "last_heartbeat_at": ("timestamptz", True),
            "created_at": ("timestamptz", False), "source_status": ("text", True),
            "lifecycle_cycle": ("integer", False),
            "lifecycle_last_transition": ("timestamptz", True),
            "lifecycle_current_goal": ("text", False),
            "lifecycle_sleep_reason": ("text", False),
            "lifecycle_updated_at": ("timestamptz", True),
        },
        "unique_constraints": (("machine_id",),),
        "unique_indexes": (),
        "foreign_keys": (("division_id", "gc_divisions", "id"),),
        "security": {
            "rls_enabled": True, "browser_role_privileges": False,
            "browser_role_policies": 0, "service_role_access": True,
        },
        "enum_checks": {
            "status": frozenset({"provisioned", "active", "paused", "revoked"}),
            "lifecycle_state": frozenset(LIFECYCLE_STATES),
        },
        "text_checks": {"machine_id": {"min": 3, "max": 80}, "role": {"min": 2, "max": 60}},
        "range_checks": {"lifecycle_cycle": {"min": 0}},
    },
    "gc_tasks": {
        "columns": {
            "id": ("uuid", False), "division_id": ("uuid", False),
            "task_key": ("text", False), "kind": ("text", False),
            "payload": ("jsonb", False), "status": ("text", False),
            "priority": ("integer", False), "attempt_count": ("integer", False),
            "max_attempts": ("integer", False), "assigned_agent_id": ("uuid", True),
            "lease_token_hash": ("text", True), "lease_expires_at": ("timestamptz", True),
            "result": ("jsonb", True), "created_at": ("timestamptz", False),
            "updated_at": ("timestamptz", False), "completed_at": ("timestamptz", True),
            "required_role": ("text", False), "last_error": ("text", False),
            "source_status": ("text", True), "source_task_id": ("bigint", True),
        },
        "unique_constraints": (("task_key",),),
        "unique_indexes": (
            {"columns": ("source_task_id",), "predicate": "SOURCE_TASK_ID IS NOT NULL"},
        ),
        "foreign_keys": (
            ("division_id", "gc_divisions", "id"),
            ("assigned_agent_id", "gc_agents", "id"),
        ),
        "security": {
            "rls_enabled": True, "browser_role_privileges": False,
            "browser_role_policies": 0, "service_role_access": True,
        },
        "enum_checks": {
            "status": frozenset({"pending", "leased", "done", "failed", "dead_letter", "cancelled"}),
        },
        "text_checks": {"task_key": {"min": 3, "max": 120}, "kind": {"min": 2, "max": 80}},
        "range_checks": {
            "priority": {"min": -1000, "max": 1000},
            "attempt_count": {"min": 0},
            "max_attempts": {"min": 1, "max": 10},
        },
    },
    "gc_audit_events": {
        "columns": {
            "id": ("bigint", False), "occurred_at": ("timestamptz", False),
            "actor_type": ("text", False), "actor_id": ("text", False),
            "action": ("text", False), "resource_type": ("text", False),
            "resource_id": ("text", False), "details": ("jsonb", False),
            "source_event_key": ("text", True), "source_table": ("text", True),
            "source_primary_key": ("text", True),
        },
        "unique_constraints": (),
        "unique_indexes": (
            {"columns": ("source_event_key",), "predicate": "SOURCE_EVENT_KEY IS NOT NULL"},
        ),
        "foreign_keys": (),
        "security": {
            "rls_enabled": True, "browser_role_privileges": False,
            "browser_role_policies": 0, "service_role_access": True,
        },
        "enum_checks": {
            "actor_type": frozenset({"owner", "agent", "system", "provider"}),
        },
        "text_checks": {
            "actor_id": {"min": 1, "max": 120},
            "action": {"min": 1, "max": 100},
            "resource_type": {"min": 1, "max": 80},
            "resource_id": {"min": 0, "max": 120},
        },
        "range_checks": {},
    },
}


def _schema_type(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = " ".join(value.strip().lower().split())
    aliases = {
        "timestamp with time zone": "timestamptz",
        "timestamp without time zone": "timestamp",
        "character varying": "varchar",
        "double precision": "float8",
    }
    return aliases.get(normalized, normalized)


def destination_schema_reconciliation(schema_inventory: dict[str, Any]) -> dict[str, Any]:
    """Compare a supplied, offline schema descriptor with the checked-in SQL contract.

    The descriptor is metadata only. This function performs no SQL, HTTP, or
    Supabase access and never accepts or returns table row values.
    """
    if not isinstance(schema_inventory, dict) or not isinstance(schema_inventory.get("tables"), list):
        raise ValueError("destination schema inventory must contain a tables list")

    tables: dict[str, dict[str, Any]] = {}
    for table in schema_inventory["tables"]:
        if not isinstance(table, dict) or not isinstance(table.get("name"), str):
            raise ValueError("invalid destination table metadata")
        name = table["name"]
        if not name or len(name) > 128 or any(ord(ch) < 32 or ord(ch) == 127 for ch in name):
            raise ValueError("invalid destination table name")
        if name in tables:
            raise ValueError("duplicate destination table metadata")
        tables[name] = table

    missing_tables = []
    missing_columns = []
    column_mismatches = []
    unknown_columns = []
    missing_unique_constraints = []
    missing_unique_indexes = []
    missing_foreign_keys = []
    missing_enum_checks = []
    security_mismatches = []
    missing_text_checks = []
    missing_range_checks = []

    for table_name, policy in _DESTINATION_SCHEMA_POLICY.items():
        table = tables.get(table_name)
        if table is None:
            missing_tables.append(_safe_identifier(table_name))
            continue

        raw_columns = table.get("columns")
        if not isinstance(raw_columns, list):
            raw_columns = []
        columns: dict[str, dict[str, Any]] = {}
        for column in raw_columns:
            if not isinstance(column, dict) or not isinstance(column.get("name"), str):
                raise ValueError("invalid destination column metadata")
            column_name = column["name"]
            if not column_name or len(column_name) > 128:
                raise ValueError("invalid destination column name")
            if column_name in columns:
                raise ValueError("duplicate destination column metadata")
            columns[column_name] = column

        for column_name, (expected_type, expected_nullable) in policy["columns"].items():
            actual = columns.get(column_name)
            if actual is None:
                missing_columns.append({
                    "table": _safe_identifier(table_name),
                    "column": _safe_identifier(column_name),
                })
                continue
            actual_type = _schema_type(actual.get("type"))
            actual_nullable = actual.get("nullable")
            if actual_type != expected_type or type(actual_nullable) is not bool or actual_nullable != expected_nullable:
                column_mismatches.append({
                    "table": _safe_identifier(table_name),
                    "column": _safe_identifier(column_name),
                    "reason": "TYPE_OR_NULLABILITY_MISMATCH",
                })

        for column_name in sorted(set(columns) - set(policy["columns"])):
            unknown_columns.append({
                "table": _safe_identifier(table_name),
                "column": _safe_identifier(column_name),
            })

        raw_unique_constraints = table.get("unique_constraints", [])
        if not isinstance(raw_unique_constraints, list):
            raise ValueError("invalid destination unique-constraint metadata")
        actual_unique = set()
        for item in raw_unique_constraints:
            if isinstance(item, list) and item and all(isinstance(value, str) for value in item):
                actual_unique.add(tuple(item))
        for expected in policy["unique_constraints"]:
            if expected not in actual_unique:
                missing_unique_constraints.append({
                    "table": _safe_identifier(table_name),
                    "columns": [_safe_identifier(value) for value in expected],
                })

        raw_unique_indexes = table.get("unique_indexes", [])
        if not isinstance(raw_unique_indexes, list):
            raise ValueError("invalid destination unique-index metadata")
        actual_indexes = set()
        for item in raw_unique_indexes:
            if not isinstance(item, dict):
                continue
            index_columns = item.get("columns")
            predicate = item.get("predicate", "")
            if (
                isinstance(index_columns, list)
                and index_columns
                and all(isinstance(value, str) for value in index_columns)
                and isinstance(predicate, str)
            ):
                normalized_predicate = " ".join(predicate.upper().split())
                actual_indexes.add((tuple(index_columns), normalized_predicate))
        for expected in policy["unique_indexes"]:
            key = (expected["columns"], " ".join(expected["predicate"].upper().split()))
            if key not in actual_indexes:
                missing_unique_indexes.append({
                    "table": _safe_identifier(table_name),
                    "columns": [_safe_identifier(value) for value in expected["columns"]],
                    "predicate": expected["predicate"],
                })

        raw_foreign_keys = table.get("foreign_keys", [])
        if not isinstance(raw_foreign_keys, list):
            raise ValueError("invalid destination foreign-key metadata")
        actual_foreign_keys = set()
        for item in raw_foreign_keys:
            if not isinstance(item, dict):
                continue
            source_column = item.get("column")
            parent_table = item.get("referenced_table")
            parent_column = item.get("referenced_column")
            if all(isinstance(value, str) for value in (source_column, parent_table, parent_column)):
                actual_foreign_keys.add((source_column, parent_table, parent_column))
        for expected in policy["foreign_keys"]:
            if expected not in actual_foreign_keys:
                missing_foreign_keys.append({
                    "table": _safe_identifier(table_name),
                    "column": _safe_identifier(expected[0]),
                    "referenced_table": _safe_identifier(expected[1]),
                    "referenced_column": _safe_identifier(expected[2]),
                })

        actual_security = table.get("security", {})
        if not isinstance(actual_security, dict):
            raise ValueError("invalid destination security metadata")
        for setting, expected_value in policy["security"].items():
            if actual_security.get(setting) != expected_value:
                security_mismatches.append({
                    "table": _safe_identifier(table_name),
                    "setting": setting,
                })

        actual_enum_checks = table.get("enum_checks", {})
        if not isinstance(actual_enum_checks, dict):
            raise ValueError("invalid destination enum-check metadata")
        for column_name, expected_values in policy["enum_checks"].items():
            actual_values = actual_enum_checks.get(column_name)
            if (
                not isinstance(actual_values, list)
                or any(not isinstance(value, str) for value in actual_values)
                or set(actual_values) != set(expected_values)
            ):
                missing_enum_checks.append({
                    "table": _safe_identifier(table_name),
                    "column": _safe_identifier(column_name),
                })

        actual_text_checks = table.get("text_checks", {})
        if not isinstance(actual_text_checks, dict):
            raise ValueError("invalid destination text-check metadata")
        for column_name, expected_check in policy["text_checks"].items():
            if actual_text_checks.get(column_name) != expected_check:
                missing_text_checks.append({
                    "table": _safe_identifier(table_name),
                    "column": _safe_identifier(column_name),
                })

        actual_range_checks = table.get("range_checks", {})
        if not isinstance(actual_range_checks, dict):
            raise ValueError("invalid destination range-check metadata")
        for column_name, expected_range in policy["range_checks"].items():
            if actual_range_checks.get(column_name) != expected_range:
                missing_range_checks.append({
                    "table": _safe_identifier(table_name),
                    "column": _safe_identifier(column_name),
                })

    unknown_tables = sorted(
        _safe_identifier(name) for name in set(tables) - set(_DESTINATION_SCHEMA_POLICY)
    )
    findings = (
        missing_tables, missing_columns, column_mismatches, unknown_columns,
        missing_unique_constraints, missing_unique_indexes, missing_foreign_keys,
        missing_enum_checks, security_mismatches, missing_text_checks, missing_range_checks, unknown_tables,
    )
    normalized_schema = []
    for name, table in sorted(tables.items()):
        columns = table.get("columns") if isinstance(table.get("columns"), list) else []
        normalized_schema.append({
            "name": _safe_identifier(name),
            "columns": sorted([
                {
                    "name": _safe_identifier(item.get("name", "")),
                    "type": _schema_type(item.get("type")) or "[UNKNOWN_TYPE]",
                    "nullable": item.get("nullable") if type(item.get("nullable")) is bool else None,
                }
                for item in columns if isinstance(item, dict)
            ], key=lambda item: item["name"]),
            "unique_constraints": sorted([
                sorted(_safe_identifier(value) for value in item)
                for item in table.get("unique_constraints", [])
                if isinstance(item, list) and all(isinstance(value, str) for value in item)
            ]),
            "unique_indexes": sorted([
                {
                    "columns": sorted(_safe_identifier(value) for value in item.get("columns", [])),
                    "predicate": " ".join(item.get("predicate", "").upper().split()),
                }
                for item in table.get("unique_indexes", [])
                if isinstance(item, dict)
                and isinstance(item.get("columns"), list)
                and all(isinstance(value, str) for value in item.get("columns", []))
                and isinstance(item.get("predicate", ""), str)
            ], key=lambda item: (item["columns"], item["predicate"])),
            "foreign_keys": sorted([
                {
                    "column": _safe_identifier(item.get("column", "")),
                    "referenced_table": _safe_identifier(item.get("referenced_table", "")),
                    "referenced_column": _safe_identifier(item.get("referenced_column", "")),
                }
                for item in table.get("foreign_keys", [])
                if isinstance(item, dict)
            ], key=lambda item: (item["column"], item["referenced_table"], item["referenced_column"])),
            "security": {
                key: table.get("security", {}).get(key)
                for key in sorted(_DESTINATION_SCHEMA_POLICY.get(name, {}).get("security", {}))
            },
            "enum_checks": {
                _safe_identifier(key): sorted(value)
                for key, value in sorted(table.get("enum_checks", {}).items())
                if isinstance(key, str) and isinstance(value, list) and all(isinstance(entry, str) for entry in value)
            },
            "text_checks": {
                _safe_identifier(key): value
                for key, value in sorted(table.get("text_checks", {}).items())
                if isinstance(key, str) and isinstance(value, dict)
            },
            "range_checks": {
                _safe_identifier(key): value
                for key, value in sorted(table.get("range_checks", {}).items())
                if isinstance(key, str) and isinstance(value, dict)
            },
        })
    schema_bytes = json.dumps(normalized_schema, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {
        "status": "READY" if not any(findings) else "BLOCKED",
        "contract_version": _DESTINATION_SCHEMA_CONTRACT_VERSION,
        "schema_fingerprint_sha256": hashlib.sha256(schema_bytes).hexdigest(),
        "destination_contacted": False,
        "writes_performed": False,
        "missing_tables": missing_tables,
        "missing_columns": missing_columns,
        "column_mismatches": column_mismatches,
        "unknown_columns": unknown_columns,
        "missing_unique_constraints": missing_unique_constraints,
        "missing_unique_indexes": missing_unique_indexes,
        "missing_foreign_keys": missing_foreign_keys,
        "missing_enum_checks": missing_enum_checks,
        "security_mismatches": security_mismatches,
        "missing_text_checks": missing_text_checks,
        "missing_range_checks": missing_range_checks,
        "unknown_tables": unknown_tables,
    }


def _synthetic_id(kind: str, key: str) -> str:
    return str(uuid.uuid5(_SYNTHETIC_NAMESPACE, f"{kind}:{key}"))


def _plan_synthetic_rows(fixtures: dict[str, list[dict[str, Any]]]) -> dict[str, list[dict[str, Any]]]:
    divisions = []
    for row in fixtures.get("divisions", []):
        try:
            divisions.append(plan_division(row))
        except MigrationMappingError:
            continue
    division_slugs = {
        row["slug"] for row in divisions if isinstance(row.get("slug"), str)
    }

    lifecycle_by_agent = {
        row.get("machine_id"): row for row in fixtures.get("agent_lifecycle", [])
        if isinstance(row.get("machine_id"), str)
    }
    agents = []
    for row in fixtures.get("machine_agents", []):
        if row.get("division_slug") not in division_slugs:
            continue
        try:
            agents.append(plan_agent(row, lifecycle_by_agent.get(row.get("machine_id"))))
        except MigrationMappingError:
            continue

    tasks = []
    for row in fixtures.get("agent_tasks", []):
        if row.get("division_slug") not in division_slugs:
            continue
        try:
            planned = plan_task(row, claimed_policy="quarantine")
            if planned.get("action") != "quarantine":
                tasks.append(planned)
        except MigrationMappingError:
            continue

    audit_events = []
    for row in fixtures.get("audit_log", []):
        try:
            audit_events.append(plan_audit_event(row))
        except MigrationMappingError:
            continue
    return {
        "divisions": divisions,
        "agents": agents,
        "tasks": tasks,
        "audit_events": audit_events,
    }


def synthetic_destination_fixtures(
    fixtures: dict[str, list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Create deterministic destination-shaped rows from fixed synthetic source fixtures."""
    fixtures = _synthetic_fixtures() if fixtures is None else fixtures
    validate_synthetic_fixtures(fixtures)
    planned = _plan_synthetic_rows(fixtures)
    division_ids = {
        row["slug"]: _synthetic_id("division", row["slug"])
        for row in planned["divisions"]
    }
    agent_ids = {
        row["machine_id"]: _synthetic_id("agent", row["machine_id"])
        for row in planned["agents"]
    }

    destination = {
        "gc_divisions": [
            {
                "id": division_ids[row["slug"]],
                "slug": row["slug"],
                "display_name": row["display_name"],
                "purpose": row["purpose"],
                "status": row["status"],
                "source_status": row["source_status"],
                "created_at": row["created_at"],
            }
            for row in planned["divisions"]
        ],
        "gc_agents": [
            {
                "id": agent_ids[row["machine_id"]],
                "machine_id": row["machine_id"],
                "division_id": division_ids[row["division_slug"]],
                "role": row["role"],
                "token_hash": None,
                "status": row["status"],
                "source_status": row["source_status"],
                "lifecycle_state": row["lifecycle_state"],
                "lifecycle_cycle": row["lifecycle_cycle"],
                "lifecycle_last_transition": row["lifecycle_last_transition"],
                "lifecycle_current_goal": row["lifecycle_current_goal"],
                "lifecycle_sleep_reason": row["lifecycle_sleep_reason"],
                "lifecycle_updated_at": row["lifecycle_updated_at"],
                "created_at": row["created_at"],
                "last_heartbeat_at": None,
            }
            for row in planned["agents"]
        ],
        "gc_tasks": [
            {
                "id": _synthetic_id("task", str(row["task_key"])),
                "division_id": division_ids[row["division_slug"]],
                "task_key": row["task_key"],
                "kind": row["kind"],
                "payload": row["payload"],
                "status": row["status"],
                "priority": row["priority"],
                "attempt_count": row["attempt_count"],
                "max_attempts": row["max_attempts"],
                "assigned_agent_id": None,
                "lease_token_hash": None,
                "lease_expires_at": None,
                "result": row["result"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "completed_at": None,
                "required_role": row["required_role"],
                "last_error": row["last_error"],
                "source_status": row["source_status"],
                "source_task_id": row["source_task_id"],
            }
            for row in planned["tasks"]
        ],
        "gc_audit_events": [
            {
                "id": index + 1,
                "occurred_at": row["occurred_at"],
                "actor_type": row["actor_type"],
                "actor_id": row["actor_id"],
                "action": row["action"],
                "resource_type": row["resource_type"],
                "resource_id": row["resource_id"],
                "details": row["details"],
                "source_event_key": row["source_event_key"],
                "source_table": row["source_table"],
                "source_primary_key": row["source_primary_key"],
            }
            for index, row in enumerate(planned["audit_events"])
        ],
    }
    return {
        "mode": "SYNTHETIC_DESTINATION_FIXTURES_ONLY",
        "tables": destination,
    }


def _destination_key_counts(rows: list[dict[str, Any]], field: str, kind: str) -> dict[str, int]:
    values = []
    missing = 0
    for row in rows:
        value = row.get(field)
        valid = (
            isinstance(value, str) and bool(value.strip())
            if kind == "text"
            else type(value) is int and value > 0
        )
        if not valid:
            missing += 1
        else:
            values.append(value)
    counts: dict[Any, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return {
        "missing_key_rows": missing,
        "duplicate_key_rows": sum(count - 1 for count in counts.values() if count > 1),
        "unique_key_count": len(counts),
    }


def reconcile_synthetic_destination(
    fixtures: dict[str, list[dict[str, Any]]] | None = None,
    destination_fixtures: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare pure source plans with synthetic destination-shaped fixtures only."""
    fixtures = _synthetic_fixtures() if fixtures is None else fixtures
    validate_synthetic_fixtures(fixtures)
    planned = _plan_synthetic_rows(fixtures)
    destination_fixtures = (
        synthetic_destination_fixtures(fixtures)
        if destination_fixtures is None else destination_fixtures
    )
    if (
        not isinstance(destination_fixtures, dict)
        or destination_fixtures.get("mode") != "SYNTHETIC_DESTINATION_FIXTURES_ONLY"
        or not isinstance(destination_fixtures.get("tables"), dict)
    ):
        raise ValueError("destination input must be marked as synthetic fixtures only")
    destination = destination_fixtures["tables"]
    expected_tables = {"gc_divisions", "gc_agents", "gc_tasks", "gc_audit_events"}
    if set(destination) != expected_tables:
        raise ValueError("synthetic destination tables do not match the core schema")
    if any(
        not isinstance(destination[name], list)
        or any(not isinstance(row, dict) for row in destination[name])
        for name in expected_tables
    ):
        raise ValueError("synthetic destination rows must be objects in lists")

    divisions = destination["gc_divisions"]
    agents = destination["gc_agents"]
    tasks = destination["gc_tasks"]
    audit_events = destination["gc_audit_events"]
    division_ids = {
        row.get("id") for row in divisions if isinstance(row.get("id"), str)
    }
    division_slug_by_id = {
        row.get("id"): row.get("slug") for row in divisions
        if isinstance(row.get("id"), str) and isinstance(row.get("slug"), str)
    }
    agent_ids = {
        row.get("id") for row in agents if isinstance(row.get("id"), str)
    }

    expected = {
        "divisions": planned["divisions"],
        "agents": planned["agents"],
        "lifecycle": [
            {
                "machine_id": row["machine_id"],
                "lifecycle_state": row["lifecycle_state"],
                "lifecycle_cycle": row["lifecycle_cycle"],
                "lifecycle_last_transition": row["lifecycle_last_transition"],
                "lifecycle_current_goal": row["lifecycle_current_goal"],
                "lifecycle_sleep_reason": row["lifecycle_sleep_reason"],
                "lifecycle_updated_at": row["lifecycle_updated_at"],
            }
            for row in planned["agents"]
        ],
        "tasks": planned["tasks"],
        "audit_events": planned["audit_events"],
    }

    actual = {
        "divisions": [
            {key: row.get(key) for key in (
                "slug", "display_name", "purpose", "status", "source_status", "created_at"
            )}
            for row in divisions
        ],
        "agents": [
            {
                "machine_id": row.get("machine_id"),
                "division_slug": division_slug_by_id.get(row.get("division_id"), "[UNRESOLVED_DIVISION]"),
                "role": row.get("role"),
                "status": row.get("status"),
                "source_status": row.get("source_status"),
                "lifecycle_state": row.get("lifecycle_state"),
                "lifecycle_cycle": row.get("lifecycle_cycle"),
                "lifecycle_last_transition": row.get("lifecycle_last_transition"),
                "lifecycle_current_goal": row.get("lifecycle_current_goal"),
                "lifecycle_sleep_reason": row.get("lifecycle_sleep_reason"),
                "lifecycle_updated_at": row.get("lifecycle_updated_at"),
                "created_at": row.get("created_at"),
            }
            for row in agents
        ],
        "lifecycle": [
            {
                "machine_id": row.get("machine_id"),
                "lifecycle_state": row.get("lifecycle_state"),
                "lifecycle_cycle": row.get("lifecycle_cycle"),
                "lifecycle_last_transition": row.get("lifecycle_last_transition"),
                "lifecycle_current_goal": row.get("lifecycle_current_goal"),
                "lifecycle_sleep_reason": row.get("lifecycle_sleep_reason"),
                "lifecycle_updated_at": row.get("lifecycle_updated_at"),
            }
            for row in agents
        ],
        "tasks": [
            {
                "task_key": row.get("task_key"),
                "division_slug": division_slug_by_id.get(row.get("division_id"), "[UNRESOLVED_DIVISION]"),
                "required_role": row.get("required_role"),
                "kind": row.get("kind"),
                "payload": row.get("payload"),
                "status": row.get("status"),
                "source_status": row.get("source_status"),
                "source_task_id": row.get("source_task_id"),
                "priority": row.get("priority"),
                "attempt_count": row.get("attempt_count"),
                "max_attempts": row.get("max_attempts"),
                "assigned_agent_id": row.get("assigned_agent_id"),
                "lease_token_hash": row.get("lease_token_hash"),
                "lease_expires_at": row.get("lease_expires_at"),
                "result": row.get("result"),
                "last_error": row.get("last_error"),
                "created_at": row.get("created_at"),
                "updated_at": row.get("updated_at"),
            }
            for row in tasks
        ],
        "audit_events": [
            {
                "occurred_at": row.get("occurred_at"),
                "actor_type": row.get("actor_type"),
                "actor_id": row.get("actor_id"),
                "action": row.get("action"),
                "resource_type": row.get("resource_type"),
                "resource_id": row.get("resource_id"),
                "details": row.get("details"),
                "source_event_key": row.get("source_event_key"),
                "source_table": row.get("source_table"),
                "source_primary_key": row.get("source_primary_key"),
            }
            for row in audit_events
        ],
    }

    source_counts = {name: len(rows) for name, rows in expected.items()}
    destination_counts = {
        "divisions": len(divisions), "agents": len(agents),
        "lifecycle": len(agents), "tasks": len(tasks), "audit_events": len(audit_events),
    }
    source_checksums = {name: _canonical_checksum(rows) for name, rows in expected.items()}
    destination_checksums = {name: _canonical_checksum(rows) for name, rows in actual.items()}

    key_findings = {
        "divisions": {"slug": _destination_key_counts(divisions, "slug", "text")},
        "agents": {"machine_id": _destination_key_counts(agents, "machine_id", "text")},
        "lifecycle": {"machine_id": _destination_key_counts(agents, "machine_id", "text")},
        "tasks": {
            "task_key": _destination_key_counts(tasks, "task_key", "text"),
            "source_task_id": _destination_key_counts(tasks, "source_task_id", "integer"),
        },
        "audit_events": {
            "source_event_key": _destination_key_counts(audit_events, "source_event_key", "text"),
        },
    }
    orphan_rows = {
        "agent_division": sum(1 for row in agents if row.get("division_id") not in division_ids),
        "task_division": sum(1 for row in tasks if row.get("division_id") not in division_ids),
        "task_agent": sum(
            1 for row in tasks
            if row.get("assigned_agent_id") is not None and row.get("assigned_agent_id") not in agent_ids
        ),
    }
    credential_rows = sum(1 for row in agents if row.get("token_hash") not in (None, ""))
    active_lease_rows = sum(
        1 for row in tasks
        if row.get("assigned_agent_id") is not None
        or row.get("lease_token_hash") not in (None, "")
        or row.get("lease_expires_at") is not None
    )
    source_keys_ready = idempotency_report(fixtures)["status"] == "READY"
    parity = (
        source_keys_ready
        and source_counts == destination_counts
        and source_checksums == destination_checksums
        and all(
            finding["missing_key_rows"] == 0 and finding["duplicate_key_rows"] == 0
            for entity in key_findings.values() for finding in entity.values()
        )
        and all(value == 0 for value in orphan_rows.values())
        and credential_rows == 0
        and active_lease_rows == 0
    )
    return {
        "status": "READY" if parity else "BLOCKED",
        "mode": "SYNTHETIC_DESTINATION_RECONCILIATION_ONLY",
        "live_source_rows_read": 0,
        "destination_contacted": False,
        "writes_performed": False,
        "row_payloads_emitted": False,
        "source_key_validation": "READY" if source_keys_ready else "BLOCKED",
        "source_planned_counts": source_counts,
        "destination_fixture_counts": destination_counts,
        "count_deltas": {
            name: destination_counts[name] - source_counts[name] for name in source_counts
        },
        "canonical_checksums_sha256": {
            "source": source_checksums,
            "destination_fixture": destination_checksums,
        },
        "destination_idempotency": key_findings,
        "orphan_foreign_key_rows": orphan_rows,
        "credential_hash_rows": credential_rows,
        "active_lease_rows": active_lease_rows,
    }


def build_manifest(
    inventory: dict[str, Any], *, destination_schema: dict[str, Any] | None = None
) -> dict[str, Any]:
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

    synthetic_destination = reconcile_synthetic_destination()
    destination_schema_result = (
        destination_schema_reconciliation(destination_schema)
        if destination_schema is not None
        else {
            "status": "NOT_RUN",
            "contract_version": _DESTINATION_SCHEMA_CONTRACT_VERSION,
            "destination_contacted": False,
            "reason": "No offline destination schema descriptor was supplied.",
        }
    )
    manifest = {
        "status": "DRY_RUN_MANIFEST_ONLY",
        "migration_ready": False,
        "synthetic_destination_reconciliation": synthetic_destination,
        "destination_schema_reconciliation": destination_schema_result,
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
            "Synthetic destination parity is not a live Supabase comparison or an import authorization.",
            "Destination schema reconciliation remains NOT_RUN unless an offline schema descriptor is supplied.",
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
