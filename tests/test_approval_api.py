from fastapi.testclient import TestClient

from app import main
from app.revenue_pipeline import PipelineState, StoreApprovalQueue
from app.revenue_store import SqliteRevenueStore
from app.store import Store

H = {"X-Federation-Admin": "approval-api-secret"}
SENDER = {"business_name": "Ghost Corp", "postal_address": "742 Evergreen Terrace, Springfield, IN 47001"}
NOW = "2026-12-28T15:00:00+00:00"


def _client(monkeypatch):
    monkeypatch.setattr(main, "FEDERATION_ADMIN_TOKEN", "approval-api-secret")
    monkeypatch.setattr(main, "store", Store(":memory:"))
    # Drafts persist through revenue_store (gc_agency_touches), not a side table.
    revenue = SqliteRevenueStore(":memory:")
    state = PipelineState(":memory:")
    monkeypatch.setattr(main, "revenue_store", revenue)
    monkeypatch.setattr(main, "pipeline_state", state)
    monkeypatch.setattr(main, "approval_queue", StoreApprovalQueue(revenue, state, lambda: main.store))
    return TestClient(main.app)


def _add(email, name="Acme HVAC", key="osm:1"):
    main.store.add_lead({"name": name, "email": email, "city": "Nashville",
                         "source_url": "https://example.org", "prospect_key": key})


def _queue(client):
    r = client.post("/api/outreach/queue", headers=H, json={"sender": SENDER, "now": NOW})
    assert r.status_code == 200, r.text
    return r.json()


def test_routes_require_admin(monkeypatch):
    client = _client(monkeypatch)
    assert client.post("/api/outreach/queue", json={"sender": SENDER}).status_code == 403
    assert client.get("/api/outreach/queue").status_code == 403
    assert client.post("/api/outreach/queue/1/approve", json={"approved_by": "x"}).status_code == 403
    assert client.post("/api/outreach/queue/1/reject", json={"reason": "x"}).status_code == 403
    assert client.get("/api/outreach/approved").status_code == 403
    bad = {"X-Federation-Admin": "wrong"}
    assert client.get("/api/outreach/queue", headers=bad).status_code == 403


def test_queue_list_approve_export(monkeypatch):
    client = _client(monkeypatch)
    _add("owner@acmehvac.com")
    body = _queue(client)
    assert body["outbound_contact"] == "disabled" and len(body["enqueued"]) == 1
    # Re-planning the same day does not queue the lead again.
    assert _queue(client)["enqueued"] == []

    listing = client.get("/api/outreach/queue", headers=H)
    assert listing.headers["cache-control"] == "no-store"
    pending = listing.json()["pending"]
    assert len(pending) == 1 and listing.json()["outbound_contact"] == "disabled"
    d = pending[0]
    assert "742 Evergreen Terrace" in d["footer"]

    r = client.post(f"/api/outreach/queue/{d['id']}/approve", headers=H,
                    json={"approved_by": "Owner", "expected_hash": d["content_hash"]})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "approved_not_sent"
    assert r.json()["outbound_contact"] == "disabled"
    assert client.get("/api/outreach/queue", headers=H).json()["count"] == 0

    export = client.get("/api/outreach/approved", headers=H).json()
    assert export["count"] == 1 and export["outbound_contact"] == "disabled"
    assert export["approved"][0]["sendable_now"] is True
    assert "does not send" in export["note"]

    again = client.post(f"/api/outreach/queue/{d['id']}/approve", headers=H, json={"approved_by": "Owner"})
    assert again.status_code == 409


def test_reject(monkeypatch):
    client = _client(monkeypatch)
    _add("owner@acmehvac.com")
    _queue(client)
    d = client.get("/api/outreach/queue", headers=H).json()["pending"][0]
    assert client.post(f"/api/outreach/queue/{d['id']}/reject", headers=H,
                       json={"reason": ""}).status_code == 422
    r = client.post(f"/api/outreach/queue/{d['id']}/reject", headers=H, json={"reason": "not a fit"})
    assert r.status_code == 200 and r.json()["draft"]["status"] == "rejected"
    assert client.get("/api/outreach/approved", headers=H).json()["count"] == 0
    # A rejected lead is not re-planned.
    assert _queue(client)["enqueued"] == []
    assert client.post("/api/outreach/queue/999/reject", headers=H,
                       json={"reason": "x"}).status_code == 404


def test_approve_refuses_after_content_tamper(monkeypatch):
    client = _client(monkeypatch)
    _add("owner@acmehvac.com")
    _queue(client)
    d = client.get("/api/outreach/queue", headers=H).json()["pending"][0]
    # Edit the stored touch directly, as a database-level tamper would.
    conn = main.revenue_store.conn
    body = conn.execute("SELECT body FROM gc_agency_touches WHERE id=?", (d["id"],)).fetchone()[0]
    assert "free" in body
    conn.execute("UPDATE gc_agency_touches SET body=? WHERE id=?",
                 (body.replace("free", "cheap"), d["id"]))
    r = client.post(f"/api/outreach/queue/{d['id']}/approve", headers=H, json={"approved_by": "Owner"})
    assert r.status_code == 409
    assert client.get("/api/outreach/approved", headers=H).json()["count"] == 0


def test_approve_refuses_stale_reviewed_hash(monkeypatch):
    client = _client(monkeypatch)
    _add("owner@acmehvac.com")
    _queue(client)
    d = client.get("/api/outreach/queue", headers=H).json()["pending"][0]
    r = client.post(f"/api/outreach/queue/{d['id']}/approve", headers=H,
                    json={"approved_by": "Owner", "expected_hash": "a" * 64})
    assert r.status_code == 409


def test_queue_respects_kill_switch(monkeypatch):
    client = _client(monkeypatch)
    monkeypatch.setattr(main.settings, "paused", True)
    r = client.post("/api/outreach/queue", headers=H, json={"sender": SENDER, "now": NOW})
    assert r.status_code == 503


def test_owner_page_served_with_csp_and_banner(monkeypatch):
    client = _client(monkeypatch)
    r = client.get("/owner/outreach")
    assert r.status_code == 200
    csp = r.headers["content-security-policy"]
    assert "default-src 'self'" in csp and "script-src 'self'" in csp
    assert "unsafe-inline" not in csp
    assert "Approving does not send. Sending is a separate step you run." in r.text
    assert 'type="password"' in r.text
    assert "<script>" not in r.text  # no inline script
    assert "http://" not in r.text and "https://" not in r.text  # no external resources
    js = client.get("/owner/static/outreach-approvals.js")
    assert js.status_code == 200 and "javascript" in js.headers["content-type"]
    assert "sessionStorage" in js.text and "X-Federation-Admin" in js.text
    assert ".innerHTML" not in js.text and "localStorage" not in js.text
    assert client.get("/owner/static/outreach-approvals.css").status_code == 200
    assert client.get("/owner/static/..%2Fmain.py").status_code == 404
    assert client.get("/owner/static/main.py").status_code == 404
