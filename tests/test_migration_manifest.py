import pytest

from scripts.migration_manifest import build_manifest, idempotency_report, validate_synthetic_fixtures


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
