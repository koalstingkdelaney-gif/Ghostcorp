from fastapi import FastAPI, Header, HTTPException
from fastapi.testclient import TestClient

from app.agent_lifecycle import AgentLifecycle
from app.agent_runtime import AgentRuntime
from app.agent_worker_api import build_agent_worker_router
from app.federation import FederationRegistry


def _client(tmp_path):
    db = str(tmp_path / "worker-api.db")
    registry = FederationRegistry(db)
    registry.create_division("research-lab", "Research Lab", "")
    registry.create_division("build-lab", "Build Lab", "")
    provisioned = registry.create_agent("research-lab", "researcher")
    other = registry.create_agent("build-lab", "builder")
    runtime = AgentRuntime(db)
    lifecycle = AgentLifecycle(db)
    identity = runtime.authenticate(provisioned["agent_token"])
    lifecycle.register(identity["machine_id"])
    lifecycle.transition(identity["machine_id"], "WORKING", goal="API contract test")

    state = {"paused": False}

    def require_agent(authorization: str = Header(default="")):
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise HTTPException(401, "machine bearer token required")
        agent = runtime.authenticate(token)
        if not agent:
            raise HTTPException(403, "invalid or inactive machine identity")
        return agent

    def guard_mutation():
        if state["paused"]:
            raise HTTPException(503, "agency is paused")

    app = FastAPI()
    app.include_router(build_agent_worker_router(runtime, require_agent, guard_mutation))
    return TestClient(app), runtime, identity, provisioned["agent_token"], other["agent_token"], state


def test_worker_lease_renewal_requires_machine_auth_and_live_token(tmp_path):
    client, runtime, identity, token, _, _ = _client(tmp_path)
    runtime.enqueue("api-renew", "research-lab", "researcher", "research", {})
    task = runtime.claim(identity)

    assert client.post(f"/api/runtime/tasks/{task['task_id']}/renew",
                       json={"lease_token": task["lease_token"]}).status_code == 401
    response = client.post(
        f"/api/runtime/tasks/{task['task_id']}/renew",
        headers={"Authorization": f"Bearer {token}"},
        json={"lease_token": task["lease_token"], "lease_seconds": 600},
    )
    assert response.status_code == 200
    assert response.json()["outcome"] == "renewed"
    assert response.json()["lease_expires_at"] > task["lease_expires_at"]

    wrong = client.post(
        f"/api/runtime/tasks/{task['task_id']}/renew",
        headers={"Authorization": f"Bearer {token}"},
        json={"lease_token": "x" * 43},
    )
    assert wrong.status_code == 409


def test_worker_failure_endpoint_releases_only_owned_lease(tmp_path):
    client, runtime, identity, token, other_token, _ = _client(tmp_path)
    runtime.enqueue("api-fail", "research-lab", "researcher", "research", {})
    task = runtime.claim(identity)

    wrong_agent = client.post(
        f"/api/runtime/tasks/{task['task_id']}/fail",
        headers={"Authorization": f"Bearer {other_token}"},
        json={"lease_token": task["lease_token"], "error": "not my task"},
    )
    assert wrong_agent.status_code == 409

    failed = client.post(
        f"/api/runtime/tasks/{task['task_id']}/fail",
        headers={"Authorization": f"Bearer {token}"},
        json={"lease_token": task["lease_token"], "error": "temporary provider error"},
    )
    assert failed.status_code == 200
    assert failed.json()["outcome"] == "queued"


def test_worker_failure_can_release_lease_during_global_pause(tmp_path):
    client, runtime, identity, token, _, state = _client(tmp_path)
    runtime.enqueue("api-pause", "research-lab", "researcher", "research", {})
    task = runtime.claim(identity)
    state["paused"] = True

    renewal = client.post(
        f"/api/runtime/tasks/{task['task_id']}/renew",
        headers={"Authorization": f"Bearer {token}"},
        json={"lease_token": task["lease_token"]},
    )
    assert renewal.status_code == 503

    failure = client.post(
        f"/api/runtime/tasks/{task['task_id']}/fail",
        headers={"Authorization": f"Bearer {token}"},
        json={"lease_token": task["lease_token"], "error": "worker stopping"},
    )
    assert failure.status_code == 200
    assert failure.json()["outcome"] == "queued"



