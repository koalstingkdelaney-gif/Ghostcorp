"""Owner console (/owner/outreach): page, static allowlist, the read routes it
added, and the route/field contract its JavaScript relies on.

TestClient + in-memory SQLite only. No browser, network, mail or payment
provider is touched, and nothing is sent.
"""
import base64
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import inbound_pipeline as ip
from app import main
from app.revenue_pipeline import PipelineState, StoreApprovalQueue
from app.revenue_store import SqliteRevenueStore
from app.service_workflow import WebsiteServiceWorkflow
from app.store import Store

TOKEN = "owner-console-secret"
H = {"X-Federation-Admin": TOKEN}
NOW = "2026-12-28T15:00:00+00:00"  # a Monday
ADDRESS = "742 Evergreen Terrace, Connersville, IN 47331"
BOOKING = "https://calendar.app.google/ghostcorp-demo"
OWNER_GMAIL = "owner@ghostcorp.example"
STATIC = Path(main.__file__).parent / "static"


def _wire(monkeypatch):
    monkeypatch.setattr(main, "FEDERATION_ADMIN_TOKEN", TOKEN)
    monkeypatch.setattr(main, "store", Store(":memory:"))
    monkeypatch.setattr(main, "service_workflow", WebsiteServiceWorkflow(":memory:"))
    monkeypatch.setattr(main, "inbound_ledger", ip.InboundLedger(":memory:"))
    revenue = SqliteRevenueStore(":memory:")
    state = PipelineState(":memory:")
    monkeypatch.setattr(main, "revenue_store", revenue)
    monkeypatch.setattr(main, "pipeline_state", state)
    monkeypatch.setattr(main, "approval_queue", StoreApprovalQueue(
        revenue, state, lambda: main.store,
        postal_address=lambda: main.settings.sender_postal_address))
    monkeypatch.setattr(main.settings, "sender_business_name", "Ghost Corp")
    monkeypatch.setattr(main.settings, "sender_postal_address", ADDRESS)
    monkeypatch.setattr(main.settings, "booking_url", BOOKING)
    monkeypatch.setattr(main.settings, "outreach_daily_cap", 25)
    monkeypatch.setattr(main.settings, "paused", False)
    return TestClient(main.app)


def _lead(email_addr, name="Acme HVAC", key="osm:1"):
    assert main.store.add_lead({"name": name, "email": email_addr, "city": "Connersville",
                                "source_url": "https://example.org", "prospect_key": key}) == "added"
    return next(ld["id"] for ld in main.store.leads() if ld["email"] == email_addr)


def _session(monkeypatch, client):
    monkeypatch.setattr(main.owner_auth, "read_session",
                        lambda cookie: {"sub": "owner-login", "csrf": "csrf-value"} if cookie else None)
    monkeypatch.setattr(main.owner_auth, "site_origin", lambda: "https://example.org")
    client.cookies.set(main.owner_auth.SESSION_COOKIE, "session")
    return {"Origin": "https://example.org", "X-CSRF-Token": "csrf-value"}


# --------------------------------------------------------------------------
# Page and static assets
# --------------------------------------------------------------------------

def test_console_page_is_served_with_strict_headers_banner_and_tabs(monkeypatch):
    client = _wire(monkeypatch)
    r = client.get("/owner/outreach")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    csp = r.headers["content-security-policy"]
    for part in ("default-src 'self'", "script-src 'self'", "style-src 'self'",
                 "connect-src 'self'", "object-src 'none'", "frame-ancestors 'none'",
                 "form-action 'none'"):
        assert part in csp
    assert "unsafe-inline" not in csp and "unsafe-eval" not in csp
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert r.headers["cache-control"] == "no-store"
    html = r.text
    assert "Approving does not send. Sending is a separate step you run." in html
    # No inline script or style, no external resources.
    assert re.search(r"<script(?![^>]*\bsrc=)", html) is None
    assert "<style" not in html and " style=" not in html and " on" + "click=" not in html
    assert "http://" not in html and "https://" not in html
    # Six labelled tabs, each controlling a panel that exists.
    tabs = re.findall(r'role="tab" id="tab-(\w+)" aria-controls="panel-(\w+)"', html)
    assert [t for t, _ in tabs] == ["today", "approvals", "approved", "inbound", "deals", "replies"]
    for _, panel in tabs:
        assert f'id="panel-{panel}"' in html
    # Every form control has a label pointing at it.
    for control_id in re.findall(r'<(?:input|textarea|select)[^>]*\bid="([^"]+)"', html):
        assert f'for="{control_id}"' in html, control_id
    assert 'name="viewport"' in html
    assert 'id="queue-plan"' in html and "sends nothing" in html


