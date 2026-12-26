"""Tests for app.revenue_store (SQLite and Supabase/PostgREST adapters).

The Supabase tests use a fake httpx-like client that records requests; no
network connection is ever opened (httpx.Client is patched to fail).
"""
import base64
import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
from urllib.parse import unquote

import httpx
import pytest

from app import revenue_store as rs
from app.outreach_sequencer import plan_due_touches, render_touch
from app.revenue_metrics import daily_rollup
from app.revenue_store import (
    RevenueStore,
    RevenueStoreError,
    SqliteRevenueStore,
    SupabaseNotConfigured,
    SupabaseRevenueStore,
    planner_kind,
)

SENDER = {"business_name": "GhostCorp Web Studio",
          "postal_address": "PO Box 4821, Springfield, IL 62701"}
LEAD = {"id": 7, "name": "Acme Plumbing", "email": "owner@acmeplumbing.com",
        "city": "Springfield", "prospect_key": "pk-7"}


class Clock:
    def __init__(self, start=datetime(2026, 12, 21, 15, 0, tzinfo=timezone.utc)):
        self.now = start

    def __call__(self):
        return self.now


def draft_for(touch_number=1, lead=LEAD):
    rendered = render_touch(lead, touch_number, SENDER)
    return {"lead_id": lead["id"], "touch_number": touch_number,
            "status": "awaiting_approval", **rendered}


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def store(clock):
    s = SqliteRevenueStore(":memory:", clock=clock)
    yield s
    s.close()


# ==========================================================================
# SQLite
# ==========================================================================

def test_both_implementations_satisfy_the_interface(store):
    assert isinstance(store, RevenueStore)
    assert isinstance(SupabaseRevenueStore("https://x.supabase.co", "k", client=object()), RevenueStore)


def test_start_sequence_is_idempotent_and_one_active_per_lead(store):
    first = store.start_sequence(7)
    assert store.start_sequence(7) == first
    assert store.start_sequence(8) != first
    with pytest.raises(sqlite3.IntegrityError):
        store.conn.execute(
            "INSERT INTO gc_agency_sequences (lead_id, status, started_at, created_at, updated_at)"
            " VALUES (7, 'active', 'x', 'x', 'x')")
    assert store.stop_sequence(first, "owner paused") is True
    second = store.start_sequence(7)
    assert second != first
    assert store.sequence(first)["status"] == "stopped"


def test_start_sequence_rejects_bad_lead_ids(store):
    for bad in (0, -1, "x", None, True, 1.5):
        with pytest.raises(RevenueStoreError):
            store.start_sequence(bad)


def test_stop_sequence_requires_reason_and_cancels_in_flight_touches(store):
    seq = store.start_sequence(7)
    tid = store.save_draft(seq, draft_for(1))
    with pytest.raises(RevenueStoreError):
        store.stop_sequence(seq, "  ")
    assert store.stop_sequence(seq, "replied") is True
    assert store.stop_sequence(seq, "again") is False
    assert store.touch(tid)["status"] == "cancelled"
    assert store.sequence(seq)["stop_reason"] == "replied"
    with pytest.raises(sqlite3.IntegrityError):
        store.conn.execute("UPDATE gc_agency_sequences SET stop_reason='' WHERE id=?", (seq,))


def test_save_draft_computes_footer_present(store):
    seq = store.start_sequence(7)
    good = store.save_draft(seq, draft_for(1))
    row = store.touch(good)
    assert row["status"] == "awaiting_approval"
    assert row["footer_present"] is True
    assert row["subject"].startswith("Free web-presence scan")

    seq2 = store.start_sequence(8)
    no_footer = dict(draft_for(1, {**LEAD, "id": 8}), footer="")
    assert store.touch(store.save_draft(seq2, no_footer))["footer_present"] is False

    seq3 = store.start_sequence(9)
    detached = dict(draft_for(1, {**LEAD, "id": 9}))
    detached["body"] = "Hi there, no footer here."
    assert store.touch(store.save_draft(seq3, detached))["footer_present"] is False


def test_save_draft_refusals(store):
    seq = store.start_sequence(7)
    with pytest.raises(RevenueStoreError):
        store.save_draft(seq, {**draft_for(1), "lead_id": 99})
    with pytest.raises(RevenueStoreError):
        store.save_draft(seq, {**draft_for(1), "touch_number": 4})
    with pytest.raises(RevenueStoreError):
        store.save_draft(seq, {**draft_for(1), "touch_number": True})
    with pytest.raises(RevenueStoreError):
        store.save_draft(seq, "not a mapping")
    with pytest.raises(RevenueStoreError):
        store.save_draft(999, draft_for(1))
    store.save_draft(seq, draft_for(1))
    with pytest.raises(RevenueStoreError):
        store.save_draft(seq, draft_for(1))
    store.stop_sequence(seq, "manual")
    with pytest.raises(RevenueStoreError):
        store.save_draft(seq, draft_for(2))


def test_approving_a_draft_without_footer_fails(store):
    seq = store.start_sequence(7)
    tid = store.save_draft(seq, dict(draft_for(1), footer=""))
    with pytest.raises(RevenueStoreError, match="footer"):
        store.approve_touch(tid, "owner")
    assert store.touch(tid)["status"] == "awaiting_approval"
    # The database CHECK refuses the same thing if the API is bypassed.
    with pytest.raises(sqlite3.IntegrityError):
        store.conn.execute(
            "UPDATE gc_agency_touches SET status='approved', approved_by='x', approved_at='t'"
            " WHERE id=?", (tid,))


def test_approval_reverifies_body_even_when_footer_flag_is_set(store):
    seq = store.start_sequence(7)
    sneaky = {"lead_id": 7, "touch_number": 1, "subject": "Hello",
              "body": "Buy now\n--\nFooter without opt-out", "footer": "--\nFooter without opt-out"}
    tid = store.save_draft(seq, sneaky)
    # footer_present is derived from the body, not the caller's footer field.
    assert store.touch(tid)["footer_present"] is False
    with pytest.raises(RevenueStoreError, match="footer"):
        store.approve_touch(tid, "owner")
    # Even if another writer set the flag, approval re-reads the body.
    store.conn.execute("UPDATE gc_agency_touches SET footer_present=1 WHERE id=?", (tid,))
    with pytest.raises(RevenueStoreError, match="opt-out"):
        store.approve_touch(tid, "owner")


def test_footer_present_ignores_a_claimed_footer_that_is_not_the_body_tail(store):
    seq = store.start_sequence(7)
    good = draft_for(1)
    # The claimed footer appears in the body, but more text follows it.
    moved = dict(good, body=good["body"] + "\n\nP.S. one more thing")
    assert store.touch(store.save_draft(seq, moved))["footer_present"] is False
    seq2 = store.start_sequence(8)
    assert store.touch(store.save_draft(seq2, dict(good, lead_id=8)))["footer_present"] is True