def test_lease_endpoints_reject_unknown_fields(tmp_path):
    client, runtime, identity, token, _, _ = _client(tmp_path)
    runtime.enqueue("api-strict-renew", "research-lab", "researcher", "research", {})
    task = runtime.claim(identity)
    headers = {"Authorization": f"Bearer {token}"}

    renewal = client.post(
        f"/api/runtime/tasks/{task['task_id']}/renew",
        headers=headers,
        json={"lease_token": task["lease_token"], "unexpected": "ignored?"},
    )
    assert renewal.status_code == 422

    failure = client.post(
        f"/api/runtime/tasks/{task['task_id']}/fail",
        headers=headers,
        json={"lease_token": task["lease_token"], "error": "stop",
              "unexpected": "ignored?"},
    )
    assert failure.status_code == 422


def test_machine_claim_and_complete_endpoints_enforce_auth_and_lease(tmp_path):
    client, runtime, identity, token, other_token, _ = _client(tmp_path)
    runtime.enqueue("worker-claim-complete", "research-lab", "researcher",
                    "research_summary", {"prompt": "summarize public standards"})
    unauthenticated = client.post("/api/runtime/tasks/claim", json={})
    assert unauthenticated.status_code == 401

    headers = {"Authorization": f"Bearer {token}"}
    claimed = client.post("/api/runtime/tasks/claim", headers=headers,
                          json={"lease_seconds": 120})
    assert claimed.status_code == 200
    task = claimed.json()
    assert task["task_key"] == "worker-claim-complete"
    assert len(task["lease_token"]) >= 32

    wrong_owner = client.post(
        f"/api/runtime/tasks/{task['task_id']}/complete",
        headers={"Authorization": f"Bearer {other_token}"},
        json={"lease_token": task["lease_token"], "result": {"summary": "wrong division"}},
    )
    assert wrong_owner.status_code == 409

    completed = client.post(
        f"/api/runtime/tasks/{task['task_id']}/complete",
        headers=headers,
        json={"lease_token": task["lease_token"], "result": {"summary": "fixture"}},
    )
    assert completed.status_code == 200
    assert completed.json()["outcome"] == "completed"

    replay = client.post(
        f"/api/runtime/tasks/{task['task_id']}/complete",
        headers=headers,
        json={"lease_token": task["lease_token"], "result": {"summary": "replay"}},
    )
    assert replay.status_code == 409


def test_claim_requires_working_lifecycle_and_strict_schema(tmp_path):
    client, runtime, identity, token, _, _ = _client(tmp_path)
    runtime.enqueue("worker-lifecycle-gate", "research-lab", "researcher", "research", {})
    headers = {"Authorization": f"Bearer {token}"}
    strict = client.post("/api/runtime/tasks/claim", headers=headers,
                         json={"lease_seconds": 120, "unexpected": True})
    assert strict.status_code == 422

    lifecycle = AgentLifecycle(str(tmp_path / "worker-api.db"))
    lifecycle.transition(identity["machine_id"], "PAUSED", reason="test pause")
    blocked = client.post("/api/runtime/tasks/claim", headers=headers, json={})
    assert blocked.status_code == 200
    assert blocked.json()["outcome"] == "no_matching_task"
    assert runtime.tasks()[0]["status"] == "queued"


