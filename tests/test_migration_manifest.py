import pytest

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
    [{"name": "bad\\nname", "row_count": 1}],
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
