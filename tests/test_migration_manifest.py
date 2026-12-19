import copy

import pytest

from scripts.migration_manifest import (
    build_manifest,
    destination_schema_reconciliation,
    idempotency_report,
    reconcile_synthetic_destination,
    synthetic_destination_fixtures,
    validate_synthetic_fixtures,
)


def inventory(tables):
    return {
        "status": "READ_ONLY_INVENTORY_COMPLETE",
        "read_only": True,
        "writes_performed": False,
        "database_fingerprint_sha256": "a" * 64,
        "tables": tables,
    }


def test_manifest_maps_only_documented_core_tables():
    result = build_manifest(inventory([
        {"name": "divisions", "row_count": 2},
        {"name": "machine_agents", "row_count": 4},
        {"name": "customer_leads", "row_count": 7},
    ]))
    assert result["status"] == "DRY_RUN_MANIFEST_ONLY"
    assert result["source_row_total"] == 13
    assert [row["source_table"] for row in result["mapped_core_tables"]] == [
        "divisions", "machine_agents"
    ]
    assert result["unmapped_tables"] == [{
        "source_table": "customer_leads",
        "source_rows": 7,
        "status": "NO_CORE_MAPPING_QUARANTINE_FROM_IMPORT",
    }]
    assert result["import_performed"] is False
    assert result["supabase_contacted"] is False
    assert len(result["manifest_fingerprint_sha256"]) == 64


def test_manifest_fingerprint_is_deterministic_and_count_sensitive():
    first = build_manifest(inventory([{"name": "divisions", "row_count": 2}]))
    same = build_manifest(inventory([{"name": "divisions", "row_count": 2}]))
    changed = build_manifest(inventory([{"name": "divisions", "row_count": 3}]))
    assert first["manifest_fingerprint_sha256"] == same["manifest_fingerprint_sha256"]
    assert first["manifest_fingerprint_sha256"] != changed["manifest_fingerprint_sha256"]


def test_manifest_rejects_inventory_without_read_only_markers():
    unsafe = inventory([])
    unsafe["writes_performed"] = True
    with pytest.raises(ValueError, match="safety markers"):
        build_manifest(unsafe)


@pytest.mark.parametrize("tables", [
    [{"name": "divisions", "row_count": -1}],
    [{"name": "divisions", "row_count": True}],
    [{"name": "", "row_count": 1}],
    [{"name": "bad\nname", "row_count": 1}],
    [{"name": "divisions", "row_count": 1}, {"name": "divisions", "row_count": 1}],
])
def test_manifest_rejects_invalid_counts_names_and_duplicates(tables):
    with pytest.raises(ValueError):
        build_manifest(inventory(tables))


def test_manifest_rejects_malformed_source_fingerprint():
    bad = inventory([])
    bad["database_fingerprint_sha256"] = "not-a-digest"
    with pytest.raises(ValueError, match="SHA-256"):
        build_manifest(bad)



def test_synthetic_preflight_reports_fail_closed_findings_and_checksums():
    result = validate_synthetic_fixtures()
    assert result["mode"] == "SYNTHETIC_FIXTURES_ONLY"
    assert result["idempotency_ready"] is True
    assert result["source_idempotency"]["status"] == "READY"
    assert result["live_source_rows_read"] == 0
    assert result["row_payloads_emitted"] is False
    assert result["mapped_rows"] == {
        "divisions": 1,
        "machine_agents": 1,
        "agent_tasks": 1,
        "audit_log": 1,
    }
    assert result["quarantined_rows"] == {"agent_tasks": 1}
    assert result["missing_foreign_key_rows"] == {
        "machine_agents": 1,
        "agent_lifecycle": 1,
        "agent_tasks": 1,
    }
    assert result["invalid_status_rows"] == 4
    assert result["invalid_json_rows"] == 1
    assert result["payload_size_violations"] == 1
    assert result["other_invalid_rows"] == 0
    assert set(result["canonical_checksums_sha256"]) == {
        "divisions", "machine_agents", "agent_tasks", "audit_log"
    }
    assert all(len(value) == 64 for value in result["canonical_checksums_sha256"].values())


