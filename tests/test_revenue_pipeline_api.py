"""End-to-end tests for the persistent revenue pipeline routes.

TestClient + local SQLite (in memory) only. A fake in-memory PostgREST client
stands in for Supabase in one wiring test; no real network, database, mail
provider or payment provider is touched. Nothing here sends anything.
"""
import base64
import email
import itertools
from datetime import datetime, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from app import config, main
from app.revenue_pipeline import PipelineState, StoreApprovalQueue, footer_from_body
from app.revenue_store import SqliteRevenueStore, SupabaseRevenueStore
from app.store import Store

TOKEN = "pipeline-api-secret"
H = {"X-Federation-Admin": TOKEN}
NOW = "2026-12-28T15:00:00+00:00"          # a Monday
LATER = "2027-01-05T15:00:00+00:00"        # touch 2 is due by then
ADDRESS = "742 Evergreen Terrace, Springfield, IN 47001"
OWNER_GMAIL = "owner@ghostcorp.example"
BOOKING = "https://calendar.app.google/ghostcorp-demo"


def _wire(monkeypatch, revenue=None):
    monkeypatch.setattr(main, "FEDERATION_ADMIN_TOKEN", TOKEN)
    monkeypatch.setattr(main, "store", Store(":memory:"))
    # A fixed clock keeps sent_at (and so follow-up due dates) deterministic.
    revenue = revenue or SqliteRevenueStore(":memory:", clock=lambda: datetime.fromisoformat(NOW))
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