def test_console_script_contract(monkeypatch):
    client = _wire(monkeypatch)
    js = client.get("/owner/static/outreach-approvals.js")
    assert js.status_code == 200 and "javascript" in js.headers["content-type"]
    assert "unsafe-inline" not in js.headers["content-security-policy"]
    text = js.text
    for banned in (".innerHTML", "outerHTML", "insertAdjacentHTML", "document.write",
                   "localStorage", "eval(", "new Function", ".style."):
        assert banned not in text, banned
    assert "http://" not in text and "https://" not in text
    # Same auth model as before: CSRF header for a cookie session, admin
    # token header otherwise; the approval sends the hash it displayed.
    assert "X-CSRF-Token" in text and "X-Federation-Admin" in text
    assert 'credentials = "omit"' in text and 'credentials = "same-origin"' in text
    assert "expected_hash: d.content_hash" in text and 'fetch("/auth/me"' in text
    for route in ("/api/outreach/pause-state", "/api/outreach/resume", "/api/revenue/digest",
                  "/api/revenue/funnel", "/api/revenue/rollup/auto", "/api/outreach/queue",
                  "/api/outreach/approved", "/gmail-draft-payload", "/mark-sent",
                  "/api/inbound/requests", "/draft-reply", "/promote", "/api/deals",
                  "/advance", "/invoice-draft", "/api/replies/ingest"):
        assert route in text, route
    # The UI states that the Gmail payload creates nothing.
    assert "does not create anything in Gmail" in text
    css = client.get("/owner/static/outreach-approvals.css")
    assert css.status_code == 200 and "text/css" in css.headers["content-type"]
    assert "[hidden]" in css.text and "@media" in css.text


