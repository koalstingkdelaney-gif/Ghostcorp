from scripts.migration_manifest import build_manifest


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


def test_manifest_rejects_inventory_without_read_only_markers():
    unsafe = inventory([])
    unsafe["writes_performed"] = True
    try:
        build_manifest(unsafe)
    except ValueError as exc:
        assert "safety markers" in str(exc)
    else:
        raise AssertionError("unsafe inventory must be rejected")


def test_manifest_rejects_invalid_counts_and_duplicate_tables():
    for tables in (
        [{"name": "divisions", "row_count": -1}],
        [{"name": "divisions", "row_count": 1}, {"name": "divisions", "row_count": 1}],
    ):
        try:
            build_manifest(inventory(tables))
        except ValueError:
            pass
        else:
            raise AssertionError("invalid inventory must be rejected")