def _queue(client, now=NOW, **extra):
    r = client.post("/api/outreach/queue", headers=H, json={"now": now, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def _approve_all(client):
    pending = client.get("/api/outreach/queue", headers=H).json()["pending"]
    for d in pending:
        r = client.post(f"/api/outreach/queue/{d['id']}/approve", headers=H,
                        json={"approved_by": "Owner", "expected_hash": d["content_hash"]})
        assert r.status_code == 200, r.text
    return pending


def _mark_sent(client, touch_id, n):
    r = client.post(f"/api/outreach/approved/{touch_id}/mark-sent", headers=H,
                    json={"provider_message_id": f"gmail-out-{n}", "thread_id": f"thread{n}"})
    assert r.status_code == 200, r.text
    return r.json()


def _reply(mid, thread, sender, body, subject="Re: Free web-presence scan"):
    return {"id": mid, "threadId": thread, "sender": sender, "subject": subject,
            "plaintextBody": body, "date": "2026-12-29T10:00:00+00:00", "labelIds": ["INBOX"]}


def _ingest(client, messages):
    r = client.post("/api/replies/ingest", headers=H,
                    json={"messages": messages, "owner_address": OWNER_GMAIL})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["outbound_contact"] == "disabled" and body["sends_anything"] is False
    return body


def _sent_lead(client, email_addr="owner@acmehvac.com", name="Acme HVAC", key="osm:1"):
    lead_id = _lead(email_addr, name, key)
    _queue(client)
    touch = _approve_all(client)[0]
    _mark_sent(client, touch["id"], 1)
    return lead_id, touch


# --------------------------------------------------------------------------
# Access control
# --------------------------------------------------------------------------

def test_every_pipeline_route_requires_the_owner_token(monkeypatch):
    client = _wire(monkeypatch)
    calls = [
        ("post", "/api/outreach/queue", {"now": NOW}),
        ("get", "/api/outreach/queue", None),
        ("post", "/api/outreach/queue/1/approve", {"approved_by": "x"}),
        ("post", "/api/outreach/queue/1/reject", {"reason": "x"}),
        ("get", "/api/outreach/approved", None),
        ("post", "/api/outreach/approved/1/gmail-draft-payload", {"from_addr": OWNER_GMAIL}),
        ("post", "/api/outreach/approved/1/mark-sent", {"provider_message_id": "m"}),
        ("post", "/api/outreach/resume", {"resumed_by": "x"}),
        ("post", "/api/replies/ingest", {"messages": []}),
        ("post", "/api/deals", {"lead_id": 1}),
        ("post", "/api/deals/1/advance", {"to_stage": "won"}),
        ("post", "/api/deals/1/invoice-draft", {}),
        ("get", "/api/revenue/funnel", None),
        ("post", "/api/revenue/rollup", {"events": [], "day": "2026-12-28"}),
    ]
    for headers in ({}, {"X-Federation-Admin": "wrong"}):
        for method, path, body in calls:
            kwargs = {"headers": headers}
            if body is not None:
                kwargs["json"] = body
            r = getattr(client, method)(path, **kwargs)
            assert r.status_code == 403, (method, path, r.status_code)


# --------------------------------------------------------------------------
# Config and sender
# --------------------------------------------------------------------------

def test_config_defaults_never_enable_sending_and_cap_is_bounded(monkeypatch):
    for name in ("REVENUE_STORE_BACKEND", "AGENCY_STORE_BACKEND", "GHOSTCORP_SENDER_BUSINESS_NAME",
                 "GHOSTCORP_SENDER_POSTAL_ADDRESS", "GHOSTCORP_BOOKING_URL",
                 "GHOSTCORP_OUTREACH_DAILY_CAP"):
        monkeypatch.delenv(name, raising=False)
    s = config.load_settings()
    assert s.revenue_store_backend == "sqlite"
    assert s.sender_business_name == s.sender_postal_address == s.booking_url == ""
    assert s.outreach_daily_cap == 25
    monkeypatch.setenv("AGENCY_STORE_BACKEND", "supabase")
    assert config.load_settings().revenue_store_backend == "supabase"
    monkeypatch.setenv("REVENUE_STORE_BACKEND", "sqlite")
    assert config.load_settings().revenue_store_backend == "sqlite"
    monkeypatch.setenv("GHOSTCORP_OUTREACH_DAILY_CAP", "999")
    assert config.load_settings().outreach_daily_cap == 50
    monkeypatch.setenv("GHOSTCORP_OUTREACH_DAILY_CAP", "0")
    assert config.load_settings().outreach_daily_cap == 1
    monkeypatch.setenv("GHOSTCORP_OUTREACH_DAILY_CAP", "lots")
    assert config.load_settings().outreach_daily_cap == 25


def test_revenue_store_uses_supabase_only_with_url_and_service_key(tmp_path):
    db = str(tmp_path / "agency.db")
    base = config.Settings(db_path=db, revenue_store_backend="supabase",
                           supabase_url="", supabase_service_role_key="")
    store, kind = main._build_revenue_store(base)
    assert kind == "sqlite" and isinstance(store, SqliteRevenueStore)
    base.supabase_url, base.supabase_service_role_key = "https://x.supabase.co", "service-key"
    store, kind = main._build_revenue_store(base)  # constructing makes no request
    assert kind == "supabase" and isinstance(store, SupabaseRevenueStore)
    base.revenue_store_backend = "postgres"
    with pytest.raises(RuntimeError):
        main._build_revenue_store(base)


def test_queue_uses_configured_sender_or_explains_postal_address(monkeypatch):
    client = _wire(monkeypatch)
    _lead("owner@acmehvac.com")
    monkeypatch.setattr(main.settings, "sender_postal_address", "")
    r = client.post("/api/outreach/queue", headers=H, json={"now": NOW})
    assert r.status_code == 422 and "postal address is required" in r.json()["detail"]
    assert client.post("/api/outreach/plan", headers=H, json={"now": NOW}).status_code == 422
    # An explicit sender in the body still works without configuration.
    body = _queue(client, sender={"business_name": "Ghost Corp", "postal_address": ADDRESS})
    assert len(body["enqueued"]) == 1
    monkeypatch.setattr(main.settings, "sender_postal_address", ADDRESS)
    pending = client.get("/api/outreach/queue", headers=H).json()["pending"]
    assert ADDRESS in pending[0]["footer"]


def test_daily_cap_counts_drafts_already_queued_today(monkeypatch):
    client = _wire(monkeypatch)
    monkeypatch.setattr(main.settings, "outreach_daily_cap", 1)
    _lead("owner@acmehvac.com")
    _lead("info@bobsplumbing.com", name="Bob's Plumbing", key="osm:2")
    first = _queue(client, daily_cap=200)  # a request can never raise the configured cap
    assert len(first["enqueued"]) == 1 and first["daily_cap"]["cap"] == 1
    second = _queue(client)
    assert second["enqueued"] == [] and second["daily_cap"]["remaining"] == 0


# --------------------------------------------------------------------------
# Queue -> approve -> Gmail draft payload
# --------------------------------------------------------------------------

def test_queue_approve_and_gmail_draft_payload_decodes(monkeypatch):
    client = _wire(monkeypatch)
    lead_id = _lead("owner@acmehvac.com")
    queued = _queue(client)
    assert queued["store"] == "sqlite" and queued["outbound_contact"] == "disabled"
    touch_id = queued["enqueued"][0]

    # The draft is a gc_agency_touches row awaiting approval.
    row = main.revenue_store.touch(touch_id)
    assert row["status"] == "awaiting_approval" and row["footer_present"] is True
    assert main.revenue_store.sequence(row["sequence_id"])["lead_id"] == lead_id

    # Not approved yet: no payload.
    r = client.post(f"/api/outreach/approved/{touch_id}/gmail-draft-payload", headers=H,
                    json={"from_addr": OWNER_GMAIL})
    assert r.status_code == 409

    pending = _approve_all(client)
    assert main.revenue_store.touch(touch_id)["status"] == "approved"
    export = client.get("/api/outreach/approved", headers=H).json()
    assert export["count"] == 1 and export["approved"][0]["sendable_now"] is True

    r = client.post(f"/api/outreach/approved/{touch_id}/gmail-draft-payload", headers=H,
                    json={"from_addr": OWNER_GMAIL})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["gmail_endpoint"] == "users.drafts.create"
    assert body["creates_gmail_draft"] is False and body["outbound_contact"] == "disabled"
    raw = base64.urlsafe_b64decode(body["payload"]["message"]["raw"])
    msg = email.message_from_bytes(raw)
    assert msg["To"] == "owner@acmehvac.com" and msg["From"] == OWNER_GMAIL
    assert msg["Subject"] == pending[0]["subject"]
    assert msg["List-Unsubscribe"] == f"<mailto:{OWNER_GMAIL}?subject=unsubscribe>"
    text = msg.get_payload(decode=True).decode("utf-8")
    assert ADDRESS in text and 'Reply "stop"' in text
    # Still approved, not sent: building a payload records nothing as sent.
    assert main.revenue_store.touch(touch_id)["status"] == "approved"


def test_payload_refused_for_suppressed_recipient_and_bad_from(monkeypatch):
    client = _wire(monkeypatch)
    _lead("owner@acmehvac.com")
    touch_id = _queue(client)["enqueued"][0]
    _approve_all(client)
    r = client.post(f"/api/outreach/approved/{touch_id}/gmail-draft-payload", headers=H,
                    json={"from_addr": "not an address"})
    assert r.status_code == 422
    main.store.suppress("owner@acmehvac.com", "opt_out")
    r = client.post(f"/api/outreach/approved/{touch_id}/gmail-draft-payload", headers=H,
                    json={"from_addr": OWNER_GMAIL})
    assert r.status_code == 409 and "suppressed" in r.json()["detail"]


def _export(client, **params):
    r = client.get("/api/outreach/approved", headers=H, params=params)
    assert r.status_code == 200, r.text
    return {e["draft"]["email"]: e for e in r.json()["approved"]}


def test_export_checks_each_draft_directly_not_a_capped_lead_listing(monkeypatch):
    client = _wire(monkeypatch)
    _lead("owner@acmehvac.com")
    _lead("info@bobsplumbing.com", name="Bob's Plumbing", key="osm:2")
    _lead("hi@carlselectric.com", name="Carl's Electric", key="osm:3")
    _queue(client)
    _approve_all(client)
    assert all(e["sendable_now"] for e in _export(client).values())
    main.store.suppress("owner@acmehvac.com", "opt_out")
    main.store.suppress_prospect("osm:2", "owner request")
    # The lead listing no longer contains these leads (as if past a cap):
    # the export must still find their suppressions.
    real_leads = main.store.leads
    monkeypatch.setattr(main.store, "leads", lambda limit=5000: [])
    try:
        export = _export(client)
    finally:
        monkeypatch.setattr(main.store, "leads", real_leads)
    assert export["owner@acmehvac.com"]["sendable_now"] is False
    assert "suppressed" in export["owner@acmehvac.com"]["problem"]
    assert export["info@bobsplumbing.com"]["sendable_now"] is False
    assert export["hi@carlselectric.com"]["sendable_now"] is True
    # Domain suppressions and known bounces passed by the owner apply too.
    export = _export(client, domain=["carlselectric.com"])
    assert export["hi@carlselectric.com"]["sendable_now"] is False
    export = _export(client, known_bounce=["hi@carlselectric.com"])
    assert "known_bounce" in export["hi@carlselectric.com"]["problem"]
    carl = export["hi@carlselectric.com"]["queue_id"]
    r = client.post(f"/api/outreach/approved/{carl}/gmail-draft-payload", headers=H,
                    json={"from_addr": OWNER_GMAIL, "domain_suppressions": ["@carlselectric.com"]})
    assert r.status_code == 409 and "suppressed" in r.json()["detail"]


def test_export_treats_a_recorded_bounce_reply_as_known_bounce(monkeypatch):
    client = _wire(monkeypatch)
    lead_id = _lead("owner@acmehvac.com")
    _queue(client)
    _approve_all(client)
    main.revenue_store.record_reply(lead_id, "mailer-daemon@googlemail.com", "Undeliverable",
                                    "Delivery failed", "bounce", 0.99)
    # The reply also stopped the sequence, which cancels the approved touch;
    # the bounce check itself is exercised through the helper.
    suppressions, bounces = main._send_time_checks(
        [{"lead_id": lead_id, "email": "owner@acmehvac.com", "prospect_key": "osm:1"}])
    assert bounces == ["owner@acmehvac.com"]
    assert suppressions["emails"] == set() and suppressions["domains"] == set()


def test_approval_without_local_queue_record_needs_reviewed_hash(monkeypatch):
    client = _wire(monkeypatch)
    _lead("owner@acmehvac.com")
    touch_id = _queue(client)["enqueued"][0]
    d = client.get("/api/outreach/queue", headers=H).json()["pending"][0]
    assert d["integrity"] == "ok"
    main.pipeline_state.conn.execute("DELETE FROM gc_pipeline_touch_meta")  # e.g. a fresh host
    d = client.get("/api/outreach/queue", headers=H).json()["pending"][0]
    assert d["integrity"] == "unverified" and d["email"] == "owner@acmehvac.com"
    r = client.post(f"/api/outreach/queue/{touch_id}/approve", headers=H, json={"approved_by": "Owner"})
    assert r.status_code == 422
    r = client.post(f"/api/outreach/queue/{touch_id}/approve", headers=H,
                    json={"approved_by": "Owner", "expected_hash": d["content_hash"]})
    assert r.status_code == 200
    r = client.post(f"/api/outreach/approved/{touch_id}/gmail-draft-payload", headers=H,
                    json={"from_addr": OWNER_GMAIL})
    assert r.status_code == 200


def test_footer_is_recovered_from_the_stored_body():
    body = "Hi\n\nText\n\n--\nGhost Corp\n" + ADDRESS
    assert footer_from_body(body) == "--\nGhost Corp\n" + ADDRESS
    assert footer_from_body("no footer here") == ""


# --------------------------------------------------------------------------
# Reply ingest
# --------------------------------------------------------------------------

def test_stop_reply_suppresses_lead_and_next_queue_skips_it(monkeypatch):
    client = _wire(monkeypatch)
    a = _lead("owner@acmehvac.com")
    b = _lead("info@bobsplumbing.com", name="Bob's Plumbing", key="osm:2")
    _queue(client)
    touches = _approve_all(client)
    assert {t["lead_id"] for t in touches} == {a, b}
    by_lead = {t["lead_id"]: t for t in touches}
    _mark_sent(client, by_lead[a]["id"], 1)
    _mark_sent(client, by_lead[b]["id"], 2)

    result = _ingest(client, [_reply("in-1", "thread1", "owner@acmehvac.com",
                                     "Please stop emailing me.")])
    assert len(result["processed"]) == 1
    item = result["processed"][0]
    assert item["label"] == "stop" and item["lead_id"] == a and item["suppressed"] is True
    assert item["match_method"] == "thread"
    assert result["booking_drafts"] == []
    assert main.store.is_suppressed("owner@acmehvac.com")
    assert a in main.revenue_store.blocked_lead_ids()

    # Touch 2 is due for both, but only the lead that did not opt out is queued.
    later = _queue(client, now=LATER)
    assert len(later["enqueued"]) == 1
    queued = main.approval_queue.get(later["enqueued"][0])
    assert queued["lead_id"] == b and queued["touch_number"] == 2


def test_touch_two_is_planned_only_after_mark_sent_and_its_gap(monkeypatch):
    client = _wire(monkeypatch)
    lead = _lead("owner@acmehvac.com")
    _queue(client)
    [touch] = _approve_all(client)
    thursday = "2026-12-31T15:00:00+00:00"   # 3 business days after Monday the 28th
    # Approved but not recorded as sent: still in flight, nothing new is planned.
    assert _queue(client, now=thursday)["enqueued"] == []
    _mark_sent(client, touch["id"], 1)
    # Recorded sent on Monday: touch 2 is not due on Wednesday ...
    assert _queue(client, now="2026-12-30T15:00:00+00:00")["enqueued"] == []
    # ... and is planned on Thursday, as touch 2 of the same lead.
    later = _queue(client, now=thursday)
    assert len(later["enqueued"]) == 1
    queued = main.approval_queue.get(later["enqueued"][0])
    assert queued["lead_id"] == lead and queued["touch_number"] == 2
    assert queued["status"] == "awaiting_approval"


def test_reply_to_a_touch_not_recorded_as_sent_stays_unmatched(monkeypatch):
    client = _wire(monkeypatch)
    _lead("owner@acmehvac.com")
    _queue(client)
    _approve_all(client)  # approved, but the owner never recorded sending it
    result = _ingest(client, [_reply("in-1", "t-x", "owner@acmehvac.com", "stop")])
    assert result["processed"] == [] and result["unmatched"] == 1
    assert not main.store.is_suppressed("owner@acmehvac.com")


def test_own_mail_is_skipped(monkeypatch):
    client = _wire(monkeypatch)
    _sent_lead(client)
    own = _reply("in-own", "thread1", OWNER_GMAIL, "following up", subject="Free scan")
    sent = dict(_reply("in-sent", "thread1", "owner@acmehvac.com", "stop"), labelIds=["SENT"])
    result = _ingest(client, [own, sent])
    assert result["processed"] == [] and result["skipped_own"] == 2


def test_interested_reply_booking_draft_then_deal_to_won_and_invoice(monkeypatch):
    client = _wire(monkeypatch)
    lead_id, _ = _sent_lead(client)
    result = _ingest(client, [_reply("in-2", "thread1", "owner@acmehvac.com",
                                     "Yes, I'm interested. Can you show me a demo?")])
    assert result["processed"][0]["label"] == "interested"
    assert result["warnings"] == []
    draft = result["booking_drafts"][0]
    assert BOOKING in draft["draft"] and "Ghost Corp" in draft["draft"]
    assert "{BOOKING_LINK}" not in draft["draft"] and "{SENDER_NAME}" not in draft["draft"]
    assert draft["sends_anything"] is False and draft["status"] == "awaiting_owner_approval"
    assert draft["to"] == "owner@acmehvac.com"

    r = client.post("/api/deals", headers=H, json={"lead_id": lead_id})
    assert r.status_code == 200, r.text
    deal = r.json()["deal"]
    assert r.json()["created"] is True and deal["stage"] == "replied"
    assert deal["package"] == "AI Front Desk" and deal["upfront_usd"] == 299
    again = client.post("/api/deals", headers=H, json={"lead_id": lead_id}).json()
    assert again["created"] is False and again["deal"]["id"] == deal["id"]

    # Skipping stages is refused by the stage machine.
    assert client.post(f"/api/deals/{deal['id']}/advance", headers=H,
                       json={"to_stage": "won"}).status_code == 422
    assert client.post(f"/api/deals/{deal['id']}/invoice-draft", headers=H,
                       json={}).status_code == 422  # not won yet
    for stage in ("demo_booked", "proposal_sent", "won"):
        r = client.post(f"/api/deals/{deal['id']}/advance", headers=H, json={"to_stage": stage})
        assert r.status_code == 200, r.text
        assert r.json()["deal"]["stage"] == stage
    assert main.revenue_store.deal(deal["id"])["won_at"]

    r = client.post(f"/api/deals/{deal['id']}/invoice-draft", headers=H, json={})
    assert r.status_code == 200, r.text
    inv = r.json()
    assert inv["created"] is True and inv["invoice"]["amount_usd"] == 448
    assert inv["invoice"]["checkout_url"] == "" and inv["invoice"]["charges_anything"] is False
    stored = main.revenue_store.invoice(inv["invoice_id"])
    assert stored["amount_usd"] == 448 and stored["status"] == "draft"
    repeat = client.post(f"/api/deals/{deal['id']}/invoice-draft", headers=H, json={}).json()
    assert repeat["created"] is False and repeat["invoice_id"] == inv["invoice_id"]

    funnel = client.get("/api/revenue/funnel", headers=H).json()
    counts = {f["stage"]: f["deal_count"] for f in funnel["funnel"]}
    assert counts["won"] == 1 and funnel["sending_paused"] is False


def test_booking_placeholder_kept_with_warning_when_url_unset(monkeypatch):
    client = _wire(monkeypatch)
    monkeypatch.setattr(main.settings, "booking_url", "")
    _sent_lead(client)
    result = _ingest(client, [_reply("in-3", "thread1", "owner@acmehvac.com",
                                     "Sounds good, tell me more about pricing")])
    draft = result["booking_drafts"][0]
    assert "{BOOKING_LINK}" in draft["draft"] and "Ghost Corp" in draft["draft"]
    assert any("GHOSTCORP_BOOKING_URL" in w for w in result["warnings"])


def test_ingesting_the_same_messages_twice_is_idempotent(monkeypatch):
    client = _wire(monkeypatch)
    _sent_lead(client)
    messages = [_reply("in-4", "thread1", "owner@acmehvac.com", "Yes please, send the scan")]
    first = _ingest(client, messages)
    second = _ingest(client, messages)
    assert len(first["processed"]) == 1 and len(first["booking_drafts"]) == 1
    assert second["processed"] == [] and second["booking_drafts"] == []
    assert second["skipped_processed"] == 1
    replies = main.revenue_store.conn.execute("SELECT COUNT(*) FROM gc_agency_replies").fetchone()[0]
    assert replies == 1


def test_deal_routes_validate_inputs(monkeypatch):
    client = _wire(monkeypatch)
    assert client.post("/api/deals", headers=H, json={"lead_id": 99}).status_code == 404
    lead_id = _lead("owner@acmehvac.com")
    assert client.post("/api/deals", headers=H,
                       json={"lead_id": lead_id, "package": "Gold Plan"}).status_code == 422
    assert client.post("/api/deals", headers=H,
                       json={"lead_id": lead_id, "stage": "won"}).status_code == 422
    assert client.post("/api/deals/99/advance", headers=H,
                       json={"to_stage": "lost", "lost_reason": "x"}).status_code == 404
    deal = client.post("/api/deals", headers=H, json={"lead_id": lead_id}).json()["deal"]
    assert client.post(f"/api/deals/{deal['id']}/advance", headers=H,
                       json={"to_stage": "lost"}).status_code == 422  # reason required
    r = client.post(f"/api/deals/{deal['id']}/advance", headers=H,
                    json={"to_stage": "lost", "lost_reason": "went with a cousin"})
    assert r.status_code == 200 and r.json()["deal"]["lost_reason"] == "went with a cousin"


# --------------------------------------------------------------------------
# Sending-health brake
# --------------------------------------------------------------------------

def _events(day, sent, opt_outs):
    at = f"{day}T12:00:00+00:00"
    return ([{"kind": "email_sent", "at": at}] * sent + [{"kind": "opt_out", "at": at}] * opt_outs)


def test_opt_out_rollup_pauses_queue_until_owner_resumes(monkeypatch):
    client = _wire(monkeypatch)
    _lead("owner@acmehvac.com")
    r = client.post("/api/revenue/rollup", headers=H,
                    json={"events": _events("2026-12-27", 100, 2), "day": "2026-12-27"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["should_pause_sending"] is True and body["sending_paused"] is True
    assert any(f["code"] == "opt_out_rate_high" for f in body["health_flags"])
    assert body["metrics"]["opt_outs"] == 2 and body["metrics"]["emails_sent"] == 100

    r = client.post("/api/outreach/queue", headers=H, json={"now": NOW})
    assert r.status_code == 423
    detail = r.json()["detail"]
    assert any(f["code"] == "opt_out_rate_high" for f in detail["health_flags"])
    assert main.revenue_store.list_touches() == []
    assert client.get("/api/revenue/funnel", headers=H).json()["sending_paused"] is True

    assert client.post("/api/outreach/resume", headers=H, json={"resumed_by": ""}).status_code == 422
    r = client.post("/api/outreach/resume", headers=H,
                    json={"resumed_by": "Owner", "note": "list cleaned"})
    assert r.status_code == 200 and r.json()["resumed"] is True
    logged = main.store.conn.execute(
        "SELECT detail FROM audit_log WHERE action='outreach_sending_resumed'").fetchall()
    assert len(logged) == 1 and "by=admin-token:Owner" in logged[0][0]

    assert len(_queue(client)["enqueued"]) == 1
    again = client.post("/api/outreach/resume", headers=H, json={"resumed_by": "Owner"}).json()
    assert again["was_paused"] is False


def test_pause_survives_loss_of_local_state_and_blocks_gmail_payload(monkeypatch):
    client = _wire(monkeypatch)
    _lead("owner@acmehvac.com")
    touch_id = _queue(client)["enqueued"][0]
    _approve_all(client)
    client.post("/api/revenue/rollup", headers=H,
                json={"events": _events("2026-12-27", 50, 1), "day": "2026-12-27"})
    main.pipeline_state.conn.execute("DELETE FROM gc_pipeline_control")
    # Derived from the stored metrics row: still paused.
    assert client.post("/api/outreach/queue", headers=H, json={"now": NOW}).status_code == 423
    r = client.post(f"/api/outreach/approved/{touch_id}/gmail-draft-payload", headers=H,
                    json={"from_addr": OWNER_GMAIL})
    assert r.status_code == 423


def test_healthy_rollup_does_not_pause(monkeypatch):
    client = _wire(monkeypatch)
    _lead("owner@acmehvac.com")
    r = client.post("/api/revenue/rollup", headers=H,
                    json={"events": _events("2026-12-27", 100, 0), "day": "2026-12-27"})
    assert r.json()["should_pause_sending"] is False
    assert len(_queue(client)["enqueued"]) == 1
    bad = client.post("/api/revenue/rollup", headers=H,
                      json={"events": [{"kind": "teleport", "at": "2026-12-27"}], "day": "2026-12-27"})
    assert bad.status_code == 422


# --------------------------------------------------------------------------
# Supabase mode wiring (fake PostgREST, no network)
# --------------------------------------------------------------------------

class FakePostgrest:
    """A tiny in-memory PostgREST: eq./in./not.in./is. filters, order,
    limit/offset, inserts with defaults, unique checks (409) and PATCH."""

    UNIQUE = {"gc_agency_touches": [("sequence_id", "touch_number")]}

    def __init__(self):
        self.tables = {}
        self.ids = itertools.count(1)
        self.calls = []

    @staticmethod
    def _now():
        return datetime.now(timezone.utc).isoformat()

    def _match(self, row, col, cond):
        value = row.get(col)
        negate = cond.startswith("not.")
        if negate:
            cond = cond[4:]
        op, _, arg = cond.partition(".")
        if op == "eq":
            ok = str(value).lower() == arg.lower() if isinstance(value, bool) else str(value) == arg
        elif op == "in":
            ok = str(value) in arg.strip("()").split(",")
        elif op == "is":
            ok = {"true": value is True, "false": value is False, "null": value is None}[arg]
        else:
            raise AssertionError(f"unsupported filter {cond}")
        return ok != negate

    def request(self, method, url, params=None, headers=None, json=None, timeout=None):
        full = httpx.URL(url, params=params) if params is not None else httpx.URL(url)
        table = full.path.rsplit("/", 1)[-1]
        query = dict(full.params)
        self.calls.append((method, table, query))
        rows = self.tables.setdefault(table, [])
        special = {"select", "order", "limit", "offset", "on_conflict"}
        filters = {k: v for k, v in query.items() if k not in special}
        if method == "POST":
            now = self._now()
            row = {"id": next(self.ids), "created_at": now, "updated_at": now, **json}
            if table == "gc_agency_sequences":
                row.setdefault("stop_reason", "")
                row.setdefault("started_at", now)
                if any(r["lead_id"] == row["lead_id"] and r["status"] == "active" for r in rows):
                    return httpx.Response(409, json={"message": "duplicate"},
                                          request=httpx.Request(method, url))
            if table == "gc_agency_touches":
                row.update({"approved_by": None, "approved_at": None, "sent_at": None,
                            "provider_message_id": None})
                row.update(json)
            for cols in self.UNIQUE.get(table, []):
                if any(all(r[c] == row[c] for c in cols) for r in rows):
                    return httpx.Response(409, json={"message": "duplicate"},
                                          request=httpx.Request(method, url))
            rows.append(row)
            return httpx.Response(201, json=[dict(row)], request=httpx.Request(method, url))
        matched = [r for r in rows if all(self._match(r, c, v) for c, v in filters.items())]
        if method == "PATCH":
            for r in matched:
                r.update(json)
            return httpx.Response(200, json=[dict(r) for r in matched],
                                  request=httpx.Request(method, url))
        if method == "GET":
            for key in reversed((query.get("order") or "").split(",")):
                if key:
                    col, _, direction = key.partition(".")
                    matched.sort(key=lambda r: (r.get(col) is None, r.get(col)),
                                 reverse=direction == "desc")
            offset = int(query.get("offset", 0))
            limit = int(query.get("limit", 10**9))
            return httpx.Response(200, json=[dict(r) for r in matched[offset:offset + limit]],
                                  request=httpx.Request(method, url))
        raise AssertionError(f"unexpected {method}")


def test_supabase_mode_queue_and_approve_write_gc_agency_touches(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("no real httpx.Client may be created")
    monkeypatch.setattr(httpx, "Client", refuse)
    fake = FakePostgrest()
    revenue = SupabaseRevenueStore("https://project.supabase.co", "service-role-test-key", client=fake)
    client = _wire(monkeypatch, revenue=revenue)
    lead_id = _lead("owner@acmehvac.com")

    queued = _queue(client)
    assert len(queued["enqueued"]) == 1
    touches = fake.tables["gc_agency_touches"]
    assert len(touches) == 1 and touches[0]["status"] == "awaiting_approval"
    assert touches[0]["footer_present"] is True
    assert fake.tables["gc_agency_sequences"][0]["lead_id"] == lead_id
    assert _queue(client)["enqueued"] == []  # the stored touch blocks a second draft

    _approve_all(client)
    assert touches[0]["status"] == "approved" and touches[0]["approved_by"] == "admin-token:Owner"
    export = client.get("/api/outreach/approved", headers=H).json()
    assert export["count"] == 1 and export["approved"][0]["sendable_now"] is True
    methods = {m for m, _, _ in fake.calls}
    assert methods <= {"GET", "POST", "PATCH"}
    # gc_agency_deals is read (GET only) so leads with an open deal are never cold-planned.
    assert {t for _, t, _ in fake.calls} <= {"gc_agency_sequences", "gc_agency_touches",
                                             "gc_agency_replies", "gc_agency_metrics_daily",
                                             "gc_agency_deals"}
    assert {m for m, t, _ in fake.calls if t == "gc_agency_deals"} <= {"GET"}


def test_approval_requires_the_configured_postal_address_in_the_footer(monkeypatch):
    client = _wire(monkeypatch)
    _lead("owner@acmehvac.com")
    _queue(client)
    [d] = client.get("/api/outreach/queue", headers=H).json()["pending"]
    url = f"/api/outreach/queue/{d['id']}/approve"
    body = {"approved_by": "Owner", "expected_hash": d["content_hash"]}
    # Address unset at approval time: refused, fail closed.
    monkeypatch.setattr(main.settings, "sender_postal_address", "")
    r = client.post(url, headers=H, json=body)
    assert r.status_code == 422 and "postal address" in r.json()["detail"]
    # A different configured address than the one in the footer: refused.
    monkeypatch.setattr(main.settings, "sender_postal_address", "PO Box 12, Connersville, IN 47331")
    r = client.post(url, headers=H, json=body)
    assert r.status_code == 422 and "postal address" in r.json()["detail"]
    assert main.revenue_store.touch(d["id"])["status"] == "awaiting_approval"
    monkeypatch.setattr(main.settings, "sender_postal_address", ADDRESS)
    assert client.post(url, headers=H, json=body).status_code == 200
    # If the configured address changes after approval, the export and the
    # Gmail payload stop treating the draft as sendable.
    monkeypatch.setattr(main.settings, "sender_postal_address", "PO Box 12, Connersville, IN 47331")
    [item] = client.get("/api/outreach/approved", headers=H).json()["approved"]
    assert item["sendable_now"] is False and "postal address" in item["problem"]
    r = client.post(f"/api/outreach/approved/{d['id']}/gmail-draft-payload", headers=H,
                    json={"from_addr": OWNER_GMAIL})
    assert r.status_code == 409 and "postal address" in r.json()["detail"]


def test_planning_day_is_indiana_local_holiday_aware_and_validated(monkeypatch):
    client = _wire(monkeypatch)
    _lead("owner@acmehvac.com")
    for route in ("/api/outreach/plan", "/api/outreach/queue"):
        r = client.post(route, headers=H, json={"now": "next tuesday"})
        assert r.status_code == 422 and "ISO" in r.json()["detail"], route
        r = client.post(route, headers=H, json={"now": "2026-02-30"})
        assert r.status_code == 422, route
    # New Year's Day (observed federal holiday): nothing is planned.
    assert _queue(client, now="2027-01-01T15:00:00+00:00")["enqueued"] == []
    # 03:00 UTC on Tuesday the 29th is still Monday the 28th in Indiana.
    queued = _queue(client, now="2026-12-29T03:00:00Z")
    [touch_id] = queued["enqueued"]
    assert main.approval_queue.get(touch_id)["planned_for"] == "2026-12-28"
    assert main.pipeline_state.queued_on("2026-12-28") == 1


# --------------------------------------------------------------------------
# A warm lead (open deal / promoted inbound request) gets no cold touches
# --------------------------------------------------------------------------

def _touch_two_pending(client):
    lead_id, first = _sent_lead(client)
    queued = _queue(client, now=LATER)
    assert len(queued["enqueued"]) == 1
    pending = client.get("/api/outreach/queue", headers=H).json()["pending"]
    assert [d["touch_number"] for d in pending] == [2]
    return lead_id, pending[0]


def test_promotion_stops_the_cold_sequence_and_cancels_touch_two(monkeypatch):
    from app import inbound_pipeline as ip
    client = _wire(monkeypatch)
    lead_id, touch2 = _touch_two_pending(client)
    row = {"id": 41, "contact_email": "owner@acmehvac.com", "business_name": "Acme HVAC",
           "website_url": "https://acmehvac.com", "package": "AI Website",
           "consent_recorded": True}
    result = ip.promote_to_deal(main.revenue_store, main.store, row)
    assert result["created"] is True and result["lead_id"] == lead_id
    assert result["sequence_stopped"] is not None
    seq_row = main.revenue_store.sequence(result["sequence_stopped"])
    assert seq_row["status"] == "stopped" and seq_row["stop_reason"] == "inbound_promoted"
    assert main.revenue_store.touch(touch2["id"])["status"] == "cancelled"
    r = client.post(f"/api/outreach/queue/{touch2['id']}/approve", headers=H,
                    json={"approved_by": "Owner", "expected_hash": touch2["content_hash"]})
    assert r.status_code == 409
    assert _queue(client, now=LATER)["enqueued"] == []  # never re-planned
    # Promoting again changes nothing (no active sequence left).
    assert ip.promote_to_deal(main.revenue_store, main.store, row)["sequence_stopped"] is None


def test_approve_refuses_a_cold_touch_for_a_lead_with_an_open_deal(monkeypatch):
    client = _wire(monkeypatch)
    lead_id, touch2 = _touch_two_pending(client)
    # A deal opened without stopping the sequence (e.g. by another host or an
    # older code path) still blocks approval of the pending cold touch.
    deal_id = main.revenue_store.upsert_deal(lead_id, "replied", "AI Website", 499, 0)
    r = client.post(f"/api/outreach/queue/{touch2['id']}/approve", headers=H,
                    json={"approved_by": "Owner", "expected_hash": touch2["content_hash"]})
    assert r.status_code == 409 and "open deal" in r.text
    assert main.revenue_store.touch(touch2["id"])["status"] == "awaiting_approval"
    # Once the deal is lost, the cold touch could be approved again.
    main.revenue_store.set_deal_stage(deal_id, "lost", "no budget")
    r = client.post(f"/api/outreach/queue/{touch2['id']}/approve", headers=H,
                    json={"approved_by": "Owner", "expected_hash": touch2["content_hash"]})
    assert r.status_code == 200, r.text


def test_approved_cold_touch_is_not_sendable_once_the_lead_has_an_open_deal(monkeypatch):
    client = _wire(monkeypatch)
    lead_id = _lead("owner@acmehvac.com")
    _queue(client)
    touch = _approve_all(client)[0]
    main.revenue_store.upsert_deal(lead_id, "replied", "AI Website", 499, 0)
    export = client.get("/api/outreach/approved", headers=H).json()
    assert export["approved"][0]["sendable_now"] is False
    assert "open deal" in export["approved"][0]["problem"]
    r = client.post(f"/api/outreach/approved/{touch['id']}/gmail-draft-payload", headers=H,
                    json={"from_addr": OWNER_GMAIL})
    assert r.status_code == 409 and "open deal" in r.text


def test_deal_route_stops_the_leads_cold_sequence(monkeypatch):
    client = _wire(monkeypatch)
    lead_id, touch2 = _touch_two_pending(client)
    r = client.post("/api/deals", headers=H, json={"lead_id": lead_id, "package": "AI Website"})
    assert r.status_code == 200, r.text
    stopped = r.json()["sequence_stopped"]
    assert main.revenue_store.sequence(stopped)["stop_reason"] == "deal_opened"
    assert main.revenue_store.touch(touch2["id"])["status"] == "cancelled"


def test_supabase_stop_active_sequence_for_lead_cancels_unsent_touches():
    fake = FakePostgrest()
    revenue = SupabaseRevenueStore("https://project.supabase.co", "service-role-test-key", client=fake)
    seq_id = revenue.start_sequence(9)
    fake.tables["gc_agency_touches"] = [{"id": 900, "sequence_id": seq_id, "touch_number": 2,
                                         "status": "awaiting_approval"}]
    assert revenue.stop_active_sequence_for_lead(9, "inbound_promoted") == seq_id
    assert revenue.sequence(seq_id)["stop_reason"] == "inbound_promoted"
    assert fake.tables["gc_agency_touches"][0]["status"] == "cancelled"
    assert revenue.stop_active_sequence_for_lead(9, "inbound_promoted") is None


# --------------------------------------------------------------------------
# Approval pins the hash before the store records the approval
# --------------------------------------------------------------------------

class _PinFailsOnce(PipelineState):
    def __init__(self):
        super().__init__(":memory:")
        self.failures = 1

    def pin_approval(self, touch_id, approval_hash):
        if self.failures:
            self.failures -= 1
            from app.pipeline_state import PipelineStateUnavailable
            raise PipelineStateUnavailable("pipeline state is down (test)")
        super().pin_approval(touch_id, approval_hash)


def test_pin_failure_leaves_the_touch_pending_and_a_retry_approves_it(monkeypatch):
    client = _wire(monkeypatch)
    state = _PinFailsOnce()
    monkeypatch.setattr(main, "pipeline_state", state)
    monkeypatch.setattr(main, "approval_queue", StoreApprovalQueue(
        main.revenue_store, state, lambda: main.store,
        postal_address=lambda: main.settings.sender_postal_address))
    _lead("owner@acmehvac.com")
    _queue(client)
    draft = client.get("/api/outreach/queue", headers=H).json()["pending"][0]
    body = {"approved_by": "Owner", "expected_hash": draft["content_hash"]}
    r = client.post(f"/api/outreach/queue/{draft['id']}/approve", headers=H, json=body)
    assert r.status_code == 503
    assert main.revenue_store.touch(draft["id"])["status"] == "awaiting_approval"
    assert state.touch_meta(draft["id"])["approval_hash"] == ""
    r = client.post(f"/api/outreach/queue/{draft['id']}/approve", headers=H, json=body)
    assert r.status_code == 200, r.text
    assert main.revenue_store.touch(draft["id"])["status"] == "approved"
    assert state.touch_meta(draft["id"])["approval_hash"] == r.json()["draft"]["approval_hash"]
    export = client.get("/api/outreach/approved", headers=H).json()
    assert export["approved"][0]["sendable_now"] is True


def test_approved_touch_without_a_pinned_hash_can_be_repinned_once(monkeypatch):
    client = _wire(monkeypatch)
    _lead("owner@acmehvac.com")
    _queue(client)
    draft = client.get("/api/outreach/queue", headers=H).json()["pending"][0]
    # Approved by an older host that never pinned the hash.
    main.revenue_store.approve_touch(draft["id"], "Old Host Owner", postal_address=ADDRESS)
    export = client.get("/api/outreach/approved", headers=H).json()
    assert export["approved"][0]["sendable_now"] is False
    wrong = client.post(f"/api/outreach/queue/{draft['id']}/approve", headers=H,
                        json={"approved_by": "Owner", "expected_hash": "0" * 64})
    assert wrong.status_code == 409
    assert main.pipeline_state.touch_meta(draft["id"])["approval_hash"] == ""
    r = client.post(f"/api/outreach/queue/{draft['id']}/approve", headers=H,
                    json={"approved_by": "Owner", "expected_hash": draft["content_hash"]})
    assert r.status_code == 200, r.text
    out = r.json()["draft"]
    assert out["repinned"] is True and out["approved_by"] == "Old Host Owner"
    assert main.revenue_store.touch(draft["id"])["approved_by"] == "Old Host Owner"
    export = client.get("/api/outreach/approved", headers=H).json()
    assert export["approved"][0]["sendable_now"] is True
    again = client.post(f"/api/outreach/queue/{draft['id']}/approve", headers=H,
                        json={"approved_by": "Owner", "expected_hash": draft["content_hash"]})
    assert again.status_code == 409  # already approved AND pinned


class _NoFullScans(PipelineState):
    def processed_ids(self):
        raise AssertionError("ingestion must not scan every processed id")

    def sent_threads(self, thread_ids=None):
        if thread_ids is None:
            raise AssertionError("ingestion must not scan every sent thread")
        self.thread_lookups = getattr(self, "thread_lookups", []) + [sorted(thread_ids)]
        return super().sent_threads(thread_ids=thread_ids)


def test_reply_ingest_looks_up_only_the_batch_ids_and_threads(monkeypatch):
    client = _wire(monkeypatch)
    state = _NoFullScans(":memory:")
    monkeypatch.setattr(main, "pipeline_state", state)
    monkeypatch.setattr(main, "approval_queue", StoreApprovalQueue(
        main.revenue_store, state, lambda: main.store,
        postal_address=lambda: main.settings.sender_postal_address))
    lead_id, _ = _sent_lead(client)
    msgs = [_reply("in-1", "thread1", "Owner <owner@acmehvac.com>", "Yes, interested!"),
            _reply("in-2", "thread-other", "someone@else.example", "hello")]
    first = _ingest(client, msgs)
    assert [p["message_id"] for p in first["processed"]] == ["in-1"]
    assert first["processed"][0]["match_method"] == "thread"
    assert state.thread_lookups[-1] == ["thread-other", "thread1"]
    again = _ingest(client, msgs)
    assert again["processed"] == [] and again["skipped_processed"] >= 1


def test_supabase_revenue_store_full_scans_raise_past_the_cap(monkeypatch):
    from app import revenue_store as rs
    monkeypatch.setattr(rs, "_PAGE", 5)
    monkeypatch.setattr(rs, "_MAX_ROWS", 10)
    fake = FakePostgrest()
    revenue = SupabaseRevenueStore("https://project.supabase.co", "service-role-test-key", client=fake)
    fake.tables["gc_agency_replies"] = [{"id": i, "lead_id": i, "from_addr": "", "label": "x"}
                                        for i in range(1, 11)]
    assert len(revenue.replies_for_planner()) == 10  # exactly at the cap is fine
    fake.tables["gc_agency_replies"].append({"id": 11, "lead_id": 11, "from_addr": "", "label": "x"})
    with pytest.raises(RuntimeError, match="more than 10 rows"):
        revenue.replies_for_planner()


# --------------------------------------------------------------------------
# One open deal per lead (migration 20261226220000 + SQLite mirror)
# --------------------------------------------------------------------------

def test_sqlite_allows_one_open_deal_per_lead(tmp_path):
    import sqlite3
    from app.revenue_store import RevenueStoreError
    revenue = SqliteRevenueStore(":memory:")
    assert revenue.one_open_deal_enforced is True
    first = revenue.upsert_deal(1, "replied", "AI Website", 499, 0)
    with pytest.raises(sqlite3.IntegrityError):
        revenue.conn.execute("INSERT INTO gc_agency_deals (lead_id, stage, created_at, updated_at)"
                             " VALUES (1, 'new', 'x', 'x')")
    revenue.set_deal_stage(first, "lost", "no budget")
    second = revenue.upsert_deal(1, "replied", "AI Website", 499, 0)
    assert second != first
    with pytest.raises(RevenueStoreError, match="another open deal"):
        revenue.set_deal_stage(first, "replied")  # reopening would make two open deals
    assert revenue.deal(first)["stage"] == "lost"
    # An older file that already holds two open deals still opens.
    path = str(tmp_path / "legacy.db")
    old = SqliteRevenueStore(path)
    old.conn.execute("DROP INDEX gc_agency_deals_one_open_per_lead")
    for _ in range(2):
        old.conn.execute("INSERT INTO gc_agency_deals (lead_id, stage, created_at, updated_at)"
                         " VALUES (5, 'new', 'x', 'x')")
    old.close()
    reopened = SqliteRevenueStore(path)
    assert reopened.one_open_deal_enforced is False
    assert reopened.open_deal_lead_ids() == {5}


class _RacingDeals(FakePostgrest):
    """Another host inserts the lead's open deal between our read and insert."""

    def request(self, method, url, params=None, headers=None, json=None, timeout=None):
        if method == "POST" and url.endswith("/gc_agency_deals"):
            self.tables.setdefault("gc_agency_deals", []).append({
                "id": 77, "lead_id": json["lead_id"], "stage": "demo_booked",
                "package": "AI Front Desk", "upfront_usd": 299, "monthly_usd": 149})
            return httpx.Response(409, json={"code": "23505", "message": "duplicate key"},
                                  request=httpx.Request(method, url))
        if method == "PATCH" and url.endswith("/gc_agency_deals") and json.get("stage") == "replied":
            return httpx.Response(409, json={"code": "23505", "message": "duplicate key"},
                                  request=httpx.Request(method, url))
        return super().request(method, url, params=params, headers=headers, json=json,
                               timeout=timeout)


def test_supabase_upsert_deal_returns_the_race_winner_unchanged():
    from app.revenue_store import RevenueStoreError
    fake = _RacingDeals()
    revenue = SupabaseRevenueStore("https://project.supabase.co", "service-role-test-key", client=fake)
    assert revenue.upsert_deal(3, "replied", "AI Website", 499, 0) == 77
    deals = fake.tables["gc_agency_deals"]
    assert len(deals) == 1 and deals[0]["stage"] == "demo_booked"  # not overwritten
    with pytest.raises(RevenueStoreError, match="another open deal"):
        revenue.set_deal_stage(77, "replied")


def test_deal_opening_routes_hold_the_process_lock(monkeypatch):
    from app import inbound_pipeline as ip
    client = _wire(monkeypatch)
    lead_id = _lead("owner@acmehvac.com")
    seen = []
    real_open = main.revenue_store.open_deal_for_lead

    def checked(lead):
        seen.append(ip.OPEN_DEAL_LOCK.locked())
        return real_open(lead)
    monkeypatch.setattr(main.revenue_store, "open_deal_for_lead", checked)
    r = client.post("/api/deals", headers=H, json={"lead_id": lead_id, "package": "AI Website"})
    assert r.status_code == 200, r.text
    assert seen and all(seen)
    assert not ip.OPEN_DEAL_LOCK.locked()


def test_one_open_deal_migration_is_additive_and_rollback_drops_only_its_index():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    up = (root / "supabase/migrations/20261226220000_revenue_one_open_deal.sql").read_text()
    down = (root / "supabase/rollback/20261226220000_revenue_one_open_deal_down.sql").read_text()
    code = "\n".join(line for line in up.splitlines() if not line.lstrip().startswith("--")).lower()
    assert "create unique index if not exists gc_agency_deals_one_open_per_lead" in code
    assert "where stage not in ('won', 'lost')" in code
    for forbidden in ("drop ", "alter table", "delete ", "update ", "truncate", "grant ", "insert "):
        assert forbidden not in code, forbidden
    down_code = [line for line in down.splitlines() if line.strip() and not line.startswith("--")]
    assert down_code == ["drop index if exists public.gc_agency_deals_one_open_per_lead;"]
    from app.revenue_store import SQLITE_ONE_OPEN_DEAL_INDEX
    assert "WHERE stage NOT IN ('won','lost')" in SQLITE_ONE_OPEN_DEAL_INDEX


# --------------------------------------------------------------------------
# Sending health over a trailing 7-day window
# --------------------------------------------------------------------------

def _day_row(day, sent=0, opt_outs=0, bounces=0):
    return {"day": day, "emails_sent": sent, "opt_outs": opt_outs, "bounces": bounces}


def test_weekend_opt_outs_pause_on_mondays_check():
    from datetime import date
    from app.revenue_pipeline import pause_state
    revenue = SqliteRevenueStore(":memory:")
    state = PipelineState(":memory:")
    revenue.upsert_metrics_day(_day_row("2027-01-08", sent=100))        # Friday
    revenue.upsert_metrics_day(_day_row("2027-01-09", opt_outs=1))      # Saturday, 0 sends
    revenue.upsert_metrics_day(_day_row("2027-01-10", opt_outs=1))      # Sunday, 0 sends
    monday = revenue.upsert_metrics_day(_day_row("2027-01-11"))         # Monday, early check
    out = pause_state(revenue, state, today=date(2027, 1, 11))
    assert out["health_flags"] == []                     # per-day flags: nothing on Monday
    assert out["window"]["totals"]["emails_sent"] == 100 and out["window"]["totals"]["opt_outs"] == 2
    assert "opt_out_rate_high" in [f["code"] for f in out["window_flags"]]
    assert out["paused"] is True
    # Each weekend day alone never flags (0 sends), which is what the window fixes.
    from app import revenue_metrics
    assert revenue_metrics.health_flags(_day_row("2027-01-09", opt_outs=1)) == []

    # The owner reviews and resumes (acknowledging Monday's row).
    state.record_control("resume", "Owner", monday, "reviewed")
    assert pause_state(revenue, state, today=date(2027, 1, 11))["paused"] is False
    # Tuesday: healthy sends; the reviewed weekend does not pause again.
    revenue.upsert_metrics_day(_day_row("2027-01-12", sent=50))
    tue = pause_state(revenue, state, today=date(2027, 1, 12))
    assert tue["paused"] is False and tue["window"]["acknowledged_through"] == "2027-01-11"
    assert tue["window"]["totals"]["opt_outs"] == 0
    # Wednesday: new opt-outs on a zero-send day pause again (2 of 150 sends).
    revenue.upsert_metrics_day(_day_row("2027-01-13", opt_outs=2))
    wed = pause_state(revenue, state, today=date(2027, 1, 13))
    assert wed["paused"] is True and wed["health_flags"] == []
    # Days older than the window no longer count.
    later = pause_state(revenue, state, today=date(2027, 1, 22))
    assert later["window"]["first_day"] == "2027-01-16" and later["window"]["totals"]["emails_sent"] == 0


def test_window_counts_a_resumed_day_again_only_if_it_was_rolled_up_after_the_resume():
    from datetime import date
    from app.revenue_pipeline import health_window
    now = {"t": "2027-01-11T10:00:00+00:00"}
    revenue = SqliteRevenueStore(":memory:", clock=lambda: datetime.fromisoformat(now["t"]))
    state = PipelineState(":memory:")
    revenue.upsert_metrics_day(_day_row("2027-01-08", sent=100))
    first = revenue.upsert_metrics_day(_day_row("2027-01-11", opt_outs=2))
    state.record_control("resume", "Owner", first, "reviewed")
    assert health_window(revenue, state, date(2027, 1, 11))["should_pause"] is False
    now["t"] = "2027-01-11T22:00:00+00:00"
    revenue.upsert_metrics_day(_day_row("2027-01-11", opt_outs=4))  # re-rolled later that day
    assert health_window(revenue, state, date(2027, 1, 11))["should_pause"] is True


def _last_monday():
    from datetime import timedelta
    from app import outreach_sequencer
    today = outreach_sequencer.local_today()
    return today - timedelta(days=today.weekday())


def _pin_today(monkeypatch, day):
    from app import revenue_pipeline
    real = revenue_pipeline.seq.local_today

    def fixed(now=None, *args, **kwargs):
        return day if now is None else real(now, *args, **kwargs)
    monkeypatch.setattr(revenue_pipeline.seq, "local_today", fixed)


def test_rollup_routes_pause_on_weekend_opt_outs(monkeypatch):
    from datetime import timedelta
    client = _wire(monkeypatch)
    monday = _last_monday()
    _pin_today(monkeypatch, monday)
    fri, sat, sun = (monday - timedelta(days=n) for n in (3, 2, 1))
    for day, sent, opt in ((fri, 100, 0), (sat, 0, 1), (sun, 0, 1)):
        main.revenue_store.upsert_metrics_day(_day_row(day.isoformat(), sent=sent, opt_outs=opt))
    # Manual rollup for Monday with no events yet.
    r = client.post("/api/revenue/rollup", headers=H, json={"events": [], "day": monday.isoformat()})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["health_flags"] == [] and body["should_pause_sending"] is True
    assert body["window"]["totals"] == {"emails_sent": 100, "replies": 0, "positive_replies": 0,
                                        "bounces": 0, "opt_outs": 2}
    assert body["sending_paused"] is True
    assert "window:opt_out_rate_high" in main.pipeline_state.last_control()["detail"]
    assert client.post("/api/outreach/queue", headers=H, json={"now": NOW}).status_code == 423
    state = client.get("/api/outreach/pause-state", headers=H).json()
    assert state["paused"] is True and state["health_flags"] == []
    assert "opt_out_rate_high" in [f["code"] for f in state["window_flags"]]
    r = client.post("/api/outreach/resume", headers=H, json={"resumed_by": "Owner", "note": "ok"})
    assert "opt_out_rate_high" in [f["code"] for f in r.json()["acknowledged_window_flags"]]

    # The derived rollup (/api/revenue/rollup/auto) decides the same way.
    main.pipeline_state.conn.execute("DELETE FROM gc_pipeline_control")
    r = client.post("/api/revenue/rollup/auto", headers=H, json={"day": monday.isoformat()})
    assert r.status_code == 200, r.text
    auto = r.json()
    assert auto["day_should_pause_sending"] is False and auto["should_pause_sending"] is True
    assert auto["sending_paused"] is True
    assert main.pipeline_state.last_control()["actor"] == "revenue_rollup_auto"
