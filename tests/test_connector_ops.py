import pytest

from app.connector_ops import ConnectorOps, _safe_text


def test_catalog_seeds_connectors_and_routines_without_fake_health():
    ops = ConnectorOps(":memory:")
    connectors = ops.connectors()
    routines = ops.routines()
    assert len(connectors) >= 60
    assert len(routines) >= 8
    github = next(item for item in connectors if item["connector_id"] == "github")
    assert github["connection_state"] == "verified"
    assert github["health_state"] == "unknown"
    unverified = next(item for item in connectors if item["connector_id"] == "gmail")
    assert unverified["connection_state"] == "unverified"


def test_github_repository_inventory_routine_is_single_provider_read_only():
    ops = ConnectorOps(":memory:")
    routine = next(
        item for item in ops.routines()
        if item["routine_id"] == "github_repository_inventory_15m"
    )
    assert routine["enabled"] is True
    assert routine["mode"] == "read_only"
    assert routine["connector_ids"] == ["github"]
    assert "Never write" in routine["instructions"]


def test_health_check_is_audited_and_secrets_are_redacted():
    ops = ConnectorOps(":memory:")
    result = ops.record_health("github", "healthy", "run=abc api_key=secret123", "owner:test")
    assert result["health_state"] == "healthy"
    assert result["updated_at"].endswith("Z")
    assert result["updated_at"] != "owner:test"
    assert "secret123" not in result["evidence_ref"]
    events = ops.events()
    assert events[0]["event_type"] == "connector_health_recorded"
    assert "secret123" not in events[0]["detail"]


def test_routine_runs_are_idempotent_and_completion_is_one_way():
    ops = ConnectorOps(":memory:")
    first = ops.create_run("infra_health_15m", "infra-run-0001", "owner:test")
    duplicate = ops.create_run("infra_health_15m", "infra-run-0001", "owner:test")
    assert first["run_id"] == duplicate["run_id"]
    assert first["status"] == "planned"
    completed = ops.complete_run(first["run_id"], "succeeded", "All checks passed", ["ci://run/123"], "owner:operator")
    assert completed["status"] == "succeeded"
    assert ops.events()[0]["actor"] == "owner:operator"
    with pytest.raises(LookupError):
        ops.complete_run(first["run_id"], "failed", "late conflicting result", [])
    routine = next(x for x in ops.routines() if x["routine_id"] == "infra_health_15m")
    assert routine["last_run_at"] == completed["completed_at"]


def test_run_requires_existing_enabled_routine_and_bounded_idempotency_key():
    ops = ConnectorOps(":memory:")
    with pytest.raises(LookupError):
        ops.create_run("missing", "routine-run-123", "owner:test")
    with pytest.raises(ValueError):
        ops.create_run("infra_health_15m", "x", "owner:test")


def test_due_routines_are_initially_due():
    ops = ConnectorOps(":memory:")
    due = {item["routine_id"] for item in ops.due_routines()}
    assert "infra_health_15m" in due
    assert "security_daily" in due


def test_safe_text_redacts_common_secret_shapes():
    cleaned = _safe_text("Authorization: Bearer abc123 api_key=xyz password:hello")
    assert "abc123" not in cleaned
    assert "xyz" not in cleaned
    assert "hello" not in cleaned



def test_sensitive_actions_require_recorded_owner_approval():
    ops = ConnectorOps(":memory:")
    pending = ops.request_approval("publish", "metricool:tiktok", "Publish approved campaign draft", "owner:test")
    assert pending["status"] == "pending"
    approved = ops.decide_approval(pending["approval_id"], "approved", "owner:test", "Reviewed content")
    assert approved["status"] == "approved"
    with pytest.raises(LookupError):
        ops.decide_approval(pending["approval_id"], "rejected", "owner:test", "conflict")
    assert [event["event_type"] for event in ops.events()][:2] == [
        "approval_approved", "approval_requested"
    ]


def test_idempotency_key_cannot_cross_routines():
    ops = ConnectorOps(":memory:")
    ops.create_run("infra_health_15m", "same-global-key-0001", "owner:test")
    with pytest.raises(ValueError):
        ops.create_run("connector_health_60m", "same-global-key-0001", "owner:test")