def test_claim_task_type_filter_does_not_consume_other_work(tmp_path):
    client, runtime, identity, token, _, _ = _client(tmp_path)
    runtime.enqueue("claim-research", "research-lab", "researcher", "research_summary", {})
    runtime.enqueue("claim-health", "research-lab", "researcher", "worker_health_check", {})
    headers = {"Authorization": f"Bearer {token}"}

    health = client.post(
        "/api/runtime/tasks/claim",
        headers=headers,
        json={"lease_seconds": 120, "task_type": "worker_health_check"},
    )
    assert health.status_code == 200
    assert health.json()["task_type"] == "worker_health_check"

    research = client.post(
        "/api/runtime/tasks/claim",
        headers=headers,
        json={"lease_seconds": 120},
    )
    assert research.status_code == 200
    assert research.json()["task_type"] == "research_summary"

    invalid = client.post(
        "/api/runtime/tasks/claim",
        headers=headers,
        json={"lease_seconds": 120, "task_type": "Not A Slug"},
    )
    assert invalid.status_code == 422


def test_worker_release_returns_live_owned_lease_without_consuming_attempt(tmp_path):
    client, runtime, identity, token, other_token, _ = _client(tmp_path)
    runtime.enqueue("api-release", "research-lab", "researcher", "research", {})
    task = runtime.claim(identity)
    assert task["attempt"] == 1

    headers = {"Authorization": f"Bearer {token}"}
    wrong_owner = client.post(
        f"/api/runtime/tasks/{task['task_id']}/release",
        headers={"Authorization": f"Bearer {other_token}"},
        json={"lease_token": task["lease_token"], "reason": "wrong machine"},
    )
    assert wrong_owner.status_code == 409

    released = client.post(
        f"/api/runtime/tasks/{task['task_id']}/release",
        headers=headers,
        json={"lease_token": task["lease_token"], "reason": "service stopping"},
    )
    assert released.status_code == 200
    assert released.json()["outcome"] == "released"
    row = runtime.tasks()[0]
    assert row["status"] == "queued"
    assert row["attempt_count"] == 0
    assert row["last_error"] == "service stopping"

    reclaimed = runtime.claim(identity)
    assert reclaimed["task_id"] == task["task_id"]
    assert reclaimed["attempt"] == 1


def test_worker_release_requires_valid_live_lease_and_strict_schema(tmp_path):
    client, runtime, identity, token, _, _ = _client(tmp_path)
    runtime.enqueue("api-release-invalid", "research-lab", "researcher", "research", {})
    task = runtime.claim(identity)
    headers = {"Authorization": f"Bearer {token}"}

    invalid = client.post(
        f"/api/runtime/tasks/{task['task_id']}/release",
        headers=headers,
        json={"lease_token": "x" * 43, "reason": "invalid token"},
    )
    assert invalid.status_code == 409

    strict = client.post(
        f"/api/runtime/tasks/{task['task_id']}/release",
        headers=headers,
        json={"lease_token": task["lease_token"], "unexpected": True},
    )
    assert strict.status_code == 422

    assert runtime.tasks()[0]["status"] == "claimed"


def test_worker_release_is_allowed_during_global_pause(tmp_path):
    client, runtime, identity, token, _, state = _client(tmp_path)
    runtime.enqueue("api-release-pause", "research-lab", "researcher", "research", {})
    task = runtime.claim(identity)
    state["paused"] = True

    released = client.post(
        f"/api/runtime/tasks/{task['task_id']}/release",
        headers={"Authorization": f"Bearer {token}"},
        json={"lease_token": task["lease_token"], "reason": "shutdown during pause"},
    )
    assert released.status_code == 200
    assert runtime.tasks()[0]["status"] == "queued"
    assert runtime.tasks()[0]["attempt_count"] == 0


def test_worker_release_rejects_expired_lease(tmp_path):
    client, runtime, identity, token, _, _ = _client(tmp_path)
    runtime.enqueue("api-release-expired", "research-lab", "researcher", "research", {})
    task = runtime.claim(identity)
    runtime.conn.execute(
        "UPDATE agent_tasks SET lease_until=0 WHERE id=?",
        (task["task_id"],),
    )
    runtime.conn.commit()

    response = client.post(
        f"/api/runtime/tasks/{task['task_id']}/release",
        headers={"Authorization": f"Bearer {token}"},
        json={"lease_token": task["lease_token"], "reason": "late shutdown"},
    )
    assert response.status_code == 409
    assert runtime.tasks()[0]["status"] == "claimed"