def test_manifest_reports_unmapped_columns_status_values_and_fk_gaps():
    result = build_manifest(inventory([
        {
            "name": "divisions", "row_count": 1,
            "columns": [
                {"name": "id"}, {"name": "slug"}, {"name": "display_name"},
                {"name": "purpose"}, {"name": "status"}, {"name": "created_at"},
                {"name": "surprise_column"},
            ],
            "foreign_keys": [],
            "status_values": [{
                "column": "status", "distinct_value_count": 2, "truncated": False,
                "values": [
                    {"value": "PROVISIONED", "row_count": 1},
                    {"value": "UNKNOWN", "row_count": 1},
                ],
            }],
        },
        {
            "name": "machine_agents", "row_count": 1,
            "columns": [
                {"name": "id"}, {"name": "machine_id"}, {"name": "division_slug"},
                {"name": "role"}, {"name": "token_hash"}, {"name": "status"},
                {"name": "created_at"},
            ],
            "foreign_keys": [],
        },
        {
            "name": "agent_lifecycle", "row_count": 1,
            "columns": [{"name": "machine_id"}, {"name": "mode"}],
            "foreign_keys": [],
        },
        {
            "name": "agent_tasks", "row_count": 1,
            "columns": [{"name": "id"}, {"name": "task_key"}, {"name": "division_slug"}],
            "foreign_keys": [],
        },
    ]))
    division_columns = next(
        item for item in result["unmapped_columns"] if item["source_table"] == "divisions"
    )
    assert division_columns["unmapped_columns"] == ["surprise_column"]
    agent_columns = next(
        item for item in result["unmapped_columns"] if item["source_table"] == "machine_agents"
    )
    assert agent_columns["intentionally_excluded_columns"] == ["token_hash"]
    division_status = next(
        item for item in result["status_value_findings"]
        if item["source_table"] == "divisions"
    )
    assert [item["state"] for item in division_status["values"]] == [
        "MAPPED_STATUS", "UNMAPPED_STATUS_REQUIRES_REVIEW"
    ]
    assert len(result["missing_source_foreign_keys"]) == 3
    assert all(
        item["status"] == "MISSING_SOURCE_FOREIGN_KEY_DECLARATION"
        for item in result["missing_source_foreign_keys"]
    )
    assert "synthetic-only-never-export" not in str(result)



def test_manifest_redacts_untrusted_legacy_status_values():
    result = build_manifest(inventory([
        {
            "name": "legacy_table", "row_count": 1,
            "columns": [{"name": "status"}],
            "status_values": [{
                "column": "status", "distinct_value_count": 1, "truncated": False,
                "values": [{
                    "value": "person@example.com token=private-value",
                    "row_count": 1,
                }],
            }],
        }
    ]))
    serialized = str(result)
    assert "person@example.com" not in serialized
    assert "private-value" not in serialized
    finding = result["status_value_findings"][0]["values"][0]
    assert finding["value"] == "[REDACTED_NON_ENUM]"
    assert len(finding["value_sha256"]) == 64
    assert finding["state"] == "NO_ENUM_POLICY_REQUIRES_REVIEW"



def test_idempotency_report_blocks_duplicate_and_missing_source_keys():
    result = idempotency_report({
        "divisions": [
            {"slug": "research-lab"},
            {"slug": "research-lab"},
            {"slug": ""},
        ],
        "machine_agents": [
            {"machine_id": "gca_synthetic_001"},
            {"machine_id": "gca_synthetic_001"},
        ],
        "agent_lifecycle": [
            {"machine_id": "gca_synthetic_001"},
            {"machine_id": ""},
        ],
        "agent_tasks": [
            {"id": 4, "task_key": "task-004"},
            {"id": 4, "task_key": "task-004"},
            {"id": None, "task_key": ""},
        ],
        "audit_log": [{"id": 8}, {"id": 8}],
    })
    assert result["status"] == "BLOCKED"
    assert result["entities"]["divisions"]["key_fields"]["slug"] == {
        "missing_key_rows": 1, "duplicate_key_rows": 1, "unique_key_count": 1
    }
    assert result["entities"]["machine_agents"]["key_fields"]["machine_id"]["duplicate_key_rows"] == 1
    assert result["entities"]["agent_lifecycle"]["key_fields"]["machine_id"]["missing_key_rows"] == 1
    assert result["entities"]["agent_tasks"]["key_fields"]["id"]["duplicate_key_rows"] == 1
    assert result["entities"]["agent_tasks"]["key_fields"]["task_key"]["missing_key_rows"] == 1
    assert result["entities"]["audit_log"]["key_fields"]["id"]["duplicate_key_rows"] == 1
    assert "research-lab" not in str(result)
    assert "gca_synthetic_001" not in str(result)