def test_approval_requires_subject_and_approver(store):
    seq = store.start_sequence(7)
    tid = store.save_draft(seq, dict(draft_for(1), subject=""))
    with pytest.raises(RevenueStoreError, match="subject"):
        store.approve_touch(tid, "owner")
    seq2 = store.start_sequence(8)
    tid2 = store.save_draft(seq2, draft_for(1, {**LEAD, "id": 8}))
    with pytest.raises(RevenueStoreError):
        store.approve_touch(tid2, " ")
    with pytest.raises(RevenueStoreError):
        store.approve_touch(12345, "owner")


def test_approve_records_who_and_when_and_refuses_twice(store, clock):
    seq = store.start_sequence(7)
    tid = store.save_draft(seq, draft_for(1))
    row = store.approve_touch(tid, "Owner Name")
    assert row["status"] == "approved"
    assert row["approved_by"] == "Owner Name"
    assert row["approved_at"] == clock.now.isoformat()
    with pytest.raises(RevenueStoreError, match="awaiting_approval"):
        store.approve_touch(tid, "Owner Name")
    with pytest.raises(sqlite3.IntegrityError):
        store.conn.execute("UPDATE gc_agency_touches SET approved_by=NULL WHERE id=?", (tid,))


def test_approve_refused_when_sequence_not_active(store):
    seq = store.start_sequence(7)
    tid = store.save_draft(seq, draft_for(1))
    store.conn.execute("UPDATE gc_agency_sequences SET status='completed' WHERE id=?", (seq,))
    with pytest.raises(RevenueStoreError, match="not active"):
        store.approve_touch(tid, "owner")


def test_mark_sent_before_approve_fails(store):
    seq = store.start_sequence(7)
    tid = store.save_draft(seq, draft_for(1))
    with pytest.raises(RevenueStoreError, match="approved"):
        store.mark_sent(tid, "msg-1")
    assert store.touch(tid)["status"] == "awaiting_approval"
    with pytest.raises(sqlite3.IntegrityError):
        store.conn.execute("UPDATE gc_agency_touches SET status='sent' WHERE id=?", (tid,))


def test_mark_sent_records_and_is_idempotent(store, clock):
    seq = store.start_sequence(7)
    tid = store.save_draft(seq, draft_for(1))
    store.approve_touch(tid, "owner")
    row = store.mark_sent(tid, "msg-1")
    assert row["status"] == "sent"
    assert row["sent_at"] == clock.now.isoformat()
    assert store.mark_sent(tid, "msg-1")["provider_message_id"] == "msg-1"
    with pytest.raises(RevenueStoreError):
        store.mark_sent(tid, "msg-2")
    with pytest.raises(RevenueStoreError):
        store.mark_sent(tid, "")
    with pytest.raises(sqlite3.IntegrityError):
        store.conn.execute("UPDATE gc_agency_touches SET sent_at=NULL WHERE id=?", (tid,))
    assert store.sequence(seq)["status"] == "active"


def test_provider_message_id_is_unique(store):
    a = store.save_draft(store.start_sequence(7), draft_for(1))
    b = store.save_draft(store.start_sequence(8), draft_for(1, {**LEAD, "id": 8}))
    for tid in (a, b):
        store.approve_touch(tid, "owner")
    store.mark_sent(a, "dup")
    with pytest.raises(RevenueStoreError, match="another touch"):
        store.mark_sent(b, "dup")


def test_third_touch_sent_completes_sequence(store):
    seq = store.start_sequence(7)
    for n in (1, 2, 3):
        tid = store.save_draft(seq, draft_for(n))
        store.approve_touch(tid, "owner")
        store.mark_sent(tid, f"msg-{n}")
    assert store.sequence(seq)["status"] == "completed"
    assert store.blocked_lead_ids() == {7}
    with pytest.raises(sqlite3.IntegrityError):
        store.conn.execute(
            "INSERT INTO gc_agency_touches (sequence_id, touch_number, created_at, updated_at)"
            " VALUES (?, 4, 'x', 'x')", (seq,))


def test_reject_touch_cancels_and_stops_sequence(store):
    seq = store.start_sequence(7)
    tid = store.save_draft(seq, draft_for(1))
    with pytest.raises(RevenueStoreError):
        store.reject_touch(tid, "")
    row = store.reject_touch(tid, "wrong business")
    assert row["status"] == "cancelled"
    assert store.sequence(seq)["status"] == "stopped"
    assert store.sequence(seq)["stop_reason"] == "owner_rejected: wrong business"
    assert store.touch_history_for_planner() == [
        {"lead_id": 7, "touch_number": 1, "status": "rejected", "sent_at": None}]
    with pytest.raises(RevenueStoreError):
        store.reject_touch(tid, "again")
    assert plan_due_touches([LEAD], store.touch_history_for_planner(), [], {}, "2026-12-22",
                            sender=SENDER) == []


def test_reject_sent_touch_refused(store):
    seq = store.start_sequence(7)
    tid = store.save_draft(seq, draft_for(1))
    store.approve_touch(tid, "owner")
    store.mark_sent(tid, "m")
    with pytest.raises(RevenueStoreError):
        store.reject_touch(tid, "too late")


def test_list_touches_filters_and_validates(store):
    a = store.save_draft(store.start_sequence(7), draft_for(1))
    store.save_draft(store.start_sequence(8), draft_for(1, {**LEAD, "id": 8}))
    store.approve_touch(a, "owner")
    assert [t["id"] for t in store.list_touches(status="approved")] == [a]
    assert len(store.list_touches()) == 2
    assert len(store.list_touches(limit=1)) == 1
    with pytest.raises(RevenueStoreError):
        store.list_touches(status="rejected")


def test_planner_roundtrip_schedules_touch_two_after_three_business_days(store, clock):
    clock.now = datetime(2026, 12, 21, 15, 0, tzinfo=timezone.utc)  # Monday
    drafts = plan_due_touches([LEAD], store.touch_history_for_planner(),
                              store.replies_for_planner(), {}, clock.now, sender=SENDER)
    assert [d["touch_number"] for d in drafts] == [1]
    seq = store.start_sequence(LEAD["id"])
    tid = store.save_draft(seq, drafts[0])
    # In flight: the planner must not plan it again.
    assert plan_due_touches([LEAD], store.touch_history_for_planner(), [], {}, clock.now,
                            sender=SENDER) == []
    store.approve_touch(tid, "owner")
    store.mark_sent(tid, "m1")
    history = store.touch_history_for_planner()
    assert history == [{"lead_id": 7, "touch_number": 1, "status": "sent",
                        "sent_at": clock.now.isoformat()}]
    assert plan_due_touches([LEAD], history, [], {}, date(2026, 12, 23), sender=SENDER) == []
    due = plan_due_touches([LEAD], history, [], {}, date(2026, 12, 24), sender=SENDER)
    assert [d["touch_number"] for d in due] == [2]


