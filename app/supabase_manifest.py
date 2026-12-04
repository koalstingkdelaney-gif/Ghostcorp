"""Synthetic-only, zero-write Supabase migration manifest.

This module exercises the existing row mappers without opening SQLite,
contacting Supabase, exporting production records, or writing a destination.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from .supabase_migration import (
    MigrationMappingError,
    plan_agent,
    plan_audit_event,
    plan_division,
    plan_task,
)

FIXTURE_VERSION = "ghostcorp-supabase-migration-synthetic-v1"


def _checksum(rows: list[dict[str, Any]], key: str) -> str:
    ordered = sorted(rows, key=lambda row: str(row.get(key, "")))
    canonical = json.dumps(
        ordered, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def build_synthetic_manifest() -> dict[str, Any]:
    """Exercise mapping and validation with built-in synthetic fixtures only."""
    raw_divisions = [
        {
            "id": 1, "slug": "research-lab", "display_name": "Synthetic Research",
            "purpose": "Synthetic fixture only", "status": "PROVISIONED",
            "created_at": "2026-01-01T00:00:00Z",
        }
    ]
    raw_agents = [
        {
            "machine_id": "gca_synthetic_0001", "division_slug": "research-lab",
            "role": "researcher", "status": "PROVISIONED",
            "token_hash": "SYNTHETIC_TOKEN_HASH_MUST_NOT_BE_EXPORTED",
            "created_at": "2026-01-01T00:00:00Z",
        },
        {
            "machine_id": "gca_synthetic_missing_fk", "division_slug": "missing-lab",
            "role": "researcher", "status": "PROVISIONED",
            "token_hash": "SYNTHETIC_ONLY",
            "created_at": "2026-01-01T00:00:00Z",
        },
    ]
    lifecycle = {
        "mode": "SLEEPING", "cycle": 2,
        "last_transition": "2026-01-01T00:00:00Z",
        "current_goal": "Synthetic test goal", "sleep_reason": "fixture",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    raw_tasks = [
        {
            "id": 101, "task_key": "synthetic-queued-001",
            "division_slug": "research-lab", "required_role": "researcher",
            "task_type": "research_summary", "payload": {"prompt": "Synthetic fixture only"},
            "status": "queued", "attempt_count": 0, "max_attempts": 3,
            "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z",
        },
        {
            "id": 102, "task_key": "synthetic-claimed-002",
            "division_slug": "research-lab", "required_role": "researcher",
            "task_type": "research_summary", "payload": {"prompt": "Requeue synthetic work"},
            "status": "claimed", "claimed_by": "gca_synthetic_0001",
            "lease_token_hash": "SYNTHETIC_LEASE_HASH", "lease_until": 9999999999,
            "attempt_count": 1, "max_attempts": 3,
        },
    ]

    mapped_divisions = []
    mapped_agents = []
    mapped_tasks = []
    mapped_audit = []
    quarantine: dict[str, int] = {}

    def reject(reason: str) -> None:
        quarantine[reason] = quarantine.get(reason, 0) + 1

    for row in raw_divisions:
        try:
            mapped_divisions.append(plan_division(row))
        except MigrationMappingError:
            reject("invalid_status_or_division")

    division_slugs = {row["slug"] for row in mapped_divisions}
    for row in raw_agents:
        try:
            mapped = plan_agent(row, lifecycle)
            if mapped["division_slug"] not in division_slugs:
                reject("missing_foreign_key")
                continue
            mapped_agents.append(mapped)
        except MigrationMappingError:
            reject("invalid_agent_mapping")

    for row in raw_tasks:
        try:
            mapped = plan_task(row, claimed_policy="requeue")
            if mapped["division_slug"] not in division_slugs:
                reject("missing_foreign_key")
                continue
            mapped_tasks.append(mapped)
        except MigrationMappingError:
            reject("invalid_task_mapping")

    # Negative fixtures exercise fail-closed validation. They are counted only;
    # their values and contents are never included in the returned manifest.
    try:
        plan_division({
            "slug": "unknown-status-lab", "display_name": "Synthetic",
            "purpose": "", "status": "UNKNOWN_SYNTHETIC_STATUS",
        })
    except MigrationMappingError:
        reject("invalid_status_or_division")

    try:
        plan_task({
            "task_key": "synthetic-invalid-json", "division_slug": "research-lab",
            "task_type": "research_summary", "payload": "{not-json",
            "status": "queued",
        })
    except MigrationMappingError:
        reject("invalid_json")

    try:
        plan_task({
            "task_key": "synthetic-oversized-payload", "division_slug": "research-lab",
            "task_type": "research_summary", "payload": {"padding": "x" * 70000},
            "status": "queued",
        })
    except MigrationMappingError:
        reject("payload_size_violation")

    mapped_audit.append(plan_audit_event({
        "id": 9001, "at": "2026-01-01T00:00:00Z",
        "actor": "synthetic-agent", "action": "synthetic_fixture",
        "detail": "Synthetic audit event; no production data.",
    }))

    groups = {
        "divisions": mapped_divisions,
        "agents": mapped_agents,
        "tasks": mapped_tasks,
        "audit_events": mapped_audit,
    }
    checksums = {
        name: _checksum(rows, {
            "divisions": "slug",
            "agents": "machine_id",
            "tasks": "task_key",
            "audit_events": "source_event_key",
        }[name])
        for name, rows in groups.items()
    }
    accepted = {name: len(rows) for name, rows in groups.items()}
    return {
        "status": "SYNTHETIC_DRY_RUN_COMPLETE",
        "fixture_version": FIXTURE_VERSION,
        "synthetic_fixtures_only": True,
        "live_database_accessed": False,
        "destination_contacted": False,
        "writes_performed": False,
        "row_values_exported": False,
        "migration_ready": False,
        "accepted_counts": accepted,
        "accepted_total": sum(accepted.values()),
        "quarantined_counts": dict(sorted(quarantine.items())),
        "quarantined_total": sum(quarantine.values()),
        "canonical_sha256": checksums,
        "checksum_scope": "canonical mapped synthetic fixture rows; no live source rows",
        "limitations": [
            "This is a mapper/validation rehearsal, not a live SQLite inventory.",
            "No Supabase request, insert, update, or delete is performed.",
            "No production row values, token hashes, lease hashes, or customer data are read.",
            "Foreign-key checks use only the synthetic division fixture set.",
            "Owner approval and a separate backup/restore gate remain required before any live migration.",
        ],
    }
