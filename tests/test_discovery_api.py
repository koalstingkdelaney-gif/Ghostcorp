from fastapi.testclient import TestClient

from app import main
from app.store import Store


def test_openstreetmap_discovery_is_owner_gated_and_imports_only_review_records(monkeypatch):
    monkeypatch.setattr(main, "FEDERATION_ADMIN_TOKEN", "prospect-owner-secret")
    monkeypatch.setattr(main, "store", Store(":memory:"))

    def fake_discovery(city, state, limit):
        return {
            "provider": "openstreetmap-overpass",
            "city": city,
            "state": state,
            "osm_base": "2026-12-20T12:00:00Z",
            "attribution": "© OpenStreetMap contributors, ODbL 1.0",
            "results": [{
                "name": "Local Repair Shop",
                "public_phone": "(765) 555-0123",
                "contact_url": "https://example.org/contact",
                "city": city,
                "vertical": "car_repair",
                "source_url": "https://www.openstreetmap.org/node/123",
                "contact_permission": "not_recorded",
                "evidence": [{"provider": "OpenStreetMap", "osm_id": 123, "license": "ODbL 1.0"}],
            }],
        }

    monkeypatch.setattr(main, "fetch_openstreetmap_businesses", fake_discovery)
    client = TestClient(main.app)
    payload = {"city": "Connersville", "state": "Indiana", "limit": 25}

    denied = client.post("/api/discovery/openstreetmap", json=payload)
    assert denied.status_code == 403

    result = client.post(
        "/api/discovery/openstreetmap",
        json=payload,
        headers={"X-Federation-Admin": "prospect-owner-secret"},
    )
    assert result.status_code == 200
    body = result.json()
    assert body["import"]["counts"]["added"] == 1
    assert body["attribution"] == "© OpenStreetMap contributors, ODbL 1.0"
    assert body["contact_permission"] == "not_recorded"
    assert body["outbound_contact"] == "disabled"
    lead = main.store.leads()[0]
    assert lead["email"] is None
    assert lead["public_phone"] == "(765) 555-0123"
    assert lead["contact_permission"] == "not_recorded"