def destination_schema_fixture():
    def columns(spec):
        return [
            {"name": name, "type": kind, "nullable": nullable}
            for name, kind, nullable in spec
        ]

    return {
        "tables": [
            {
                "name": "gc_divisions",
                "columns": columns([
                    ("id", "uuid", False), ("slug", "text", False),
                    ("display_name", "text", False), ("status", "text", False),
                    ("created_at", "timestamptz", False), ("purpose", "text", False),
                    ("source_status", "text", True),
                ]),
                "unique_constraints": [["slug"]],
                "unique_indexes": [],
                "foreign_keys": [],
                "security": {
                    "rls_enabled": True, "browser_role_privileges": False,
                    "browser_role_policies": 0, "service_role_access": True,
                },
                "enum_checks": {"status": ["active", "paused", "archived"]},
                "text_checks": {
                    "slug": {"min": 2, "max": 40, "pattern": "^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$"},
                    "display_name": {"min": 1, "max": 100},
                },
                "range_checks": {},
            },
            {
                "name": "gc_agents",
                "columns": columns([
                    ("id", "uuid", False), ("machine_id", "text", False),
                    ("division_id", "uuid", False), ("role", "text", False),
                    ("token_hash", "text", True), ("status", "text", False),
                    ("lifecycle_state", "text", False), ("last_heartbeat_at", "timestamptz", True),
                    ("created_at", "timestamptz", False), ("source_status", "text", True),
                    ("lifecycle_cycle", "integer", False),
                    ("lifecycle_last_transition", "timestamptz", True),
                    ("lifecycle_current_goal", "text", False),
                    ("lifecycle_sleep_reason", "text", False),
                    ("lifecycle_updated_at", "timestamptz", True),
                ]),
                "unique_constraints": [["machine_id"]],
                "unique_indexes": [],
                "foreign_keys": [
                    {"column": "division_id", "referenced_table": "gc_divisions", "referenced_column": "id"},
                ],
                "security": {
                    "rls_enabled": True, "browser_role_privileges": False,
                    "browser_role_policies": 0, "service_role_access": True,
                },
                "enum_checks": {
                    "status": ["provisioned", "active", "paused", "revoked"],
                    "lifecycle_state": ["INITIALIZING", "WORKING", "SLEEPING", "DREAMING", "WAKING", "PAUSED"],
                },
                "text_checks": {"machine_id": {"min": 3, "max": 80}, "role": {"min": 2, "max": 60}},
                "range_checks": {"lifecycle_cycle": {"min": 0}},
            },
            {
                "name": "gc_tasks",
                "columns": columns([
                    ("id", "uuid", False), ("division_id", "uuid", False),
                    ("task_key", "text", False), ("kind", "text", False),
                    ("payload", "jsonb", False), ("status", "text", False),
                    ("priority", "integer", False), ("attempt_count", "integer", False),
                    ("max_attempts", "integer", False), ("assigned_agent_id", "uuid", True),
                    ("lease_token_hash", "text", True), ("lease_expires_at", "timestamptz", True),
                    ("result", "jsonb", True), ("created_at", "timestamptz", False),
                    ("updated_at", "timestamptz", False), ("completed_at", "timestamptz", True),
                    ("required_role", "text", False), ("last_error", "text", False),
                    ("source_status", "text", True), ("source_task_id", "bigint", True),
                ]),
                "unique_constraints": [["task_key"]],
                "unique_indexes": [
                    {"columns": ["source_task_id"], "predicate": "source_task_id IS NOT NULL"},
                ],
                "foreign_keys": [
                    {"column": "division_id", "referenced_table": "gc_divisions", "referenced_column": "id"},
                    {"column": "assigned_agent_id", "referenced_table": "gc_agents", "referenced_column": "id"},
                ],
                "security": {
                    "rls_enabled": True, "browser_role_privileges": False,
                    "browser_role_policies": 0, "service_role_access": True,
                },
                "enum_checks": {
                    "status": ["pending", "leased", "done", "failed", "dead_letter", "cancelled"],
                },
                "text_checks": {"task_key": {"min": 3, "max": 120}, "kind": {"min": 2, "max": 80}},
                "range_checks": {
                    "priority": {"min": -1000, "max": 1000},
                    "attempt_count": {"min": 0},
                    "max_attempts": {"min": 1, "max": 10},
                },
            },
            {
                "name": "gc_audit_events",
                "columns": columns([
                    ("id", "bigint", False), ("occurred_at", "timestamptz", False),
                    ("actor_type", "text", False), ("actor_id", "text", False),
                    ("action", "text", False), ("resource_type", "text", False),
                    ("resource_id", "text", False), ("details", "jsonb", False),
                    ("source_event_key", "text", True), ("source_table", "text", True),
                    ("source_primary_key", "text", True),
                ]),
                "unique_constraints": [],
                "unique_indexes": [
                    {"columns": ["source_event_key"], "predicate": "source_event_key IS NOT NULL"},
                ],
                "foreign_keys": [],
                "security": {
                    "rls_enabled": True, "browser_role_privileges": False,
                    "browser_role_policies": 0, "service_role_access": True,
                },
                "enum_checks": {"actor_type": ["owner", "agent", "system", "provider"]},
                "text_checks": {
                    "actor_id": {"min": 1, "max": 120},
                    "action": {"min": 1, "max": 100},
                    "resource_type": {"min": 1, "max": 80},
                    "resource_id": {"min": 0, "max": 120},
                },
                "range_checks": {},
            },
        ]
    }


