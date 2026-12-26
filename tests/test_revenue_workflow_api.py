from fastapi.testclient import TestClient

from app import main
from app.revenue_pipeline import PipelineState, StoreApprovalQueue
from app.revenue_store import SqliteRevenueStore
from app.store import Store

H = {"X-Federation-Admin": "revenue-api-secret"}
SENDER = {"business_name": "Ghost Corp", "postal_address": "742 Evergreen Terrace, Springfield, IN 47001"}


def _client(monkeypatch):
    monkeypatch.setattr(main, "FEDERATION_ADMIN_TOKEN", "revenue-api-secret")
    monkeypatch.setattr(main, "store", Store(":memory:"))
    revenue, state = SqliteRevenueStore(":memory:"), PipelineState(":memory:")
    monkeypatch.setattr(main, "revenue_store", revenue)
    monkeypatch.setattr(main, "pipeline_state", state)
    monkeypatch.setattr(main, "approval_queue", StoreApprovalQueue(
        revenue, state, lambda: main.store,
        postal_address=lambda: main.settings.sender_postal_address))
    return TestClient(main.app)


def _add(email, name="Acme HVAC", key="osm:1"):
    main.store.add_lead({"name": name, "email": email, "city": "Nashville",
                         "source_url": "https://example.org", "prospect_key": key})


def test_routes_require_admin(monkeypatch):
    client = _client(monkeypatch)
    assert client.post("/api/outreach/plan", json={"sender": SENDER}).status_code == 403
    assert client.post("/api/replies/triage", json={"body": "stop"}).status_code == 403
    assert client.post("/api/revenue/projection", json={
        "sends_per_week": 100, "reply_rate": 0.01, "reply_to_demo": 0.5,
        "demo_to_win": 0.3}).status_code == 403


def test_plan_returns_compliant_drafts_and_sends_nothing(monkeypatch):
    client = _client(monkeypatch)
    _add("owner@acmehvac.com")
    r = client.post("/api/outreach/plan", headers=H,
                    json={"sender": SENDER, "now": "2026-12-28T15:00:00+00:00"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["outbound_contact"] == "disabled"
    assert body["count"] == 1
    draft = body["drafts"][0]
    assert draft["status"] == "awaiting_approval"
    assert "742 Evergreen Terrace" in draft["body"]
    assert "stop" in draft["body"].lower()


def test_plan_rejects_placeholder_postal_address(monkeypatch):
    client = _client(monkeypatch)
    _add("owner@acmehvac.com")
    r = client.post("/api/outreach/plan", headers=H, json={
        "sender": {"business_name": "Ghost Corp", "postal_address": "TBD"},
        "now": "2026-12-28T15:00:00+00:00"})
    assert r.status_code == 422


def test_plan_skips_suppressed_leads(monkeypatch):
    client = _client(monkeypatch)
    _add("owner@acmehvac.com")
    _add("a@blocked.com", name="Blocked Co", key="osm:2")
    r = client.post("/api/outreach/plan", headers=H, json={
        "sender": SENDER, "now": "2026-12-28T15:00:00+00:00",
        "domain_suppressions": ["blocked.com"]})
    emails = [d["email"] for d in r.json()["drafts"]]
    assert emails == ["owner@acmehvac.com"]


def test_triage_stop_with_apply_suppresses(monkeypatch):
    client = _client(monkeypatch)
    _add("owner@acmehvac.com")
    r = client.post("/api/replies/triage", headers=H, json={
        "lead_email": "owner@acmehvac.com", "subject": "Re: scan",
        "body": "Please remove me from your list.", "from_addr": "owner@acmehvac.com",
        "apply": True})
    assert r.status_code == 200, r.text
    assert r.json()["triage"]["label"] == "stop"
    assert main.store.is_suppressed("owner@acmehvac.com")
    plan = client.post("/api/outreach/plan", headers=H,
                       json={"sender": SENDER, "now": "2026-12-28T15:00:00+00:00"})
    assert plan.json()["count"] == 0


def test_triage_without_apply_changes_nothing(monkeypatch):
    client = _client(monkeypatch)
    r = client.post("/api/replies/triage", headers=H, json={"body": "STOP"})
    assert r.json()["applied"] is None


def test_projection(monkeypatch):
    client = _client(monkeypatch)
    r = client.post("/api/revenue/projection", headers=H, json={
        "sends_per_week": 200, "reply_rate": 0.01, "reply_to_demo": 0.5, "demo_to_win": 0.3})
    assert r.status_code == 200, r.text
    assert r.json()["mrr_added_per_week"] > 0