def test_static_allowlist_still_blocks_other_names(monkeypatch):
    client = _wire(monkeypatch)
    for name in ("main.py", "..%2Fmain.py", "outreach-approvals.html", "owner-console.js",
                 "outreach-approvals.js.map", "OUTREACH-APPROVALS.JS", "%2e%2e%2fconfig.py"):
        assert client.get(f"/owner/static/{name}").status_code == 404, name
    assert client.get("/owner/static/../main.py").status_code == 404


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_console_script_parses_with_node():
    result = subprocess.run(["node", "--check", str(STATIC / "outreach-approvals.js")],
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr


# --------------------------------------------------------------------------
# New read routes
# --------------------------------------------------------------------------

def test_new_read_routes_require_the_owner(monkeypatch):
    client = _wire(monkeypatch)
    bad = {"X-Federation-Admin": "wrong"}
    for path in ("/api/outreach/pause-state", "/api/deals"):
        assert client.get(path).status_code == 403, path
        assert client.get(path, headers=bad).status_code == 403, path
    monkeypatch.setattr(main, "FEDERATION_ADMIN_TOKEN", "")
    assert client.get("/api/deals").status_code == 503  # locked when nothing is configured


def _events(day, sent, opt_outs):
    at = f"{day}T12:00:00+00:00"
    return [{"kind": "email_sent", "at": at}] * sent + [{"kind": "opt_out", "at": at}] * opt_outs


def test_pause_state_shape_through_pause_and_resume(monkeypatch):
    client = _wire(monkeypatch)
    r = client.get("/api/outreach/pause-state", headers=H)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    body = r.json()
    window = body.pop("window")
    assert body == {"paused": False, "health_flags": [], "window_flags": [],
                    "latest_metrics_day": None, "last_event": None, "outbound_contact": "disabled"}
    assert window["days"] == 7 and window["should_pause"] is False and window["flags"] == []

    client.post("/api/revenue/rollup", headers=H,
                json={"events": _events("2026-12-27", 100, 2), "day": "2026-12-27"})
    body = client.get("/api/outreach/pause-state", headers=H).json()
    assert body["paused"] is True and body["latest_metrics_day"] == "2026-12-27"
    assert any(f["code"] == "opt_out_rate_high" for f in body["health_flags"])
    assert set(body["last_event"]) == {"action", "actor", "metrics_day", "detail", "created_at"}
    assert body["last_event"]["action"] == "pause"
    assert body["last_event"]["actor"] == "revenue_rollup"

    r = client.post("/api/outreach/resume", headers=H,
                    json={"resumed_by": "Owner", "note": "list cleaned"})
    assert r.status_code == 200 and r.json()["resumed"] is True
    body = client.get("/api/outreach/pause-state", headers=H).json()
    assert body["paused"] is False
    assert body["last_event"]["action"] == "resume"
    assert body["last_event"]["actor"] == "admin-token:Owner"
    assert body["last_event"]["detail"] == "list cleaned"


def test_list_deals_shape_order_filter_and_allowed_next(monkeypatch):
    client = _wire(monkeypatch)
    empty = client.get("/api/deals", headers=H)
    assert empty.status_code == 200 and empty.headers["cache-control"] == "no-store"
    assert empty.json()["deals"] == [] and empty.json()["count"] == 0
    assert empty.json()["stages"] == ["new", "replied", "demo_booked", "proposal_sent", "won", "lost"]

    first = _lead("owner@acmehvac.com", "Acme HVAC", "osm:1")
    second = _lead("hello@bestplumbing.com", "Best Plumbing", "osm:2")
    d1 = client.post("/api/deals", headers=H, json={"lead_id": first}).json()["deal"]["id"]
    d2 = client.post("/api/deals", headers=H,
                     json={"lead_id": second, "package": "AI Website"}).json()["deal"]["id"]

    body = client.get("/api/deals", headers=H).json()
    assert body["count"] == 2 and [d["id"] for d in body["deals"]] == [d2, d1]  # newest first
    deal = body["deals"][1]
    assert deal["lead_name"] == "Acme HVAC" and deal["lead_id"] == first
    assert deal["stage"] == "replied" and deal["package"] == "AI Front Desk"
    assert deal["allowed_next"] == ["demo_booked", "lost"]
    assert deal["invoice_draft_allowed"] is False
    assert {"upfront_usd", "monthly_usd", "booked_at", "won_at", "lost_reason",
            "created_at", "updated_at"} <= set(deal)
    assert body["outbound_contact"] == "disabled"

    for stage in ("demo_booked", "proposal_sent", "won"):
        r = client.post(f"/api/deals/{d1}/advance", headers=H, json={"to_stage": stage})
        assert r.status_code == 200, r.text
    r = client.post(f"/api/deals/{d2}/advance", headers=H, json={"to_stage": "lost"})
    assert r.status_code == 422  # lost needs a reason
    assert client.post(f"/api/deals/{d2}/advance", headers=H,
                       json={"to_stage": "lost", "lost_reason": "went with a cousin"}).status_code == 200

    deals = {d["id"]: d for d in client.get("/api/deals", headers=H).json()["deals"]}
    assert deals[d1]["allowed_next"] == [] and deals[d1]["invoice_draft_allowed"] is True
    assert deals[d1]["won_at"]
    assert deals[d2]["allowed_next"] == [] and deals[d2]["lost_reason"] == "went with a cousin"
    assert client.get("/api/deals?include_closed=false", headers=H).json()["deals"] == []
    assert len(client.get("/api/deals?limit=1", headers=H).json()["deals"]) == 1
    assert client.get("/api/deals?limit=0", headers=H).status_code == 422
    assert client.get("/api/deals?limit=501", headers=H).status_code == 422


def test_owner_session_can_read_new_routes_and_mutations_need_csrf(monkeypatch):
    client = _wire(monkeypatch)
    lead = _lead("owner@acmehvac.com")
    session = _session(monkeypatch, client)
    # GETs work with the cookie alone (no token).
    assert client.get("/api/deals").status_code == 200
    assert client.get("/api/outreach/pause-state").status_code == 200
    # A cookie-session mutation without CSRF is refused; with it, accepted.
    assert client.post("/api/deals", headers={"Origin": "https://example.org"},
                       json={"lead_id": lead}).status_code == 403
    r = client.post("/api/deals", headers=session, json={"lead_id": lead})
    assert r.status_code == 200, r.text


# --------------------------------------------------------------------------
# The loop the console drives, end to end, with the fields the JS reads
# --------------------------------------------------------------------------

def test_console_loop_fields(monkeypatch):
    client = _wire(monkeypatch)
    lead = _lead("owner@acmehvac.com")
    r = client.post("/api/outreach/queue", headers=H, json={"now": NOW})
    assert r.status_code == 200, r.text
    d = client.get("/api/outreach/queue", headers=H).json()["pending"][0]
    for key in ("id", "subject", "email", "touch_number", "planned_for", "quality_flags",
                "body", "footer", "content_hash"):
        assert key in d, key
    assert client.post(f"/api/outreach/queue/{d['id']}/approve", headers=H,
                       json={"approved_by": "Owner", "expected_hash": d["content_hash"]}).status_code == 200

    item = client.get("/api/outreach/approved", headers=H).json()["approved"][0]
    assert item["queue_id"] == d["id"] and item["sendable_now"] is True
    for key in ("email", "subject", "touch_number", "approved_by", "approved_at", "body", "footer"):
        assert key in item["draft"], key

    built = client.post(f"/api/outreach/approved/{d['id']}/gmail-draft-payload", headers=H,
                        json={"from_addr": OWNER_GMAIL}).json()
    assert built["creates_gmail_draft"] is False and built["gmail_endpoint"]
    raw = built["payload"]["message"]["raw"]
    assert base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
    # Building a payload records nothing as sent.
    assert main.revenue_store.touch(d["id"])["status"] == "approved"

    assert client.post(f"/api/outreach/approved/{d['id']}/mark-sent", headers=H,
                       json={"provider_message_id": "gmail-out-1",
                             "thread_id": "bad thread!"}).status_code == 422
    assert client.post(f"/api/outreach/approved/{d['id']}/mark-sent", headers=H,
                       json={"provider_message_id": "gmail-out-1",
                             "thread_id": "thread1"}).status_code == 200
    assert client.get("/api/outreach/approved", headers=H).json()["count"] == 0

    reply = {"id": "in-1", "threadId": "thread1", "sender": "owner@acmehvac.com",
             "subject": "Re: " + d["subject"], "date": "2026-12-29T10:00:00+00:00",
             "plaintextBody": "Yes, interested! How much does it cost?", "labelIds": ["INBOX"]}
    ing = client.post("/api/replies/ingest", headers=H,
                      json={"messages": [reply], "owner_address": OWNER_GMAIL}).json()
    for key in ("processed", "booking_drafts", "unmatched", "skipped_processed",
                "skipped_own", "warnings"):
        assert key in ing, key
    assert len(ing["processed"]) == 1
    assert ing["booking_drafts"] and ing["booking_drafts"][0]["lead_id"] == lead
    for key in ("to", "label", "draft", "needs_owner_edit", "message_id", "warnings"):
        assert key in ing["booking_drafts"][0], key
    again = client.post("/api/replies/ingest", headers=H,
                        json={"messages": [reply], "owner_address": OWNER_GMAIL}).json()
    assert again["skipped_processed"] == 1 and again["processed"] == []

    deal_id = client.post("/api/deals", headers=H, json={"lead_id": lead}).json()["deal"]["id"]
    for stage in ("demo_booked", "proposal_sent", "won"):
        client.post(f"/api/deals/{deal_id}/advance", headers=H, json={"to_stage": stage})
    inv = client.post(f"/api/deals/{deal_id}/invoice-draft", headers=H, json={}).json()
    assert inv["invoice"]["amount_usd"] == 448 and inv["invoice"]["creates_checkout"] is False
    assert inv["invoice"]["checkout_url"] == ""
    assert sum(line["amount_usd"] for line in inv["invoice"]["lines"]) == 448

    today = client.get("/api/revenue/digest", headers=H).json()
    assert "numbers" in today and "next_action" in today and "text" in today
    auto = client.post("/api/revenue/rollup/auto", headers=H, json={"day": ""}).json()
    assert "metrics" in auto and "events_counted" in auto and "should_pause_sending" in auto


def test_inbound_fields_the_console_reads(monkeypatch):
    client = _wire(monkeypatch)
    item = main.service_workflow.create_request(
        "Local Shop", "https://shop.example", "owner@shop.example", "AI Website", "f" * 64,
        set(ip.PACKAGES), region_code="IN", contact_permission=True)
    listing = client.get("/api/inbound/requests", headers=H).json()
    row = listing["items"][0]
    for key in ("request_id", "business_name", "website_url", "contact_email", "package",
                "status", "age_seconds", "age_business_seconds", "older_than_1_business_hour",
                "contact_permission", "next_step", "audit_findings", "reply_draft_ready",
                "promoted", "deal_id"):
        assert key in row, key
    assert "overdue" in listing
    draft = client.post(f"/api/inbound/requests/{item['id']}/draft-reply", headers=H, json={})
    assert draft.status_code == 200, draft.text
    for key in ("to", "subject", "body", "audit_status", "content_hash"):
        assert key in draft.json()["draft"], key
    promoted = client.post(f"/api/inbound/requests/{item['id']}/promote", headers=H).json()
    for key in ("deal", "created", "package_reason", "notes"):
        assert key in promoted, key
    assert {"id", "stage", "package"} <= set(promoted["deal"])