def test_destination_schema_reconciliation_matches_the_migration_contract():
    fixture = destination_schema_fixture()
    first = destination_schema_reconciliation(fixture)
    second = destination_schema_reconciliation(fixture)
    assert first["status"] == "READY"
    assert first["destination_contacted"] is False
    assert first["writes_performed"] is False
    assert first["schema_fingerprint_sha256"] == second["schema_fingerprint_sha256"]
    assert all(not first[key] for key in (
        "missing_tables", "missing_columns", "column_mismatches", "unknown_columns",
        "missing_unique_constraints", "missing_unique_indexes", "missing_foreign_keys",
        "missing_enum_checks", "missing_range_checks", "unknown_tables",
    ))


def test_destination_schema_reconciliation_fails_closed_on_drift():
    fixture = destination_schema_fixture()
    tables = {item["name"]: item for item in fixture["tables"]}
    agents = tables["gc_agents"]
    agents["columns"] = [item for item in agents["columns"] if item["name"] != "token_hash"]
    next(item for item in agents["columns"] if item["name"] == "lifecycle_cycle")["nullable"] = True
    agents["unique_constraints"] = []
    agents["foreign_keys"] = []
    agents["security"]["rls_enabled"] = False
    agents["security"]["browser_role_privileges"] = True
    agents["enum_checks"]["lifecycle_state"] = ["INITIALIZING", "WORKING"]
    agents["text_checks"]["role"] = {"min": 1, "max": 60}
    agents["columns"].append({"name": "unexpected_column", "type": "text", "nullable": True})
    tasks = tables["gc_tasks"]
    tasks["unique_indexes"] = []
    tables["gc_audit_events"]["unique_indexes"] = []
    fixture["tables"].append({
        "name": "unreviewed_destination_table",
        "columns": [], "unique_constraints": [], "unique_indexes": [],
        "foreign_keys": [], "enum_checks": {}, "range_checks": {},
    })
    result = destination_schema_reconciliation(fixture)
    assert result["status"] == "BLOCKED"
    assert {"table": "gc_agents", "column": "token_hash"} in result["missing_columns"]
    assert {"table": "gc_agents", "column": "lifecycle_cycle", "reason": "TYPE_OR_NULLABILITY_MISMATCH"} in result["column_mismatches"]
    assert {"table": "gc_agents", "columns": ["machine_id"]} in result["missing_unique_constraints"]
    assert any(item["table"] == "gc_agents" for item in result["missing_foreign_keys"])
    assert { "table": "gc_agents", "setting": "rls_enabled" } in result["security_mismatches"]
    assert { "table": "gc_agents", "setting": "browser_role_privileges" } in result["security_mismatches"]
    assert any(item["table"] == "gc_agents" for item in result["missing_enum_checks"])
    assert any(item["table"] == "gc_agents" for item in result["missing_text_checks"])
    assert any(item["table"] == "gc_tasks" for item in result["missing_unique_indexes"])
    assert any(item["table"] == "gc_audit_events" for item in result["missing_unique_indexes"])
    assert {"table": "gc_agents", "column": "unexpected_column"} in result["unknown_columns"]
    assert result["unknown_tables"] == ["unreviewed_destination_table"]


