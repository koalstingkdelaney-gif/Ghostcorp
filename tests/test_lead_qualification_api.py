from fastapi.testclient import TestClient

from app import main
from app.store import Store


def test_owner_can_assign_existing_service_and_draft_proposal_without_sending(monkeypatch):
    monkeypatch.setattr(main, "FEDERATION_ADMIN_TOKEN", "owner-qualification-secret")
    monkeypatch.setattr(main, "store", Store(":memory:"))
    lead_id = main.store.add_lead({
        "name": "Local Contractor",
        "city": "Connersville",
        "public_phone": "(765) 555-0123",
        "contact_url": "https://example.org/contact",
        "source_url": "https://www.openstreetmap.org/node/123",
        "contact_permission": "not_recorded",
    })
    assert lead_id == "added"
    stored_id = main.store.leads()[0]["id"]
    client = TestClient(main.app)

    denied = client.post(f"/api/leads/{stored_id}/qualify", json={"service": "AI Front Desk"})
    assert denied.status_code == 403

    qualified = client.post(
        f"/api/leads/{stored_id}/qualify",
        json={"service": "AI Front Desk"},
        headers={"X-Federation-Admin": "owner-qualification-secret"},
    )
    assert qualified.status_code == 200
    assert qualified.json()["service"] == "AI Front Desk"
    assert qualified.json()["status"] == "qualified"
    assert qualified.json()["outbound_contact"] == "disabled"

    proposal = client.post(
        f"/api/leads/{stored_id}/proposal",
        headers={"X-Federation-Admin": "owner-qualification-secret"},
    )
    assert proposal.status_code == 200
    assert proposal.json()["package"] == "AI Front Desk"
    assert proposal.json()["total_upfront_usd"] == 299
    assert proposal.json()["monthly_usd"] == 149
    assert main.store.lead(stored_id)["contact_permission"] == "not_recorded"


def test_qualification_rejects_unlisted_services_and_missing_leads(monkeypatch):
    monkeypatch.setattr(main, "FEDERATION_ADMIN_TOKEN", "owner-qualification-secret")
    monkeypatch.setattr(main, "store", Store(":memory:"))
    client = TestClient(main.app)
    headers = {"X-Federation-Admin": "owner-qualification-secret"}

    invalid = client.post("/api/leads/1/qualify", json={"service": "Penetration Testing"}, headers=headers)
    assert invalid.status_code == 422

    missing = client.post("/api/leads/999/qualify", json={"service": "AI Website"}, headers=headers)
    assert missing.status_code == 404
