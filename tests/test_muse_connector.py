import json

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.agent_runtime import AgentRuntime
from app.federation import FederationRegistry
from app.muse_connector import create_muse_connector_router


class LogSink:
    def __init__(self):
        self.events = []

    def log(self, *args):
        self.events.append(args)


@pytest.fixture
def bridge(monkeypatch):
    monkeypatch.setenv("MUSE_CONNECTOR_TOKEN", "m" * 40)
    monkeypatch.delenv("MUSE_CONNECTOR_WRITE_ENABLED", raising=False)
    db_path = ":memory:"
    runtime = AgentRuntime(db_path)
    federation = FederationRegistry(db_path)
    federation.create_division("research-lab", "Research Lab", "Internal research")
    logs = LogSink()

    def guard_mutation():
        return None

    app = FastAPI()
    app.include_router(create_muse_connector_router(
        runtime, federation, guard_mutation, logs, lambda: False
    ))
    client = TestClient(app)
    yield client, runtime, federation, logs
    runtime.conn.close()
    federation.conn.close()


def headers():
    return {"X-Muse-Connector-Key": "m" * 40}


def test_openapi_manifest_is_public_and_describes_limited_connector(bridge):
    client, *_ = bridge
    response = client.get("/api/muse/openapi.json")
    assert response.status_code == 200
    spec = response.json()
    assert "/api/muse/v1/status" in spec["paths"]
    assert "/api/muse/v1/tasks" in spec["paths"]
    assert spec["components"]["securitySchemes"]["MuseConnectorKey"]["name"] == "X-Muse-Connector-Key"


def test_connector_requires_dedicated_key(bridge):
    client, *_ = bridge
    assert client.get("/api/muse/v1/status").status_code == 401
    assert client.get("/api/muse/v1/status", headers={
        "X-Muse-Connector-Key": "wrong"
    }).status_code == 401


def test_status_and_divisions_return_only_connector_safe_data(bridge):
    client, *_ = bridge
    status = client.get("/api/muse/v1/status", headers=headers())
    assert status.status_code == 200
    assert status.json()["connector"] == "ghostcorp-muse-bridge"
    assert status.json()["write_enabled"] is False
    divisions = client.get("/api/muse/v1/divisions", headers=headers())
    assert divisions.status_code == 200
    assert divisions.json()["items"] == [{
        "slug": "research-lab",
        "display_name": "Research Lab",
        "purpose": "Internal research",
        "status": "PROVISIONED",
    }]


def test_task_creation_is_disabled_by_default(bridge):
    client, runtime, *_ = bridge
    response = client.post("/api/muse/v1/tasks", headers=headers(), json={
        "division_slug": "research-lab",
        "prompt": "Research public information about a customer problem and summarize findings."
    })
    assert response.status_code == 403
    assert runtime.status()["tasks_total"] == 0


def test_enabled_task_creation_queues_only_bounded_internal_research(bridge, monkeypatch):
    client, runtime, _, logs = bridge
    monkeypatch.setenv("MUSE_CONNECTOR_WRITE_ENABLED", "true")
    response = client.post("/api/muse/v1/tasks", headers=headers(), json={
        "division_slug": "research-lab",
        "role": "analyst",
        "prompt": "Research public information about a customer problem and summarize findings."
    })
    assert response.status_code == 202
    result = response.json()
    assert result["outcome"] == "queued"
    assert result["external_tools"] is False
    row = runtime.conn.execute(
        "SELECT task_type,required_role,payload FROM agent_tasks WHERE task_key=?",
        (result["task_key"],),
    ).fetchone()
    payload = json.loads(row["payload"])
    assert row["task_type"] == "research_summary"
    assert row["required_role"] == "analyst"
    assert payload["tools_enabled"] is False
    assert payload["external_contact"] is False
    assert payload["spend_allowed"] is False
    assert logs.events[0][1] == "internal_research_queued"


def test_task_creation_rejects_unprovisioned_division(bridge, monkeypatch):
    client, runtime, *_ = bridge
    monkeypatch.setenv("MUSE_CONNECTOR_WRITE_ENABLED", "1")
    response = client.post("/api/muse/v1/tasks", headers=headers(), json={
        "division_slug": "unknown-lab",
        "prompt": "Research public information about a customer problem and summarize findings."
    })
    assert response.status_code == 404
    assert runtime.status()["tasks_total"] == 0


def test_missing_server_token_fails_closed(bridge, monkeypatch):
    client, *_ = bridge
    monkeypatch.setenv("MUSE_CONNECTOR_TOKEN", "")
    response = client.get("/api/muse/v1/status", headers=headers())
    assert response.status_code == 503
