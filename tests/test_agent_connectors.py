import json

import httpx
import pytest

from app.agent_connectors import AgentConnectorHub


def _configured_hub(monkeypatch, transport=None):
    monkeypatch.setattr("app.agent_connectors._resolve_public", lambda host: None)
    hub = AgentConnectorHub(":memory:", transport=transport)
    hub.create_connection({
        "connection_id": "demo-api",
        "provider": "Demo",
        "base_url": "https://api.example.com",
        "allowed_path_prefixes": ["/v1/read"],
        "secret_env_name": "GHOSTCORP_DEMO_API_TOKEN",
        "auth_header": "Authorization",
        "auth_prefix": "Bearer ",
        "description": "Test-only API connection",
    })
    return hub


def test_agent_needs_explicit_connection_grant(monkeypatch):
    hub = _configured_hub(monkeypatch)
    machine = {"machine_id": "gca_test_agent", "division_slug": "growth", "role": "analyst"}
    with pytest.raises(PermissionError):
        hub.read(machine, "demo-api", "/v1/read/items", {})


def test_agent_get_uses_server_secret_without_returning_it(monkeypatch):
    seen = {}

    def handler(request):
        seen["authorization"] = request.headers.get("authorization")
        return httpx.Response(200, json={"items": [{"id": 1}]})

    hub = _configured_hub(monkeypatch, httpx.MockTransport(handler))
    hub.grant("gca_test_agent", "demo-api", ["read"], "owner:test")
    monkeypatch.setenv("GHOSTCORP_DEMO_API_TOKEN", "never-return-this-token")
    machine = {"machine_id": "gca_test_agent", "division_slug": "growth", "role": "analyst"}
    result = hub.read(machine, "demo-api", "/v1/read/items", {"limit": "5"})
    assert seen["authorization"] == "Bearer never-return-this-token"
    assert result["json"] == {"items": [{"id": 1}]}
    assert "never-return-this-token" not in json.dumps(result)
    assert "secret_env_name" not in json.dumps(hub.connection("demo-api"))


def test_agent_cannot_escape_allowed_path_prefix(monkeypatch):
    hub = _configured_hub(monkeypatch)
    hub.grant("gca_test_agent", "demo-api", ["read"], "owner:test")
    machine = {"machine_id": "gca_test_agent", "division_slug": "growth", "role": "analyst"}
    with pytest.raises(PermissionError):
        hub.read(machine, "demo-api", "/v1/admin/secrets", {})
    with pytest.raises(ValueError):
        hub.read(machine, "demo-api", "/v1/read/../admin", {})


def test_owner_can_revoke_agent_connection_grant(monkeypatch):
    hub = _configured_hub(monkeypatch)
    hub.grant("gca_test_agent", "demo-api", ["read"], "owner:test")
    assert hub.revoke("gca_test_agent", "demo-api") is True
    assert hub.grants("gca_test_agent") == []


def test_connection_rejects_non_https_and_embedded_credentials(monkeypatch):
    hub = AgentConnectorHub(":memory:")
    data = {
        "connection_id": "bad-api",
        "provider": "Bad",
        "base_url": "http://api.example.com",
        "allowed_path_prefixes": ["/v1"],
        "secret_env_name": "",
        "auth_header": "Authorization",
        "auth_prefix": "Bearer ",
        "description": "",
    }
    with pytest.raises(ValueError):
        hub.create_connection(data)
    data["base_url"] = "https://user:pass@api.example.com"
    with pytest.raises(ValueError):
        hub.create_connection(data)


def test_connection_and_grant_lifecycle_are_audited(monkeypatch):
    hub = _configured_hub(monkeypatch)
    hub.grant("gca_test_agent", "demo-api", ["read"], "owner:test")
    assert hub.revoke("gca_test_agent", "demo-api") is True
    event_types = [event["event_type"] for event in hub.events()]
    assert event_types[:3] == ["grant_revoked", "grant_created", "connection_configured"]


def test_write_capability_is_not_available(monkeypatch):
    hub = _configured_hub(monkeypatch)
    with pytest.raises(ValueError):
        hub.grant("gca_test_agent", "demo-api", ["read", "write"], "owner:test")

 
def test_network_request_fails_closed_without_pinned_transport(monkeypatch):
    hub = _configured_hub(monkeypatch, transport=None)
    hub.grant("gca_test_agent", "demo-api", ["read"], "owner:test")
    machine = {"machine_id": "gca_test_agent", "division_slug": "growth", "role": "analyst"}
    monkeypatch.setenv("GHOSTCORP_DEMO_API_TOKEN", "never-return-this-token")
    with pytest.raises(RuntimeError, match="secure outbound transport"):
        hub.read(machine, "demo-api", "/v1/read/items", {})
    assert hub.events()[0]["outcome"] == "blocked"
    assert "never-return-this-token" not in json.dumps(hub.events())
