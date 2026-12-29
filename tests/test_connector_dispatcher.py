import pytest

from app.connector_dispatcher import ConnectorDispatchBlocked, validate_connector_task


def fixture():
    agent = {
        "machine_id": "agent-operator-001",
        "division_slug": "operations",
        "role": "operator",
        "status": "PROVISIONED",
    }
    task = {
        "task_id": 7,
        "task_type": "connector_routine",
        "division": "operations",
        "lease_token": "x" * 32,
        "lease_expires_at": 2000,
        "payload": {"routine_id": "infra_health_15m", "idempotency_key": "infra-run-0001"},
    }
    routine = {
        "routine_id": "infra_health_15m",
        "enabled": True,
        "mode": "read_only",
        "connector_ids": ["github", "render"],
    }
    return agent, task, [routine]


def validate(agent, task, routines, adapters=None, *, paused=False, owner_authorized=True):
    return validate_connector_task(
        agent, task, routines, adapters or {},
        paused=paused, owner_authorized=owner_authorized,
        lease_validator=lambda _agent, _task_id, _lease: True, now_epoch=1000,
    )


def test_preflight_returns_minimal_read_only_plan_without_provider_calls():
    agent, task, routines = fixture()
    plan = validate(agent, task, routines, {
        "github": {"health_read"}, "render": {"inventory_read"},
    })
    assert plan["execution_mode"] == "read_only"
    assert plan["provider_calls_executed"] is False
    assert plan["connector_capabilities"] == {
        "github": "health_read", "render": "inventory_read",
    }
    assert "lease_token" not in plan


@pytest.mark.parametrize("kwargs,reason", [
    ({"paused": True}, "global_pause_enabled"),
    ({"owner_authorized": False}, "owner_authorization_missing"),
])
def test_pause_and_owner_authorization_fail_closed(kwargs, reason):
    agent, task, routines = fixture()
    with pytest.raises(ConnectorDispatchBlocked, match=reason):
        validate(agent, task, routines, **kwargs)


def test_queue_rejects_a_lease_not_confirmed_by_the_runtime():
    agent, task, routines = fixture()
    with pytest.raises(ConnectorDispatchBlocked, match="queue_lease_not_valid"):
        validate_connector_task(
            agent, task, routines,
            {"github": {"health_read"}, "render": {"health_read"}},
            paused=False, owner_authorized=True,
            lease_validator=lambda _agent, _task_id, _lease: False,
            now_epoch=1000,
        )


def test_non_operator_or_unprovisioned_worker_is_rejected():
    agent, task, routines = fixture()
    agent["role"] = "researcher"
    with pytest.raises(ConnectorDispatchBlocked, match="worker_identity_not_authorized"):
        validate(agent, task, routines)


def test_wrong_division_and_expired_lease_are_rejected():
    agent, task, routines = fixture()
    task["division"] = "sales"
    with pytest.raises(ConnectorDispatchBlocked, match="division_mismatch"):
        validate(agent, task, routines)
    task["division"] = "operations"
    task["lease_expires_at"] = 999
    with pytest.raises(ConnectorDispatchBlocked, match="lease_expired_or_invalid"):
        validate(agent, task, routines)


def test_unallowlisted_or_non_read_only_routine_is_rejected():
    agent, task, routines = fixture()
    task["payload"]["routine_id"] = "finance_daily"
    with pytest.raises(ConnectorDispatchBlocked, match="routine_not_allowlisted"):
        validate(agent, task, routines)
    task["payload"]["routine_id"] = "infra_health_15m"
    routines[0]["mode"] = "draft_only"
    with pytest.raises(ConnectorDispatchBlocked, match="routine_mode_not_read_only"):
        validate(agent, task, routines, {
            "github": {"health_read"}, "render": {"health_read"},
        })


def test_missing_adapter_for_any_connector_blocks_entire_plan():
    agent, task, routines = fixture()
    with pytest.raises(ConnectorDispatchBlocked, match="read_only_adapter_unavailable:render"):
        validate(agent, task, routines, {"github": {"health_read"}})


def test_extra_payload_fields_are_rejected_to_prevent_hidden_commands():
    agent, task, routines = fixture()
    task["payload"]["url"] = "https://example.invalid"
    with pytest.raises(ConnectorDispatchBlocked, match="task_payload_not_minimal"):
        validate(agent, task, routines, {
            "github": {"health_read"}, "render": {"health_read"},
        })


def test_preflight_uses_real_agent_runtime_lease_validation(tmp_path):
    from app.agent_runtime import AgentRuntime
    from app.federation import FederationRegistry

    db = str(tmp_path / "dispatch.db")
    federation = FederationRegistry(db)
    federation.create_division("operations", "Operations", "")
    created = federation.create_agent("operations", "operator")
    runtime = AgentRuntime(db)
    agent = runtime.authenticate(created["agent_token"])
    runtime.enqueue(
        "connector-task-01", "operations", "operator", "connector_routine",
        {"routine_id": "infra_health_15m", "idempotency_key": "infra-run-0002"},
    )
    task = runtime.claim(agent)
    assert task is not None
    plan = validate_connector_task(
        agent, task, [{
            "routine_id": "infra_health_15m", "enabled": True,
            "mode": "read_only", "connector_ids": ["github", "render"],
        }],
        {"github": {"health_read"}, "render": {"inventory_read"}},
        paused=False, owner_authorized=True,
        lease_validator=runtime.validate_lease,
    )
    assert plan["task_id"] == task["task_id"]
    assert plan["provider_calls_executed"] is False


def test_github_repository_inventory_preflight_requires_only_inventory_read():
    agent, task, _ = fixture()
    task["payload"]["routine_id"] = "github_repository_inventory_15m"
    routines = [{
        "routine_id": "github_repository_inventory_15m",
        "enabled": True,
        "mode": "read_only",
        "connector_ids": ["github"],
    }]
    plan = validate(agent, task, routines, {"github": {"inventory_read"}})
    assert plan["connector_capabilities"] == {"github": "inventory_read"}
    assert plan["provider_calls_executed"] is False


def test_github_repository_inventory_preflight_fails_without_adapter():
    agent, task, _ = fixture()
    task["payload"]["routine_id"] = "github_repository_inventory_15m"
    routines = [{
        "routine_id": "github_repository_inventory_15m",
        "enabled": True,
        "mode": "read_only",
        "connector_ids": ["github"],
    }]
    with pytest.raises(ConnectorDispatchBlocked, match="read_only_adapter_unavailable:github"):
        validate(agent, task, routines)