def test_record_reply_truncates_snippet_and_stops_sequence(store):
    seq = store.start_sequence(7)
    tid = store.save_draft(seq, draft_for(1))
    rid = store.record_reply(7, "Owner@AcmePlumbing.com", "Re: scan", "x" * 900, "stop", 0.95)
    row = store.conn.execute("SELECT * FROM gc_agency_replies WHERE id=?", (rid,)).fetchone()
    assert len(row["snippet"]) == 500
    assert row["from_addr"] == "owner@acmeplumbing.com"
    assert row["confidence"] == 0.95
    assert store.sequence(seq)["status"] == "stopped"
    assert store.sequence(seq)["stop_reason"] == "reply:opt_out"
    assert store.touch(tid)["status"] == "cancelled"
    with pytest.raises(sqlite3.IntegrityError):
        store.conn.execute("UPDATE gc_agency_replies SET snippet=? WHERE id=?", ("y" * 501, rid))
    with pytest.raises(sqlite3.IntegrityError):
        store.conn.execute("UPDATE gc_agency_replies SET confidence=2 WHERE id=?", (rid,))


def test_record_reply_validates_confidence(store):
    for bad in (-0.1, 1.5, "high"):
        with pytest.raises(RevenueStoreError):
            store.record_reply(7, "a@b.com", "s", "x", "interested", bad)
    store.record_reply(7, "a@b.com", "s", "x", "interested", None)
    store.record_reply(7, "a@b.com", "s", None, "", 0.12345)
    labels = [r["label"] for r in store.conn.execute("SELECT label FROM gc_agency_replies")]
    assert labels == ["interested", "unlabeled"]


def test_replies_for_planner_maps_triage_labels(store):
    for lead, label in ((1, "stop"), (2, "bounce"), (3, "auto_reply"), (4, "interested"),
                        (5, "wrong_person"), (6, "unknown")):
        store.record_reply(lead, f"p{lead}@x.com" if label != "bounce" else "MAILER-DAEMON@x.com",
                           "s", "t", label, 0.5)
    assert store.replies_for_planner() == [
        {"lead_id": 1, "kind": "opt_out", "email": "p1@x.com"},
        {"lead_id": 2, "kind": "bounce"},
        {"lead_id": 3, "kind": "auto_reply", "email": "p3@x.com"},
        {"lead_id": 4, "kind": "reply", "email": "p4@x.com"},
        {"lead_id": 5, "kind": "reply", "email": "p5@x.com"},
        {"lead_id": 6, "kind": "reply", "email": "p6@x.com"},
    ]
    assert planner_kind("STOP") == "opt_out"
    # The planner stops a lead that replied.
    assert plan_due_touches([{**LEAD, "id": 4}], [], store.replies_for_planner(), {},
                            "2026-12-22", sender=SENDER) == []


def test_upsert_deal_updates_open_deal_and_sets_timestamps(store, clock):
    d1 = store.upsert_deal(7, "new", "starter", 500, 50)
    assert store.upsert_deal(7, "demo_booked", "growth", 900, 90) == d1
    deal = store.deal(d1)
    assert (deal["stage"], deal["package"], deal["upfront_usd"], deal["monthly_usd"]) == \
        ("demo_booked", "growth", 900, 90)
    assert deal["booked_at"] == clock.now.isoformat()
    assert store.upsert_deal(7, "won", "growth", 900, 90) == d1
    assert store.deal(d1)["won_at"] == clock.now.isoformat()
    d2 = store.upsert_deal(7, "new", "addon", 100, 0)  # won deals are closed
    assert d2 != d1
    for bad in (("bogus", 1, 1), ("new", -1, 0), ("new", 0, "x")):
        with pytest.raises(RevenueStoreError):
            store.upsert_deal(7, bad[0], "p", bad[1], bad[2])
    with pytest.raises(sqlite3.IntegrityError):
        store.conn.execute("UPDATE gc_agency_deals SET won_at=NULL WHERE id=?", (d1,))


def test_set_deal_stage(store, clock):
    did = store.upsert_deal(7, "proposal_sent", "starter", 500, 50)
    lost = store.set_deal_stage(did, "lost", "went with cousin")
    assert lost["stage"] == "lost" and lost["lost_reason"] == "went with cousin"
    won = store.set_deal_stage(did, "won", "ignored")
    assert won["won_at"] == clock.now.isoformat() and won["lost_reason"] == ""
    with pytest.raises(RevenueStoreError):
        store.set_deal_stage(did, "nope")
    with pytest.raises(RevenueStoreError):
        store.set_deal_stage(999, "won")


def test_invoices_and_idempotent_paid(store):
    did = store.upsert_deal(7, "won", "starter", 500, 50)
    with pytest.raises(RevenueStoreError):
        store.create_invoice_draft(999, 100)
    with pytest.raises(RevenueStoreError):
        store.create_invoice_draft(did, -5)
    inv = store.create_invoice_draft(did, 500)
    assert store.invoice(inv)["status"] == "draft"
    first = store.mark_invoice_paid(inv, "Stripe", "evt_1", "2026-12-22T10:00:00Z")
    assert first["already_paid"] is False
    assert first["invoice"]["status"] == "paid"
    assert first["invoice"]["provider"] == "stripe"
    assert first["invoice"]["paid_at"] == "2026-12-22T10:00:00+00:00"
    again = store.mark_invoice_paid(inv, "stripe", "evt_1", "2026-12-23T10:00:00Z")
    assert again["already_paid"] is True
    assert again["invoice"]["paid_at"] == "2026-12-22T10:00:00+00:00"
    with pytest.raises(RevenueStoreError, match="different provider reference"):
        store.mark_invoice_paid(inv, "stripe", "evt_2", "2026-12-23T10:00:00Z")
    other = store.create_invoice_draft(did, 50)
    with pytest.raises(RevenueStoreError, match="another invoice"):
        store.mark_invoice_paid(other, "stripe", "evt_1", "2026-12-23T10:00:00Z")
    store.conn.execute("UPDATE gc_agency_invoices SET status='void' WHERE id=?", (other,))
    with pytest.raises(RevenueStoreError, match="void"):
        store.mark_invoice_paid(other, "stripe", "evt_9", "2026-12-23T10:00:00Z")
    with pytest.raises(RevenueStoreError):
        store.mark_invoice_paid(inv, "", "evt_1", "2026-12-23")
    with pytest.raises(RevenueStoreError):
        store.mark_invoice_paid(inv, "stripe", "evt_1", "not a date")
    with pytest.raises(RevenueStoreError):
        store.mark_invoice_paid(12345, "stripe", "evt_x", "2026-12-23")
    with pytest.raises(sqlite3.IntegrityError):
        store.conn.execute("UPDATE gc_agency_invoices SET paid_at=NULL WHERE id=?", (inv,))


def test_metrics_upsert_accepts_daily_rollup_and_validates(store):
    row = daily_rollup([{"kind": "email_sent", "at": "2026-12-22T09:00:00Z"},
                        {"kind": "reply", "label": "interested", "at": "2026-12-22T11:00:00Z"}],
                       "2026-12-22")
    saved = store.upsert_metrics_day(row)
    assert (saved["day"], saved["emails_sent"], saved["replies"], saved["positive_replies"]) == \
        ("2026-12-22", 1, 1, 1)
    updated = store.upsert_metrics_day({"day": date(2026, 12, 22), "emails_sent": 5})
    assert updated["emails_sent"] == 5 and updated["replies"] == 0
    assert store.conn.execute("SELECT COUNT(*) FROM gc_agency_metrics_daily").fetchone()[0] == 1
    with pytest.raises(RevenueStoreError):
        store.upsert_metrics_day({"day": "2026-12-22", "replies": 1, "positive_replies": 2})
    with pytest.raises(RevenueStoreError):
        store.upsert_metrics_day({"day": "2026-12-22", "clicks": 3})
    with pytest.raises(RevenueStoreError):
        store.upsert_metrics_day({"emails_sent": 3})
    with pytest.raises(RevenueStoreError):
        store.upsert_metrics_day({"day": "2026-12-22", "bounces": -1})