def test_destination_schema_fingerprint_includes_constraints():
    fixture = destination_schema_fixture()
    first = destination_schema_reconciliation(fixture)
    changed = copy.deepcopy(fixture)
    changed_table = next(item for item in changed["tables"] if item["name"] == "gc_agents")
    changed_table["foreign_keys"] = []
    second = destination_schema_reconciliation(changed)
    assert first["schema_fingerprint_sha256"] != second["schema_fingerprint_sha256"]


def test_synthetic_destination_reconciliation_is_deterministic_and_payload_free():
    first = reconcile_synthetic_destination()
    second = reconcile_synthetic_destination()
    assert first["status"] == "READY"
    assert first["mode"] == "SYNTHETIC_DESTINATION_RECONCILIATION_ONLY"
    assert first["live_source_rows_read"] == 0
    assert first["destination_contacted"] is False
    assert first["writes_performed"] is False
    assert first["row_payloads_emitted"] is False
    assert first["source_planned_counts"] == first["destination_fixture_counts"]
    assert first["canonical_checksums_sha256"] == second["canonical_checksums_sha256"]
    assert all(len(value) == 64 for group in first["canonical_checksums_sha256"].values() for value in group.values())
    assert "gca_synthetic_agent_001" not in str(first)
    assert "synthetic-only-never-export" not in str(first)


def test_synthetic_destination_reconciliation_blocks_duplicates_orphans_credentials_and_leases():
    fixture = synthetic_destination_fixtures()
    tables = fixture["tables"]
    tables["gc_divisions"].append(copy.deepcopy(tables["gc_divisions"][0]))
    tables["gc_agents"][0]["division_id"] = "orphan-division"
    tables["gc_agents"][0]["token_hash"] = "synthetic-secret-hash"
    tables["gc_tasks"][0]["task_key"] = ""
    tables["gc_tasks"][0]["division_id"] = "orphan-division"
    tables["gc_tasks"][0]["lease_token_hash"] = "synthetic-lease-hash"
    result = reconcile_synthetic_destination(destination_fixtures=fixture)
    assert result["status"] == "BLOCKED"
    assert result["destination_idempotency"]["divisions"]["slug"]["duplicate_key_rows"] == 1
    assert result["destination_idempotency"]["tasks"]["task_key"]["missing_key_rows"] == 1
    assert result["orphan_foreign_key_rows"]["agent_division"] == 1
    assert result["orphan_foreign_key_rows"]["task_division"] == 1
    assert result["credential_hash_rows"] == 1
    assert result["active_lease_rows"] == 1
    assert "synthetic-secret-hash" not in str(result)
    assert "synthetic-lease-hash" not in str(result)


def test_synthetic_destination_reconciliation_rejects_unmarked_destination_rows():
    with pytest.raises(ValueError, match="synthetic fixtures only"):
        reconcile_synthetic_destination(destination_fixtures={
            "mode": "LIVE_DATABASE_ROWS",
            "tables": synthetic_destination_fixtures()["tables"],
        })


def test_manifest_includes_synthetic_parity_and_never_claims_migration_ready():
    result = build_manifest(inventory([]))
    assert result["migration_ready"] is False
    assert result["synthetic_destination_reconciliation"]["status"] == "READY"
    assert result["destination_schema_reconciliation"]["status"] == "NOT_RUN"
    assert result["destination_schema_reconciliation"]["destination_contacted"] is False
    checked = build_manifest(inventory([]), destination_schema=destination_schema_fixture())
    assert checked["destination_schema_reconciliation"]["status"] == "READY"
    assert checked["migration_ready"] is False

