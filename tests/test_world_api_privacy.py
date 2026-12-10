import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.mark.parametrize("path", ["/api/world/snapshot", "/api/world/events", "/api/world/adaptations"])
def test_world_reads_are_private_and_not_cacheable(monkeypatch, path):
    monkeypatch.setattr(main, "FEDERATION_ADMIN_TOKEN", "private-world-test")
    client = TestClient(main.app)
    denied = client.get(path)
    assert denied.status_code == 403
    assert denied.headers["cache-control"] == "no-store"
    allowed = client.get(path, headers={"X-Federation-Admin": "private-world-test"})
    assert allowed.status_code == 200
    assert allowed.headers["cache-control"] == "no-store"


def test_world_validation_and_unknown_paths_are_not_cacheable(monkeypatch):
    monkeypatch.setattr(main, "FEDERATION_ADMIN_TOKEN", "private-world-test")
    client = TestClient(main.app)
    invalid = client.get("/api/world/adaptations?zone=not_valid", headers={"X-Federation-Admin": "private-world-test"})
    assert invalid.status_code == 422
    assert invalid.headers["cache-control"] == "no-store"
    missing = client.get("/api/world/unknown")
    assert missing.status_code == 404
    assert missing.headers["cache-control"] == "no-store"



def test_system_hub_credential_audit_is_owner_only_and_not_cacheable(monkeypatch):
    monkeypatch.setattr(main, "FEDERATION_ADMIN_TOKEN", "system-hub-audit-test")
    client = TestClient(main.app)

    denied = client.get("/api/system-hub/credential-events")
    assert denied.status_code == 403
    assert denied.headers["cache-control"] == "no-store, private"
    assert denied.headers["pragma"] == "no-cache"

    allowed = client.get(
        "/api/system-hub/credential-events",
        headers={"X-Federation-Admin": "system-hub-audit-test"},
    )
    assert allowed.status_code == 200
    assert allowed.headers["cache-control"] == "no-store, private"
    assert allowed.json()["items"] == []