def test_funnel_is_zero_filled_and_counts_deals(store):
    assert store.funnel() == [{"stage": s, "stage_order": i, "deal_count": 0}
                              for i, s in enumerate(rs.DEAL_STAGES, start=1)]
    store.upsert_deal(1, "new", "", 0, 0)
    store.upsert_deal(2, "won", "", 0, 0)
    store.upsert_deal(3, "won", "", 0, 0)
    counts = {r["stage"]: r["deal_count"] for r in store.funnel()}
    assert counts == {"new": 1, "replied": 0, "demo_booked": 0, "proposal_sent": 0,
                      "won": 2, "lost": 0}


def test_sqlite_file_persists_across_reopen(tmp_path, clock):
    path = str(tmp_path / "sub" / "revenue.db")
    first = SqliteRevenueStore(path, clock=clock)
    seq = first.start_sequence(7)
    first.save_draft(seq, draft_for(1))
    first.close()
    second = SqliteRevenueStore(path, clock=clock)
    assert second.start_sequence(7) == seq
    assert second.list_touches(status="awaiting_approval")[0]["footer_present"] is True
    second.close()


def test_failed_transaction_rolls_back(store):
    seq = store.start_sequence(7)
    tid = store.save_draft(seq, draft_for(1))
    store.approve_touch(tid, "owner")
    store.conn.execute("CREATE TRIGGER boom BEFORE UPDATE OF status ON gc_agency_sequences"
                       " BEGIN SELECT RAISE(ABORT, 'boom'); END")
    with pytest.raises(sqlite3.IntegrityError):
        store.reject_touch(tid, "x")
    assert store.touch(tid)["status"] == "approved"


# ==========================================================================
# Supabase (fake client)
# ==========================================================================

URL = "https://example.supabase.co"
KEY = "service-secret"


class Resp:
    def __init__(self, payload=None, status=200, headers=None):
        self._payload = [] if payload is None else payload
        self.status_code = status
        self.headers = headers or {}

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            request = httpx.Request("GET", URL)
            raise httpx.HTTPStatusError(f"HTTP {self.status_code}", request=request, response=self)


