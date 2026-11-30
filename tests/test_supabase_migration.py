import pytest

from app.supabase_migration import (
    MigrationMappingError,
    plan_agent,
    plan_audit_event,
    plan_division,
    plan_task,
)


def test_division_preserves_purpose_and_fails_safe_for_provisioned():
    mapped = plan_division({
        "id": 4, "slug": "research-lab", "display_name": "Research",
        "purpose": "Build and validate", "status": "PROVISIONED",
        "created_at": "2026-01-01T00:00:00Z",
    })
    assert mapped["status"] == "paused"
    assert mapped["source_status"] == "PROVISIONED"
    assert mapped["purpose"] == "Build and validate"


def test_division_rejects_unknown_status_instead_of_guessing():
    with pytest.raises(MigrationMappingError, match="unmapped"):
        plan_division({
            "slug": "research-lab", "display_name": "Research",
            "purpose": "", "status": "MYSTERY",
        })


def test_agent_maps_lifecycle_but_never_exports_token_hash():
    mapped = plan_agent(
        {
            "machine_id": "gca_123456789012345678901234",
            "division_slug": "research-lab", "role": "researcher",
            "status": "PROVISIONED", "token_hash": "do-not-copy",
        },
        {
            "mode": "DREAMING", "cycle": 7,
            "current_goal": "Explore", "sleep_reason": "scheduled",
        },
    )
    assert mapped["lifecycle_state"] == "DREAMING"
    assert mapped["lifecycle_cycle"] == 7
    assert mapped["status"] == "provisioned"
    assert "token_hash" not in mapped


def test_agent_rejects_invalid_lifecycle_mode():
    with pytest.raises(MigrationMappingError, match="lifecycle"):
        plan_agent(
            {"machine_id": "gca_123", "division_slug": "research-lab",
             "role": "tester", "status": "PROVISIONED"},
            {"mode": "UNKNOWN"},
        )


def test_task_queued_maps_to_pending_and_keeps_source_status():
    mapped = plan_task({
        "id": 22, "task_key": "research-001", "division_slug": "research-lab",
        "required_role": "researcher", "task_type": "research",
        "payload": '{"query":"public docs"}', "status": "queued",
        "attempt_count": 0, "max_attempts": 5,
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    })
    assert mapped["status"] == "pending"
    assert mapped["source_status"] == "queued"
    assert mapped["source_task_id"] == 22
    assert mapped["required_role"] == "researcher"
    assert mapped["lease_token_hash"] is None
    assert mapped["assigned_agent_id"] is None


def test_claimed_task_requires_policy_and_requeue_clears_lease():
    row = {
        "id": 23, "task_key": "research-002", "division_slug": "research-lab",
        "task_type": "research", "payload": "{}", "status": "claimed",
        "claimed_by": "gca_123", "lease_token_hash": "secret-hash",
        "lease_until": 9999999999, "attempt_count": 1, "max_attempts": 5,
    }
    with pytest.raises(MigrationMappingError, match="claimed_policy"):
        plan_task(row)
    mapped = plan_task(row, claimed_policy="requeue")
    assert mapped["status"] == "pending"
    assert mapped["lease_token_hash"] is None
    assert mapped["lease_expires_at"] is None
    assert mapped["assigned_agent_id"] is None


def test_claimed_task_can_be_quarantined_without_destination_row():
    mapped = plan_task({
        "task_key": "research-003", "division_slug": "research-lab",
        "task_type": "research", "payload": "{}", "status": "claimed",
    }, claimed_policy="quarantine")
    assert mapped == {"action": "quarantine", "source_status": "claimed"}


def test_task_rejects_invalid_or_oversized_payload():
    base = {
        "task_key": "research-004", "division_slug": "research-lab",
        "task_type": "research", "status": "queued",
    }
    with pytest.raises(MigrationMappingError, match="valid JSON"):
        plan_task({**base, "payload": "{bad"})
    with pytest.raises(MigrationMappingError, match="64 KiB"):
        plan_task({**base, "payload": {"data": "x" * 70000}})


def test_audit_mapping_redacts_email_bearer_and_secret_values():
    mapped = plan_audit_event({
        "id": 9, "at": "2026-01-01T00:00:00Z",
        "actor": "legacy-worker", "action": "import",
        "detail": "contact alice@example.com Bearer abc.def token=topsecret",
    })
    detail = mapped["details"]["source_detail"]
    assert "[REDACTED_EMAIL]" in detail
    assert "Bearer [REDACTED]" in detail
    assert "token=[REDACTED]" in detail
    assert "alice@example.com" not in detail
    assert "topsecret" not in detail
    assert mapped["source_event_key"] == "sqlite.audit_log:9"
    assert mapped["actor_type"] == "system"


def test_task_payload_and_result_redact_sensitive_fields_recursively():
    mapped = plan_task({
        "task_key": "research-005", "division_slug": "research-lab",
        "task_type": "research", "status": "queued",
        "payload": {
            "email": "person@example.com",
            "nested": {"api_key": "secret-value", "note": "Bearer abc.def"},
            "public_query": "Find public documentation",
        },
        "result": {"contact": "private person", "summary": "Public result"},
        "last_error": "password=hunter2",
    })
    assert mapped["payload"]["email"] == "[REDACTED]"
    assert mapped["payload"]["nested"]["api_key"] == "[REDACTED]"
    assert mapped["payload"]["nested"]["note"] == "Bearer [REDACTED]"
    assert mapped["payload"]["public_query"] == "Find public documentation"
    assert mapped["result"]["contact"] == "[REDACTED]"
    assert mapped["last_error"] == "password=[REDACTED]"
    assert "person@example.com" not in str(mapped)
    assert "secret-value" not in str(mapped)
    assert "hunter2" not in str(mapped)
