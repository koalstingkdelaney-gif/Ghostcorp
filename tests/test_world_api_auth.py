"""The private VR world must remain behind the owner-admin boundary."""

from fastapi.testclient import TestClient

from app import main


PRIVATE_WORLD_READS = (
    "/api/world/snapshot",
    "/api/world/events",
    "/api/world/adaptations",
)


def test_world_reads_fail_closed_when_owner_admin_is_not_configured(monkeypatch):
    monkeypatch.setattr(main, "FEDERATION_ADMIN_TOKEN", "")
    client = TestClient(main.app)

    for path in PRIVATE_WORLD_READS:
        response = client.get(path)
        assert response.status_code == 503, (path, response.text)
        assert "owner admin access is locked" in response.json()["detail"]


def test_world_reads_reject_missing_and_incorrect_admin_secrets(monkeypatch):
    monkeypatch.setattr(main, "FEDERATION_ADMIN_TOKEN", "test-world-owner-secret")
    client = TestClient(main.app)

    for path in PRIVATE_WORLD_READS:
        assert client.get(path).status_code == 403
        response = client.get(
            path, headers={"X-Federation-Admin": "incorrect-secret"}
        )
        assert response.status_code == 403, (path, response.text)


def test_world_reads_allow_configured_owner_admin(monkeypatch):
    monkeypatch.setattr(main, "FEDERATION_ADMIN_TOKEN", "test-world-owner-secret")
    client = TestClient(main.app)
    headers = {"X-Federation-Admin": "test-world-owner-secret"}

    for path in PRIVATE_WORLD_READS:
        response = client.get(path, headers=headers)
        assert response.status_code == 200, (path, response.text)



def test_world_agent_mutations_require_a_machine_bearer_token():
    client = TestClient(main.app)
    heartbeat = client.post(
        "/api/world/heartbeat",
        json={"zone": "research-lab", "activity": "research"},
    )
    learning = client.post(
        "/api/world/learn",
        json={
            "event_key": "test-event-001",
            "change_type": "display-panel",
            "title": "Test adaptation",
            "summary": "Must not be accepted without an agent identity.",
            "config": {},
        },
    )

    assert heartbeat.status_code == 401
    assert learning.status_code == 401
    assert heartbeat.json()["detail"] == "machine bearer token required"
    assert learning.json()["detail"] == "machine bearer token required"