class FakeClient:
    """Records requests; returns scripted responses in order."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, method, url, **kwargs):
        params = kwargs.get("params")
        full = unquote(str(httpx.URL(url, params=params) if params is not None else httpx.URL(url)))
        self.calls.append({"method": method, "url": full, "headers": kwargs.get("headers", {}),
                           "json": kwargs.get("json"), "timeout": kwargs.get("timeout")})
        if not self.responses:
            raise AssertionError(f"unexpected request {method} {full}")
        return self.responses.pop(0)


@pytest.fixture
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a real httpx.Client must never be created in these tests")
    monkeypatch.setattr(httpx, "Client", refuse)


def sb(*responses, clock=None):
    client = FakeClient(*responses)
    return SupabaseRevenueStore(URL, KEY, client=client, clock=clock or Clock()), client


def _jwt(role):
    def seg(obj):
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).decode().rstrip("=")
    return seg({"alg": "HS256"}) + "." + seg({"role": role}) + ".sig"


def test_supabase_refuses_http_partial_and_browser_credentials():
    with pytest.raises(SupabaseNotConfigured, match="HTTPS"):
        SupabaseRevenueStore("http://example.supabase.co", KEY)
    with pytest.raises(SupabaseNotConfigured):
        SupabaseRevenueStore(URL, "")
    with pytest.raises(SupabaseNotConfigured, match="publishable"):
        SupabaseRevenueStore(URL, "sb_publishable_abc123")
    for role in ("anon", "authenticated"):
        with pytest.raises(SupabaseNotConfigured, match="service-role"):
            SupabaseRevenueStore(URL, _jwt(role))
    assert SupabaseRevenueStore(URL, _jwt("service_role"), client=FakeClient()).configured


def test_supabase_unconfigured_fails_closed(monkeypatch, no_network):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    store = SupabaseRevenueStore()
    assert store.configured is False
    with pytest.raises(SupabaseNotConfigured):
        store.start_sequence(1)


def test_supabase_does_not_read_anon_key_from_env(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    monkeypatch.setenv("SUPABASE_ANON_KEY", "anon-key")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_x")
    assert SupabaseRevenueStore().configured is False


def test_supabase_headers_are_service_role(no_network):
    store, client = sb(Resp([{"id": 3, "lead_id": 7, "status": "active"}]))
    assert store.start_sequence(7) == 3
    call = client.calls[0]
    assert call["method"] == "GET"
    assert call["url"].startswith(URL + "/rest/v1/gc_agency_sequences?")
    assert "lead_id=eq.7" in call["url"] and "status=eq.active" in call["url"]
    assert call["headers"]["apikey"] == KEY
    assert call["headers"]["Authorization"] == "Bearer " + KEY
    assert len(client.calls) == 1


def test_supabase_start_sequence_inserts_with_representation(no_network):
    store, client = sb(Resp([]), Resp([{"id": 11, "lead_id": 7, "status": "active"}]))
    assert store.start_sequence(7) == 11
    post = client.calls[1]
    assert post["method"] == "POST"
    assert post["url"] == URL + "/rest/v1/gc_agency_sequences"
    assert post["headers"]["Prefer"] == "return=representation"
    assert post["json"] == {"lead_id": 7, "status": "active"}


def test_supabase_start_sequence_recovers_from_unique_race(no_network):
    store, client = sb(Resp([]), Resp({"code": "23505"}, status=409), Resp([{"id": 12}]))
    assert store.start_sequence(7) == 12
    assert [c["method"] for c in client.calls] == ["GET", "POST", "GET"]


def test_supabase_stop_sequence_filters_and_cancels_touches(no_network):
    store, client = sb(Resp([{"id": 5, "status": "stopped"}]), Resp([]))
    assert store.stop_sequence(5, "replied") is True
    stop, cancel = client.calls
    assert stop["method"] == "PATCH"
    assert "id=eq.5" in stop["url"] and "status=eq.active" in stop["url"]
    assert stop["json"]["status"] == "stopped" and stop["json"]["stop_reason"] == "replied"
    assert stop["headers"]["Prefer"] == "return=representation"
    assert cancel["url"].startswith(URL + "/rest/v1/gc_agency_touches?")
    assert "sequence_id=eq.5" in cancel["url"]
    assert "status=in.(draft,awaiting_approval,approved)" in cancel["url"]
    assert cancel["headers"]["Prefer"] == "return=minimal"
    assert cancel["json"]["status"] == "cancelled"


def test_supabase_stop_inactive_sequence_returns_false(no_network):
    store, client = sb(Resp([]))
    assert store.stop_sequence(5, "x") is False
    assert len(client.calls) == 1
    with pytest.raises(RevenueStoreError):
        store.stop_sequence(5, "")


def test_supabase_save_draft_posts_computed_footer(no_network):
    store, client = sb(Resp([{"id": 5, "lead_id": 7, "status": "active"}]), Resp([{"id": 40}]))
    assert store.save_draft(5, draft_for(1)) == 40
    get, post = client.calls
    assert "id=eq.5" in get["url"]
    assert post["url"] == URL + "/rest/v1/gc_agency_touches"
    assert post["json"]["status"] == "awaiting_approval"
    assert post["json"]["footer_present"] is True
    assert post["json"]["sequence_id"] == 5 and post["json"]["touch_number"] == 1
    assert "footer" not in post["json"]


def test_supabase_save_draft_refusals(no_network):
    store, client = sb(Resp([{"id": 5, "lead_id": 7, "status": "stopped"}]))
    with pytest.raises(RevenueStoreError, match="not active"):
        store.save_draft(5, draft_for(1))
    store, client = sb(Resp([{"id": 5, "lead_id": 8, "status": "active"}]))
    with pytest.raises(RevenueStoreError, match="lead_id"):
        store.save_draft(5, draft_for(1))
    store, client = sb(Resp([{"id": 5, "lead_id": 7, "status": "active"}]),
                       Resp({"code": "23505"}, status=409))
    with pytest.raises(RevenueStoreError, match="already exists"):
        store.save_draft(5, draft_for(1))
    store, client = sb(Resp([]))
    with pytest.raises(RevenueStoreError, match="not found"):
        store.save_draft(5, draft_for(1))


def _touch_row(**over):
    rendered = render_touch(LEAD, 1, SENDER)
    row = {"id": 40, "sequence_id": 5, "touch_number": 1, "subject": rendered["subject"],
           "body": rendered["body"], "status": "awaiting_approval", "footer_present": True,
           "approved_by": None, "approved_at": None, "sent_at": None, "provider_message_id": None}
    row.update(over)
    return row


def test_supabase_approve_without_footer_fails_without_patch(no_network):
    store, client = sb(Resp([_touch_row(footer_present=False)]))
    with pytest.raises(RevenueStoreError, match="footer"):
        store.approve_touch(40, "owner")
    assert [c["method"] for c in client.calls] == ["GET"]


def test_supabase_approve_patches_with_guards(no_network):
    clock = Clock()
    approved = _touch_row(status="approved", approved_by="owner", approved_at=clock.now.isoformat())
    store, client = sb(Resp([_touch_row()]), Resp([{"id": 5, "status": "active"}]),
                       Resp([approved]), clock=clock)
    assert store.approve_touch(40, "owner")["status"] == "approved"
    patch = client.calls[2]
    assert patch["method"] == "PATCH"
    for f in ("id=eq.40", "status=eq.awaiting_approval", "footer_present=is.true"):
        assert f in patch["url"]
    assert patch["json"] == {"status": "approved", "approved_by": "owner",
                             "approved_at": clock.now.isoformat(), "updated_at": clock.now.isoformat()}


def test_supabase_approve_lost_race_and_wrong_status(no_network):
    store, _ = sb(Resp([_touch_row()]), Resp([{"id": 5, "status": "active"}]), Resp([]))
    with pytest.raises(RevenueStoreError, match="changed"):
        store.approve_touch(40, "owner")
    store, client = sb(Resp([_touch_row(status="approved")]))
    with pytest.raises(RevenueStoreError, match="awaiting_approval"):
        store.approve_touch(40, "owner")
    store, client = sb(Resp([_touch_row()]), Resp([{"id": 5, "status": "stopped"}]))
    with pytest.raises(RevenueStoreError, match="not active"):
        store.approve_touch(40, "owner")
    assert [c["method"] for c in client.calls] == ["GET", "GET"]


def test_supabase_reject_touch_stops_sequence_first(no_network):
    # GET touch, PATCH sequence (stop), PATCH its in-flight touches, PATCH this
    # touch (already cancelled -> no row), GET touch (cancelled).
    store, client = sb(Resp([_touch_row()]), Resp([{"id": 5}]), Resp([]), Resp([]),
                       Resp([_touch_row(status="cancelled")]))
    assert store.reject_touch(40, "wrong business")["status"] == "cancelled"
    assert [c["method"] for c in client.calls] == ["GET", "PATCH", "PATCH", "PATCH", "GET"]
    assert "gc_agency_sequences" in client.calls[1]["url"]
    assert client.calls[1]["json"]["stop_reason"] == "owner_rejected: wrong business"
    assert "status=in.(awaiting_approval,approved)" in client.calls[3]["url"]


def test_supabase_reject_fails_closed_when_the_cancel_request_fails(no_network):
    # The sequence stop succeeds, then cancelling the touches errors: the
    # error surfaces, and the sequence is already stopped (no approval or
    # planning can follow), rather than a cancelled touch in a live sequence.
    store, client = sb(Resp([_touch_row()]), Resp([{"id": 5}]), Resp({"m": 1}, status=500))
    with pytest.raises(httpx.HTTPStatusError):
        store.reject_touch(40, "wrong business")
    assert client.calls[1]["method"] == "PATCH" and "gc_agency_sequences" in client.calls[1]["url"]
    assert len(client.calls) == 3


def test_supabase_reject_in_an_already_stopped_sequence_cancels_the_touch(no_network):
    store, client = sb(Resp([_touch_row()]), Resp([]), Resp([_touch_row(status="cancelled")]))
    assert store.reject_touch(40, "x")["status"] == "cancelled"
    assert [c["method"] for c in client.calls] == ["GET", "PATCH", "PATCH"]


def test_supabase_mark_sent_before_approve_fails(no_network):
    store, client = sb(Resp([_touch_row()]))
    with pytest.raises(RevenueStoreError, match="approved"):
        store.mark_sent(40, "msg-1")
    assert [c["method"] for c in client.calls] == ["GET"]


def test_supabase_mark_sent_third_touch_completes_sequence(no_network):
    row = _touch_row(status="approved", touch_number=3, approved_by="o", approved_at="t")
    store, client = sb(Resp([row]), Resp([dict(row, status="sent")]), Resp([]))
    assert store.mark_sent(40, "msg-3")["status"] == "sent"
    patch, complete = client.calls[1], client.calls[2]
    assert "id=eq.40" in patch["url"] and "status=eq.approved" in patch["url"]
    assert patch["json"]["provider_message_id"] == "msg-3" and patch["json"]["sent_at"]
    assert "id=eq.5" in complete["url"] and complete["json"]["status"] == "completed"


def test_supabase_mark_sent_idempotent_and_duplicate(no_network):
    sent = _touch_row(status="sent", provider_message_id="m1")
    store, client = sb(Resp([sent]))
    assert store.mark_sent(40, "m1") == sent
    assert len(client.calls) == 1
    row = _touch_row(status="approved", approved_by="o", approved_at="t")
    store, client = sb(Resp([row]), Resp({"code": "23505"}, status=409))
    with pytest.raises(RevenueStoreError, match="another touch"):
        store.mark_sent(40, "m1")


def test_supabase_list_touches(no_network):
    store, client = sb(Resp([_touch_row()]))
    assert len(store.list_touches(status="awaiting_approval", limit=5)) == 1
    url = client.calls[0]["url"]
    assert "status=eq.awaiting_approval" in url and "limit=5" in url and "order=id.asc" in url
    with pytest.raises(RevenueStoreError):
        store.list_touches(status="nope")
    assert len(client.calls) == 1


def test_supabase_planner_history_joins_sequences(no_network):
    store, client = sb(
        Resp([{"id": 5, "lead_id": 7, "status": "stopped", "stop_reason": "owner_rejected: x"},
              {"id": 6, "lead_id": 8, "status": "active", "stop_reason": ""}]),
        Resp([{"id": 1, "sequence_id": 5, "touch_number": 1, "status": "cancelled", "sent_at": None},
              {"id": 2, "sequence_id": 6, "touch_number": 1, "status": "sent",
               "sent_at": "2026-12-21T15:00:00+00:00"}]))
    assert store.touch_history_for_planner() == [
        {"lead_id": 7, "touch_number": 1, "status": "rejected", "sent_at": None},
        {"lead_id": 8, "touch_number": 1, "status": "sent", "sent_at": "2026-12-21T15:00:00+00:00"}]
    assert "offset=0" in client.calls[0]["url"] and "limit=1000" in client.calls[0]["url"]


def test_supabase_select_all_pages(monkeypatch, no_network):
    monkeypatch.setattr(rs, "_PAGE", 2)
    store, client = sb(
        Resp([{"lead_id": 1, "from_addr": "a@x.com", "label": "stop"},
              {"lead_id": 2, "from_addr": "mailer-daemon@x.com", "label": "bounce"}]),
        Resp([{"lead_id": 3, "from_addr": "", "label": "interested"}]))
    assert store.replies_for_planner() == [
        {"lead_id": 1, "kind": "opt_out", "email": "a@x.com"},
        {"lead_id": 2, "kind": "bounce"},
        {"lead_id": 3, "kind": "reply"}]
    assert "offset=0" in client.calls[0]["url"] and "offset=2" in client.calls[1]["url"]


def test_supabase_blocked_lead_ids(no_network):
    store, _ = sb(Resp([{"lead_id": 1, "status": "stopped"}, {"lead_id": 1, "status": "active"},
                        {"lead_id": 2, "status": "completed"}]))
    assert store.blocked_lead_ids() == {2}


def test_supabase_record_reply_truncates_and_stops(no_network):
    store, client = sb(Resp([{"id": 90}]), Resp([{"id": 5, "status": "active"}]),
                       Resp([{"id": 5}]), Resp([]))
    assert store.record_reply(7, "A@B.com", "Re", "z" * 800, "stop", 0.9) == 90
    post = client.calls[0]
    assert post["url"] == URL + "/rest/v1/gc_agency_replies"
    assert len(post["json"]["snippet"]) == 500
    assert post["json"]["from_addr"] == "a@b.com" and post["json"]["confidence"] == 0.9
    assert client.calls[2]["json"]["stop_reason"] == "reply:opt_out"


def test_supabase_record_reply_without_active_sequence(no_network):
    store, client = sb(Resp([{"id": 91}]), Resp([]))
    assert store.record_reply(7, "a@b.com", "Re", "hi", "interested", None) == 91
    assert len(client.calls) == 2


def test_supabase_upsert_deal_insert_and_update(no_network):
    clock = Clock()
    store, client = sb(Resp([]), Resp([{"id": 21}]), clock=clock)
    assert store.upsert_deal(7, "won", "starter", 500, 50) == 21
    get, post = client.calls
    assert "stage=not.in.(won,lost)" in get["url"] and "lead_id=eq.7" in get["url"]
    assert post["json"]["won_at"] == clock.now.isoformat()
    store, client = sb(Resp([{"id": 21, "booked_at": None, "won_at": None}]), Resp([{"id": 21}]))
    assert store.upsert_deal(7, "demo_booked", "growth", 900, 90) == 21
    patch = client.calls[1]
    assert "id=eq.21" in patch["url"] and patch["json"]["booked_at"]
    assert patch["json"]["package"] == "growth"


def test_supabase_set_deal_stage(no_network):
    store, client = sb(Resp([{"id": 21, "won_at": None}]), Resp([{"id": 21, "stage": "lost"}]))
    assert store.set_deal_stage(21, "lost", "price")["stage"] == "lost"
    assert client.calls[1]["json"]["lost_reason"] == "price"
    store, client = sb(Resp([]))
    with pytest.raises(RevenueStoreError):
        store.set_deal_stage(21, "won")


def test_supabase_invoice_draft_requires_deal(no_network):
    store, client = sb(Resp([]))
    with pytest.raises(RevenueStoreError):
        store.create_invoice_draft(21, 100)
    assert len(client.calls) == 1
    store, client = sb(Resp([{"id": 21}]), Resp([{"id": 31}]))
    assert store.create_invoice_draft(21, 100) == 31
    assert client.calls[1]["json"] == {"deal_id": 21, "amount_usd": 100, "status": "draft"}


def test_supabase_mark_invoice_paid_paths(no_network):
    paid = {"id": 31, "status": "paid", "provider": "stripe", "provider_ref": "evt_1"}
    store, client = sb(Resp([paid]))
    assert store.mark_invoice_paid(31, "stripe", "evt_1", "2026-12-22") == \
        {"invoice": paid, "already_paid": True}
    assert len(client.calls) == 1
    assert "provider=eq.stripe" in client.calls[0]["url"]
    assert "provider_ref=eq.evt_1" in client.calls[0]["url"]

    store, _ = sb(Resp([dict(paid, id=99)]))
    with pytest.raises(RevenueStoreError, match="another invoice"):
        store.mark_invoice_paid(31, "stripe", "evt_1", "2026-12-22")

    store, client = sb(Resp([]), Resp([{"id": 31, "status": "draft"}]), Resp([paid]))
    assert store.mark_invoice_paid(31, "Stripe", "evt_1", "2026-12-22T10:00:00Z")["already_paid"] is False
    patch = client.calls[2]
    assert "id=eq.31" in patch["url"] and "status=in.(draft,sent)" in patch["url"]
    assert patch["json"]["paid_at"] == "2026-12-22T10:00:00+00:00"
    assert patch["json"]["provider"] == "stripe"

    # A concurrent webhook wins the unique index: treated as a replay.
    store, client = sb(Resp([]), Resp([{"id": 31, "status": "draft"}]),
                       Resp({"code": "23505"}, status=409), Resp([paid]))
    assert store.mark_invoice_paid(31, "stripe", "evt_1", "2026-12-22")["already_paid"] is True

    store, _ = sb(Resp([]), Resp([{"id": 31, "status": "void"}]))
    with pytest.raises(RevenueStoreError, match="void"):
        store.mark_invoice_paid(31, "stripe", "evt_1", "2026-12-22")


def test_supabase_metrics_upsert_and_funnel(no_network):
    store, client = sb(Resp([{"day": "2026-12-22", "emails_sent": 4}]))
    store.upsert_metrics_day({"day": "2026-12-22", "emails_sent": 4})
    call = client.calls[0]
    assert call["method"] == "POST"
    assert call["url"] == URL + "/rest/v1/gc_agency_metrics_daily?on_conflict=day"
    assert call["headers"]["Prefer"] == "resolution=merge-duplicates,return=representation"
    assert call["json"]["emails_sent"] == 4 and call["json"]["replies"] == 0

    store, client = sb(Resp([{"stage": "new", "stage_order": 1, "deal_count": "3"}]))
    assert store.funnel() == [{"stage": "new", "stage_order": 1, "deal_count": 3}]
    assert client.calls[0]["url"] == (URL + "/rest/v1/gc_agency_funnel?"
                                      "select=stage,stage_order,deal_count&order=stage_order.asc")


def test_supabase_error_discipline(no_network):
    store, _ = sb(Resp({"not": "a list"}))
    with pytest.raises(RuntimeError):
        store.list_touches()
    store, _ = sb(Resp({"message": "boom"}, status=500))
    with pytest.raises(httpx.HTTPStatusError):
        store.start_sequence(7)
    store, _ = sb(Resp([]), Resp({"message": "boom"}, status=500))
    with pytest.raises(httpx.HTTPStatusError):
        store.start_sequence(7)
    store, _ = sb(Resp([]), Resp([]))
    with pytest.raises(RuntimeError):
        store.start_sequence(7)


def test_supabase_health(no_network):
    store, client = sb(Resp([]))
    assert store.health()["schema"] == "ghostcorp_revenue_v1"
    assert client.calls[0]["url"].endswith("/rest/v1/gc_agency_sequences?select=id&limit=1")


def test_timestamp_helpers():
    assert rs._iso(datetime(2026, 1, 1, 12, 0)) == "2026-01-01T12:00:00+00:00"
    assert rs._iso(datetime(2026, 1, 1, 12, 0, tzinfo=timezone(timedelta(hours=-5)))) == \
        "2026-01-01T17:00:00+00:00"
    with pytest.raises(RevenueStoreError):
        rs._iso(None)
    with pytest.raises(RevenueStoreError):
        rs._day("nope")
    assert rs._day(datetime(2026, 1, 1, 23, 0, tzinfo=timezone(timedelta(hours=-5)))) == "2026-01-02"


# ==========================================================================
# Remaining refusal and race paths
# ==========================================================================

def test_sqlite_default_clock_and_misc_refusals(tmp_path):
    store = SqliteRevenueStore(str(tmp_path / "r.db"))
    seq = store.start_sequence(1)
    started = datetime.fromisoformat(store.sequence(seq)["started_at"])
    assert started.tzinfo is not None
    assert abs((datetime.now(timezone.utc) - started).total_seconds()) < 60
    for call in (lambda: store.reject_touch(999, "x"), lambda: store.mark_sent(999, "m"),
                 lambda: store.approve_touch(999, "o")):
        with pytest.raises(RevenueStoreError, match="not found"):
            call()
    with pytest.raises(RevenueStoreError, match="longer than"):
        store.stop_sequence(seq, "x" * 501)
    with pytest.raises(RevenueStoreError):
        store.upsert_metrics_day(["not", "a", "mapping"])
    with pytest.raises(RevenueStoreError):
        store.upsert_deal(1, "new", "p", 1.5, 0)
    assert store.touch(999) is None and store.deal(999) is None
    assert store.invoice(999) is None and store.sequence(999) is None
    store.close()


def test_approval_requires_business_offer_label(store):
    seq = store.start_sequence(7)
    body = "Hi\n\n--\nAcme\n" + rs.OPT_OUT_LINE
    tid = store.save_draft(seq, {"touch_number": 1, "subject": "Hi", "body": body,
                                 "footer": "--\nAcme\n" + rs.OPT_OUT_LINE})
    assert store.touch(tid)["footer_present"] is False
    store.conn.execute("UPDATE gc_agency_touches SET footer_present=1 WHERE id=?", (tid,))
    with pytest.raises(RevenueStoreError, match="business offer"):
        store.approve_touch(tid, "owner")


def test_supabase_getters_and_not_found(no_network):
    store, client = sb(Resp([{"id": 5}]), Resp([]), Resp([{"id": 21}]), Resp([]))
    assert store.sequence(5) == {"id": 5}
    assert store.touch(40) is None
    assert store.deal(21) == {"id": 21}
    assert store.invoice(31) is None
    assert [c["url"].split("/rest/v1/")[1].split("?")[0] for c in client.calls] == [
        "gc_agency_sequences", "gc_agency_touches", "gc_agency_deals", "gc_agency_invoices"]
    cases = ((lambda s: s.approve_touch(40, "o"), 1), (lambda s: s.reject_touch(40, "x"), 1),
             (lambda s: s.mark_sent(40, "m"), 1),
             (lambda s: s.mark_invoice_paid(31, "p", "r", "2026-12-22"), 2))
    for call, empty_responses in cases:
        s, _ = sb(*[Resp([]) for _ in range(empty_responses)])
        with pytest.raises(RevenueStoreError, match="not found"):
            call(s)


def test_supabase_non_conflict_errors_are_reraised(no_network):
    boom = Resp({"message": "boom"}, status=500)
    store, _ = sb(Resp([{"id": 5, "lead_id": 7, "status": "active"}]), boom)
    with pytest.raises(httpx.HTTPStatusError):
        store.save_draft(5, draft_for(1))
    row = _touch_row(status="approved", approved_by="o", approved_at="t")
    store, _ = sb(Resp([row]), Resp({"message": "boom"}, status=500))
    with pytest.raises(httpx.HTTPStatusError):
        store.mark_sent(40, "m")
    store, _ = sb(Resp([]), Resp([{"id": 31, "status": "draft"}]), Resp({"m": 1}, status=500))
    with pytest.raises(httpx.HTTPStatusError):
        store.mark_invoice_paid(31, "stripe", "evt", "2026-12-22")
    store, _ = sb(Resp([]), Resp([{"id": 31, "status": "draft"}]),
                  Resp({"m": 1}, status=409), Resp([]))
    with pytest.raises(httpx.HTTPStatusError):
        store.mark_invoice_paid(31, "stripe", "evt", "2026-12-22")
    store, _ = sb(Resp([]), Resp({"m": 1}, status=409), Resp([]))
    with pytest.raises(httpx.HTTPStatusError):
        store.start_sequence(7)


def test_supabase_races_and_status_refusals(no_network):
    # Sequence already stopped, touch no longer in flight and not cancelled.
    store, _ = sb(Resp([_touch_row()]), Resp([]), Resp([]), Resp([_touch_row(status="sent")]))
    with pytest.raises(RevenueStoreError, match="changed"):
        store.reject_touch(40, "x")
    store, client = sb(Resp([_touch_row(status="sent")]))
    with pytest.raises(RevenueStoreError, match="unsent"):
        store.reject_touch(40, "x")
    row = _touch_row(status="approved", approved_by="o", approved_at="t")
    store, _ = sb(Resp([row]), Resp([]))
    with pytest.raises(RevenueStoreError, match="changed"):
        store.mark_sent(40, "m")
    store, _ = sb(Resp([]), Resp([{"id": 31, "status": "draft"}]), Resp([]))
    with pytest.raises(RevenueStoreError, match="changed"):
        store.mark_invoice_paid(31, "stripe", "evt", "2026-12-22")
    store, _ = sb(Resp([]), Resp([{"id": 31, "status": "paid"}]))
    with pytest.raises(RevenueStoreError, match="different provider reference"):
        store.mark_invoice_paid(31, "stripe", "evt", "2026-12-22")
    store, _ = sb(Resp([{"id": 31, "status": "draft"}]), Resp([{"id": 31, "status": "draft"}]),
                  Resp([{"id": 31, "status": "paid"}]))
    assert store.mark_invoice_paid(31, "stripe", "evt", "2026-12-22")["already_paid"] is False


def test_supabase_deal_timestamp_branches(no_network):
    clock = Clock()
    store, client = sb(Resp([{"id": 21, "booked_at": None, "won_at": None}]), Resp([{"id": 21}]),
                       clock=clock)
    store.upsert_deal(7, "won", "p", 1, 1)
    assert client.calls[1]["json"]["won_at"] == clock.now.isoformat()
    store, client = sb(Resp([{"id": 21}]), Resp([]))
    with pytest.raises(RuntimeError):
        store.upsert_deal(7, "new", "p", 1, 1)
    store, client = sb(Resp([]), Resp([{"id": 22}]))
    store.upsert_deal(7, "demo_booked", "p", 1, 1)
    assert client.calls[1]["json"]["booked_at"]
    store, client = sb(Resp([{"id": 21, "booked_at": None}]), Resp([{"id": 21}]))
    store.set_deal_stage(21, "demo_booked")
    assert client.calls[1]["json"]["booked_at"] and client.calls[1]["json"]["lost_reason"] == ""
    store, client = sb(Resp([{"id": 21, "won_at": None}]), Resp([{"id": 21}]))
    store.set_deal_stage(21, "won")
    assert client.calls[1]["json"]["won_at"]
    store, client = sb(Resp([{"id": 21}]), Resp([]))
    with pytest.raises(RevenueStoreError):
        store.set_deal_stage(21, "replied")


def test_supabase_metrics_unexpected_response_and_opaque_key(no_network):
    store, _ = sb(Resp([]))
    with pytest.raises(RuntimeError):
        store.upsert_metrics_day({"day": "2026-12-22"})
    assert SupabaseRevenueStore(URL, "a.%%%.c", client=FakeClient()).configured


def test_booleans_are_not_amounts(store):
    with pytest.raises(RevenueStoreError):
        store.upsert_deal(1, "new", "p", True, 0)


def test_sqlite_columns_match_the_supabase_migration(store):
    import re
    from pathlib import Path
    sql = (Path(__file__).resolve().parents[1] / "supabase" / "migrations"
           / "20261226000000_revenue_workflow.sql").read_text()
    tables = dict(re.findall(r"create table if not exists public\.(\w+) \((.*?)\n\);", sql, re.S))
    assert set(tables) == {"gc_agency_sequences", "gc_agency_touches", "gc_agency_replies",
                           "gc_agency_deals", "gc_agency_invoices", "gc_agency_metrics_daily"}
    for table, body in tables.items():
        expected = [line.split()[0] for line in body.splitlines()
                    if re.match(r"^    [a-z_]+ ", line)
                    and line.split()[0] not in ("check", "constraint", "unique")]
        actual = [r[1] for r in store.conn.execute(f"PRAGMA table_info({table})")]
        assert actual == expected, table


def test_approve_touch_checks_the_configured_postal_address(store):
    seq = store.start_sequence(7)
    tid = store.save_draft(seq, draft_for(1))
    with pytest.raises(RevenueStoreError, match="not configured"):
        store.approve_touch(tid, "owner", postal_address="")
    with pytest.raises(RevenueStoreError, match="postal address"):
        store.approve_touch(tid, "owner", postal_address="PO Box 9, Elsewhere, IN 47000")
    assert store.touch(tid)["status"] == "awaiting_approval"
    row = store.approve_touch(tid, "owner", postal_address=SENDER["postal_address"])
    assert row["status"] == "approved"


def test_sqlite_locks_content_once_approved(store):
    import sqlite3
    seq = store.start_sequence(7)
    tid = store.save_draft(seq, draft_for(1))
    store.conn.execute("UPDATE gc_agency_touches SET body=body WHERE id=?", (tid,))  # pending: allowed
    store.approve_touch(tid, "owner", postal_address=SENDER["postal_address"])
    for sql in ("UPDATE gc_agency_touches SET body='tampered' WHERE id=?",
                "UPDATE gc_agency_touches SET subject='tampered' WHERE id=?",
                "UPDATE gc_agency_touches SET approved_by='someone else' WHERE id=?",
                "UPDATE gc_agency_touches SET status='awaiting_approval' WHERE id=?"):
        with pytest.raises(sqlite3.IntegrityError, match="locked"):
            store.conn.execute(sql, (tid,))
    store.mark_sent(tid, "gmail-1")  # the normal path still works
    with pytest.raises(sqlite3.IntegrityError, match="locked"):
        store.conn.execute("UPDATE gc_agency_touches SET body='after send' WHERE id=?", (tid,))
    assert store.touch(tid)["status"] == "sent"


def test_touch_content_lock_migration_is_additive_with_rollback():
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "supabase"
    sql = (root / "migrations" / "20261226180000_revenue_touch_content_lock.sql").read_text()
    down = (root / "rollback" / "20261226180000_revenue_touch_content_lock_down.sql").read_text()
    code = "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("--")).lower()
    assert "create or replace function public.gc_agency_touches_lock_content()" in code
    assert "set search_path = ''" in code
    assert "before update on public.gc_agency_touches" in code
    assert "revoke all on function public.gc_agency_touches_lock_content() from public, anon, authenticated" in code
    assert not re.search(r"\b(alter\s+table|drop\s+table|drop\s+column|delete\s+from|truncate)\b", code)
    assert not re.search(r"grant[^;]*\bto\s+(anon|authenticated|public)\b", code)
    for column in ("subject", "body", "footer_present", "approved_by", "approved_at"):
        assert f"new.{column} is distinct from old.{column}" in code
    down_code = "\n".join(line for line in down.splitlines() if not line.lstrip().startswith("--")).lower()
    assert re.findall(r"drop\s+(trigger|function)\s+if\s+exists", down_code) == ["trigger", "function"]
    assert "cascade" not in down_code and "table" not in down_code.replace("on public.gc_agency_touches", "")
