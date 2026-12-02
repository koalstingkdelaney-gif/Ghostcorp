import json

from app.supabase_manifest import build_synthetic_manifest


def test_synthetic_manifest_is_zero_write_and_never_touches_live_sources():
    result = build_synthetic_manifest()
    assert result["status"] == "SYNTHETIC_DRY_RUN_COMPLETE"
    assert result["synthetic_fixtures_only"] is True
    assert result["live_database_accessed"] is False
    assert result["destination_contacted"] is False
    assert result["writes_performed"] is False
    assert result["row_values_exported"] is False
    assert result["migration_ready"] is False


def test_synthetic_manifest_counts_valid_rows_and_quarantines_invalid_fixtures():
    result = build_synthetic_manifest()
    assert result["accepted_counts"] == {
        "divisions": 1,
        "agents": 1,
        "tasks": 2,
        "audit_events": 1,
    }
    assert result["accepted_total"] == 5
    assert result["quarantined_counts"] == {
        "invalid_status_or_division": 1,
        "missing_foreign_key": 1,
        "invalid_json": 1,
        "payload_size_violation": 1,
    }
    assert result["quarantined_total"] == 4


def test_synthetic_manifest_checksums_are_deterministic_and_well_formed():
    first = build_synthetic_manifest()
    second = build_synthetic_manifest()
    assert first["canonical_sha256"] == second["canonical_sha256"]
    assert set(first["canonical_sha256"]) == {
        "divisions", "agents", "tasks", "audit_events"
    }
    assert all(len(value) == 64 for value in first["canonical_sha256"].values())


def test_synthetic_manifest_does_not_emit_fixture_payloads_or_credentials():
    rendered = json.dumps(build_synthetic_manifest())
    for forbidden in (
        "SYNTHETIC_TOKEN_HASH_MUST_NOT_BE_EXPORTED",
        "SYNTHETIC_LEASE_HASH",
        "Requeue synthetic work",
        "Synthetic fixture only",
        "gca_synthetic_0001",
    ):
        assert forbidden not in rendered
