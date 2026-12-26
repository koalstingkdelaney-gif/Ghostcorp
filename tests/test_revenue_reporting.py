"""Tests for app.revenue_reporting, the reporting reads on both revenue store
backends, the /api/revenue/rollup/auto and /api/revenue/digest routes, and
the disabled revenue-daily workflow file.

SQLite in memory plus a fake PostgREST client; no network, mail or payment
provider is touched (httpx.Client is patched to fail). Nothing is sent.
"""
import itertools
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main, revenue_reporting as rr
from app.outreach_sequencer import render_touch
from app.revenue_pipeline import PipelineState, StoreApprovalQueue
from app.revenue_store import RevenueStoreError, SqliteRevenueStore, SupabaseRevenueStore
from app.store import Store

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "revenue-daily.yml"
SENDER = {"business_name": "GhostCorp Web Studio",
          "postal_address": "PO Box 4821, Springfield, IL 62701"}
URL = "https://example-project.supabase.co"
KEY = "service-role-test-key"
TZ = "America/Indiana/Indianapolis"


def utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


class Clock:
    def __init__(self, start=utc(2026, 10, 1, 12)):
        self.now = start

    def __call__(self):
        return self.now


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a real httpx.Client must never be created in these tests")
    monkeypatch.setattr(httpx, "Client", refuse)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def rev(clock):
    s = SqliteRevenueStore(":memory:", clock=clock)
    yield s
    s.close()


def _lead(lead_id):
    return {"id": lead_id, "name": f"Biz {lead_id}", "email": f"owner{lead_id}@biz{lead_id}.com",
            "city": "Connersville", "prospect_key": f"pk-{lead_id}"}


_PROVIDER_IDS = itertools.count(1)


def send(store, clock, lead_id, at):
    """Record one sent touch 1 for lead_id at ``at`` (nothing is sent)."""
    clock.now = at
    seq = store.start_sequence(lead_id)
    draft = {"lead_id": lead_id, "touch_number": 1, **render_touch(_lead(lead_id), 1, SENDER)}
    tid = store.save_draft(seq, draft)
    store.approve_touch(tid, "Owner")
    store.mark_sent(tid, f"provider-msg-{next(_PROVIDER_IDS)}")
    return tid


def reply(store, clock, lead_id, at, label):
    clock.now = at
    return store.record_reply(lead_id, f"owner{lead_id}@biz{lead_id}.com", "Re: hi", "text",
                              label, 0.9)


def deal_path(store, clock, lead_id, steps, package="AI Front Desk", upfront=299, monthly=149):
    """steps: list of (stage, at). The first creates the deal."""
    (first_stage, first_at), rest = steps[0], steps[1:]
    clock.now = first_at
    deal_id = store.upsert_deal(lead_id, first_stage, package, upfront, monthly)
    for stage, at in rest:
        clock.now = at
        store.set_deal_stage(deal_id, stage)
    return deal_id


def agency_with_leads(*created):
    agency = Store(":memory:")
    for i, at in enumerate(created, start=1):
        assert agency.add_lead({"name": f"Lead {i}", "email": f"l{i}@lead{i}.com",
                                "city": "Connersville", "prospect_key": f"lk-{i}",
                                "created_at": at}) == "added"
    return agency


# ==========================================================================
# Windows
# ==========================================================================

def test_local_day_window_handles_dst_and_plain_days():
    lo, hi = rr.local_day_window("2026-11-01", TZ)           # fall back: 25 h
    assert (lo, hi) == (utc(2026, 11, 1, 4), utc(2026, 11, 2, 5))
    lo, hi = rr.local_day_window("2027-03-14", TZ)           # spring forward: 23 h
    assert hi - lo == timedelta(hours=23)
    lo, hi = rr.local_day_window(date(2026, 12, 26), TZ)
    assert (lo, hi) == (utc(2026, 12, 26, 5), utc(2026, 12, 27, 5))
    lo, hi = rr.local_day_window("2026-12-21", TZ, days=7)
    assert hi - lo == timedelta(days=7)


def test_window_and_day_validation():
    for bad in ("2026-13-01", "12/26/2026", "", None, 20261226, datetime(2026, 12, 26)):
        with pytest.raises(rr.ReportingError):
            rr.local_day_window(bad, TZ)
    with pytest.raises(rr.ReportingError):
        rr.local_day_window("2026-12-26", "Mars/Olympus_Mons")


def test_default_report_day_is_yesterday_in_indiana():
    # 03:00Z on the 27th is still the 26th in Indiana, so yesterday is the 25th.
    assert rr.default_report_day(utc(2026, 12, 27, 3)) == date(2026, 12, 25)
    assert rr.default_report_day(utc(2026, 12, 27, 5)) == date(2026, 12, 26)
    assert rr.default_report_day(datetime(2026, 12, 27, 5)) == date(2026, 12, 26)  # naive = UTC


# ==========================================================================
# Deriving events: DST scenario (fall back, 1 Nov 2026, a 25-hour local day)
# ==========================================================================

def build_dst_scenario(rev, clock):
    send(rev, clock, 1, utc(2026, 11, 1, 3, 59, 59))       # A: Oct 31 23:59:59 EDT -> out
    send(rev, clock, 2, utc(2026, 11, 1, 4, 0, 0))         # B: Nov 1 00:00 EDT -> in
    send(rev, clock, 3, utc(2026, 11, 1, 5, 30))           # C: 01:30 EDT (first) -> in
    send(rev, clock, 4, utc(2026, 11, 1, 6, 30))           # D: 01:30 EST (second) -> in
    send(rev, clock, 5, utc(2026, 11, 2, 4, 30))           # E: Nov 1 23:30 EST -> in
    send(rev, clock, 6, utc(2026, 11, 2, 5, 0, 0))         # F: Nov 2 00:00 EST -> out
    reply(rev, clock, 1, utc(2026, 11, 1, 3, 0), "question")     # Oct 31 -> out
    reply(rev, clock, 2, utc(2026, 11, 2, 4, 45), "interested")  # in, positive
    reply(rev, clock, 3, utc(2026, 11, 1, 12, 0), "bounce")      # bounce, not a reply
    reply(rev, clock, 4, utc(2026, 11, 1, 15, 0), "stop")        # opt-out + reply
    reply(rev, clock, 5, utc(2026, 11, 1, 16, 0), "auto_reply")  # ignored
    deal_path(rev, clock, 2, [("replied", utc(2026, 11, 1, 10)),
                              ("demo_booked", utc(2026, 11, 2, 4, 50))])          # demo in
    deal_path(rev, clock, 50, [("replied", utc(2026, 10, 28, 15)),
                               ("demo_booked", utc(2026, 10, 30, 15)),
                               ("proposal_sent", utc(2026, 11, 1, 14))])         # proposal in
    deal_path(rev, clock, 51, [("replied", utc(2026, 10, 27, 15)),
                               ("demo_booked", utc(2026, 10, 28, 15)),
                               ("proposal_sent", utc(2026, 10, 29, 15)),
                               ("won", utc(2026, 11, 2, 4, 59, 59))])            # won in
    deal_path(rev, clock, 52, [("replied", utc(2026, 10, 27, 15)),
                               ("demo_booked", utc(2026, 11, 2, 5, 0))])         # Nov 2 -> out
    return agency_with_leads("2026-11-01T04:00:00Z", "2026-11-02T05:00:00Z",
                             "2026-11-01T03:59:59Z", "2026-11-02T04:59:59Z")


EXPECTED_NOV_1 = {"day": "2026-11-01", "leads_found": 2, "emails_sent": 4, "replies": 2,
                  "positive_replies": 1, "bounces": 1, "opt_outs": 1, "demos_booked": 1,
                  "proposals_sent": 1, "deals_won": 1, "revenue_usd": 448}


def test_events_from_store_across_the_fall_back_dst_day(rev, clock):
    agency = build_dst_scenario(rev, clock)
    events = rr.events_from_store(rev, agency, "2026-11-01")
    assert all(e["at"] == "2026-11-01" for e in events)
    kinds = sorted(e["kind"] for e in events)
    assert kinds == sorted(["email_sent"] * 4 + ["reply", "reply", "bounce", "opt_out",
                                                 "demo_booked", "proposal_sent", "deal_won",
                                                 "lead_found", "lead_found"])
    sent_leads = sorted(e["lead_id"] for e in events if e["kind"] == "email_sent")
    assert sent_leads == [2, 3, 4, 5]
    labels = sorted(e["label"] for e in events if e["kind"] == "reply")
    assert labels == ["interested", "stop"]
    won = [e for e in events if e["kind"] == "deal_won"]
    assert won[0]["amount"] == 448
    derived = rr.derive_events(rev, agency, "2026-11-01")
    assert derived["window"]["start_utc"] == "2026-11-01T04:00:00+00:00"
    assert derived["window"]["end_utc"] == "2026-11-02T05:00:00+00:00"
    assert any("auto-reply" in note for note in derived["notes"])


def test_neighbouring_days_get_the_excluded_rows(rev, clock):
    agency = build_dst_scenario(rev, clock)
    oct31 = rr.rollup_from_store(rev, agency, "2026-10-31", now=utc(2026, 12, 1))["metrics"]
    assert (oct31["emails_sent"], oct31["replies"], oct31["leads_found"]) == (1, 1, 1)
    nov2 = rr.rollup_from_store(rev, agency, "2026-11-02", now=utc(2026, 12, 1))["metrics"]
    assert (nov2["emails_sent"], nov2["demos_booked"], nov2["leads_found"]) == (1, 1, 1)


def test_rollup_from_store_upserts_the_expected_row(rev, clock):
    agency = build_dst_scenario(rev, clock)
    result = rr.rollup_from_store(rev, agency, "2026-11-01", now=utc(2026, 12, 1))
    row = result["metrics"]
    assert {k: row[k] for k in EXPECTED_NOV_1} == EXPECTED_NOV_1
    assert rev.metrics_days_between("2026-11-01", "2026-11-01")[0]["emails_sent"] == 4
    # 1 opt-out in 4 sends is 25%: pause.
    assert result["should_pause_sending"] is True
    assert {f["code"] for f in result["health_flags"]} >= {"opt_out_rate_high", "bounce_rate_high"}
    assert result["partial_day"] is False
    # Re-running replaces the row with fresh counts (idempotent).
    again = rr.rollup_from_store(rev, agency, "2026-11-01", now=utc(2026, 12, 1))
    assert {k: again["metrics"][k] for k in EXPECTED_NOV_1} == EXPECTED_NOV_1
    assert len(rev.metrics_days_between("2026-10-01", "2026-12-31")) == 1


def test_rollup_refuses_future_days_and_flags_today_as_partial(rev):
    now = utc(2026, 12, 27, 15)  # 10:00 EST on the 27th
    with pytest.raises(rr.ReportingError):
        rr.rollup_from_store(rev, None, "2026-12-28", now=now)
    today = rr.rollup_from_store(rev, None, "2026-12-27", now=now)
    assert today["partial_day"] is True
    assert today["metrics"]["emails_sent"] == 0
    assert any("leads_found not derived" in n for n in today["notes"])


def test_spring_forward_day_excludes_the_next_local_midnight(rev, clock):
    send(rev, clock, 1, utc(2027, 3, 14, 5, 0))     # Mar 14 00:00 EST -> in
    send(rev, clock, 2, utc(2027, 3, 15, 3, 59))    # Mar 14 23:59 EDT -> in
    send(rev, clock, 3, utc(2027, 3, 15, 4, 30))    # Mar 15 00:30 EDT -> out
    events = rr.events_from_store(rev, None, "2027-03-14")
    assert sorted(e["lead_id"] for e in events if e["kind"] == "email_sent") == [1, 2]


def test_local_midnight_edges_on_a_plain_winter_day(rev, clock):
    send(rev, clock, 1, utc(2026, 12, 26, 4, 59, 59, 999999))   # 25th 23:59:59.999999
    send(rev, clock, 2, utc(2026, 12, 26, 5, 0, 0))             # 26th 00:00
    send(rev, clock, 3, utc(2026, 12, 27, 4, 59, 59, 500000))   # 26th 23:59:59.5
    send(rev, clock, 4, utc(2026, 12, 27, 5, 0, 0))             # 27th 00:00
    events = rr.events_from_store(rev, None, "2026-12-26")
    assert sorted(e["lead_id"] for e in events) == [2, 3]
    # Naive UTC bucketing (what daily_rollup does with raw timestamps) would differ.
    raw = [{"kind": "email_sent", "at": t["sent_at"]} for t in rev.list_touches()]
    from app.revenue_metrics import daily_rollup
    assert daily_rollup(raw, "2026-12-26")["emails_sent"] == 2  # touches 1 and 2 by UTC day
    assert rr.rollup_from_store(rev, None, "2026-12-26",
                                now=utc(2027, 1, 1))["metrics"]["emails_sent"] == 2


def test_unsent_touches_are_not_counted(rev, clock):
    clock.now = utc(2026, 12, 26, 15)
    seq = rev.start_sequence(9)
    rev.save_draft(seq, {"lead_id": 9, "touch_number": 1, **render_touch(_lead(9), 1, SENDER)})
    assert rr.events_from_store(rev, None, "2026-12-26") == []


# ==========================================================================
# Store reporting reads
# ==========================================================================

def test_store_reporting_reads_validate_windows(rev):
    with pytest.raises(RevenueStoreError):
        rev.sent_touches_between(utc(2026, 12, 27), utc(2026, 12, 26))
    with pytest.raises(RevenueStoreError):
        rev.replies_received_between("not a time", utc(2026, 12, 26))
    with pytest.raises(RevenueStoreError):
        rev.metrics_days_between("2026-12-27", "2026-12-26")
    assert rev.list_deals() == []


class FakePostgrest:
    """Serves table rows by name and records request URLs. Filters other than
    the path are ignored on purpose: the adapter must apply the exact window
    itself, so returning extra rows tests that."""

    def __init__(self, tables):
        self.tables = tables
        self.calls = []
        self.metrics = {}

    def request(self, method, url, **kwargs):
        params = kwargs.get("params")
        full = unquote(str(httpx.URL(url, params=params) if params is not None else httpx.URL(url)))
        self.calls.append((method, full))
        table = httpx.URL(url).path.rsplit("/", 1)[-1]
        req = httpx.Request(method, url)
        if method == "POST" and table == "gc_agency_metrics_daily":
            row = {**kwargs["json"]}
            self.metrics[row["day"]] = row
            return httpx.Response(201, json=[row], request=req)
        if method != "GET":
            raise AssertionError(f"unexpected {method} {full}")
        offset = int((params or {}).get("offset", 0))
        rows = self.tables.get(table, []) if offset == 0 else []
        if table == "gc_agency_touches" and (params or {}).get("status") == "eq.sent":
            rows = [r for r in rows if r["status"] == "sent"]
        return httpx.Response(200, json=rows, request=req)


def _dump(rev, table):
    return [dict(r) for r in rev.conn.execute(f"SELECT * FROM {table} ORDER BY id")]


def test_supabase_backend_derives_the_same_rollup(rev, clock):
    agency = build_dst_scenario(rev, clock)
    touches = _dump(rev, "gc_agency_touches")
    for t in touches:
        t["footer_present"] = bool(t["footer_present"])
    fake = FakePostgrest({
        "gc_agency_touches": touches,
        "gc_agency_sequences": _dump(rev, "gc_agency_sequences"),
        "gc_agency_replies": _dump(rev, "gc_agency_replies"),
        "gc_agency_deals": _dump(rev, "gc_agency_deals"),
    })
    sb = SupabaseRevenueStore(URL, KEY, client=fake, clock=clock)
    result = rr.rollup_from_store(sb, agency, "2026-11-01", now=utc(2026, 12, 1))
    assert {k: result["metrics"][k] for k in EXPECTED_NOV_1} == EXPECTED_NOV_1
    assert fake.metrics["2026-11-01"]["emails_sent"] == 4
    urls = [u for m, u in fake.calls if m == "GET"]
    assert any("gc_agency_touches?" in u and "status=eq.sent" in u
               and "sent_at=gte.2026-11-01T04:00:00Z" in u for u in urls)
    assert any("gc_agency_replies?" in u and "received_at=gte.2026-11-01T04:00:00Z" in u
               for u in urls)
    assert any("gc_agency_sequences?" in u and "id=in.(" in u for u in urls)
    # Read-only apart from the one metrics upsert.
    assert [m for m, _ in fake.calls if m != "GET"] == ["POST"]


def test_supabase_metrics_days_between_filters_in_python(clock):
    fake = FakePostgrest({"gc_agency_metrics_daily": [
        {"day": "2026-12-20", "emails_sent": 1}, {"day": "2026-12-21", "emails_sent": 2},
        {"day": "2026-12-27", "emails_sent": 3}, {"day": "2026-12-28", "emails_sent": 4}]})
    sb = SupabaseRevenueStore(URL, KEY, client=fake, clock=clock)
    days = [r["day"] for r in sb.metrics_days_between("2026-12-21", "2026-12-27")]
    assert days == ["2026-12-21", "2026-12-27"]
    assert "day=gte.2026-12-21" in fake.calls[0][1]


# ==========================================================================
# Weekly digest
# ==========================================================================

class ReadStore:
    """Duck-typed read store for digest arithmetic at volumes SQLite setup
    would make slow."""

    def __init__(self, sends=0, replies=(), deals=()):
        self._sends = [{"id": i, "sequence_id": i, "touch_number": 1, "status": "sent",
                        "sent_at": "2026-12-23T15:00:00+00:00", "lead_id": i}
                       for i in range(1, sends + 1)]
        self._replies = [{"id": i, "lead_id": i, "received_at": "2026-12-23T16:00:00+00:00",
                          "label": label} for i, label in enumerate(replies, start=1)]
        self._deals = list(deals)

    def sent_touches_between(self, start, end):
        return list(self._sends)

    def replies_received_between(self, start, end):
        return list(self._replies)

    def list_deals(self, limit=50000):
        return list(self._deals)


@pytest.mark.parametrize("totals,code", [
    ({"emails_sent": 100, "opt_outs": 2, "bounces": 10}, "pause_sending"),   # opt-out wins
    ({"emails_sent": 100, "opt_outs": 1, "bounces": 4}, "clean_list"),       # 1% is not > 1%
    ({"emails_sent": 100, "opt_outs": 0, "bounces": 3}, "keep_going"),       # 3% is not > 3%
    ({"emails_sent": 150, "positive_replies": 0}, "rewrite_offer_or_targeting"),
    ({"emails_sent": 149, "positive_replies": 0}, "keep_going"),
    ({"emails_sent": 400, "positive_replies": 1}, "keep_going"),
    ({"emails_sent": 0}, "review_approval_queue"),
    ({}, "review_approval_queue"),
])
def test_next_action_rules(totals, code):
    action = rr.next_action(totals)
    assert action["code"] == code
    assert action["message"]


def test_digest_benchmark_comparison_per_100_sends():
    at = rr.weekly_digest(ReadStore(sends=1000, replies=["interested"] * 5), "2026-12-27")
    assert at["numbers"]["positive_replies_per_100_sends"] == 0.5
    assert at["numbers"]["benchmark_per_100_sends"] == 0.45
    assert at["numbers"]["benchmark_status"] == "at_or_above"
    below = rr.weekly_digest(ReadStore(sends=1000, replies=["interested"] * 4), "2026-12-27")
    assert below["numbers"]["benchmark_status"] == "below"
    small = rr.weekly_digest(ReadStore(sends=20, replies=["interested"]), "2026-12-27")
    assert small["numbers"]["benchmark_status"] == "sample_too_small"
    zero = rr.weekly_digest(ReadStore(sends=200, replies=["not_now", "question"]), "2026-12-27")
    assert zero["next_action"]["code"] == "rewrite_offer_or_targeting"
    assert zero["numbers"]["replies"] == 2 and zero["numbers"]["positive_replies"] == 0
    none = rr.weekly_digest(ReadStore(), "2026-12-27")
    assert none["numbers"]["positive_replies_per_100_sends"] is None
    assert none["next_action"]["code"] == "review_approval_queue"
    assert "n/a per 100 sends" in none["text"]


def test_digest_bounce_and_opt_out_rates():
    d = rr.weekly_digest(ReadStore(sends=100, replies=["bounce"] * 4 + ["stop"]), "2026-12-27")
    n = d["numbers"]
    assert (n["bounces"], n["bounce_rate_pct"], n["opt_outs"], n["opt_out_rate_pct"]) == (4, 4.0, 1, 1.0)
    assert d["next_action"]["code"] == "clean_list"
    assert "bounce_rate_high" in {f["code"] for f in d["health_flags"]}


def test_weekly_digest_from_sqlite(rev, clock):
    # Week of Mon 21 Dec to Sun 27 Dec 2026 (Indiana).
    send(rev, clock, 1, utc(2026, 12, 21, 15))
    send(rev, clock, 2, utc(2026, 12, 22, 15))
    send(rev, clock, 3, utc(2026, 12, 28, 4, 59))       # Sun 27th 23:59 EST -> in
    send(rev, clock, 4, utc(2026, 12, 21, 4, 59))       # Sun 20th -> out
    reply(rev, clock, 1, utc(2026, 12, 22, 18), "interested")
    reply(rev, clock, 2, utc(2026, 12, 23, 18), "bounce")
    deal_path(rev, clock, 1, [("replied", utc(2026, 12, 22, 18)),
                              ("demo_booked", utc(2026, 12, 23, 18)),
                              ("proposal_sent", utc(2026, 12, 24, 18)),
                              ("won", utc(2026, 12, 26, 18))])                 # won this week
    deal_path(rev, clock, 20, [("replied", utc(2026, 12, 1, 18)),
                               ("demo_booked", utc(2026, 12, 2, 18)),
                               ("proposal_sent", utc(2026, 12, 3, 18)),
                               ("won", utc(2026, 12, 4, 18))],
              package="AI Website", upfront=499, monthly=0)                 # won earlier
    deal_path(rev, clock, 21, [("replied", utc(2026, 12, 10, 18)),
                               ("demo_booked", utc(2026, 12, 11, 18)),
                               ("proposal_sent", utc(2026, 12, 22, 18))])     # open, proposal in
    deal_path(rev, clock, 22, [("replied", utc(2026, 12, 20, 18)),
                               ("demo_booked", utc(2026, 12, 21, 18))],
              package="AI Website", upfront=499, monthly=0)                 # open, demo in

    d = rr.weekly_digest(rev, "2026-12-27")
    n = d["numbers"]
    assert (d["week_start"], d["week_ending"]) == ("2026-12-21", "2026-12-27")
    assert (n["emails_sent"], n["replies"], n["positive_replies"], n["bounces"]) == (3, 1, 1, 1)
    assert n["positive_replies_per_100_sends"] == 33.333
    assert n["benchmark_status"] == "sample_too_small"
    assert (n["demos_booked"], n["proposals_sent"], n["deals_won"]) == (2, 1, 1)
    assert n["booked_value_usd"] == 448
    assert (n["mrr_usd"], n["new_mrr_usd"], n["won_deals_all_time"]) == (149, 149, 2)
    assert n["open_deals"] == 2
    assert n["pipeline_weighted_first_invoice_usd"] == pytest.approx(224.0 + 149.7)
    assert n["leads_found"] is None
    assert len(d["per_day"]) == 7 and sum(r["emails_sent"] for r in d["per_day"]) == 3
    # 1 bounce in 3 sends is above 3%.
    assert d["next_action"]["code"] == "clean_list"
    assert d["sends_anything"] is False
    assert "Sends: 3" in d["text"] and "nothing was sent" in d["text"]
    assert "| Sends | 3 |" in d["markdown"] and "`clean_list`" in d["markdown"]
    assert "$149/month (+$149 this week)" in d["text"]
    with pytest.raises(rr.ReportingError):
        rr.weekly_digest(rev, "27/12/2026")


# ==========================================================================
# Routes
# ==========================================================================

TOKEN = "reporting-api-secret"
H = {"X-Federation-Admin": TOKEN}


@pytest.fixture
def api(monkeypatch, clock):
    monkeypatch.setattr(main, "FEDERATION_ADMIN_TOKEN", TOKEN)
    monkeypatch.setattr(main, "store", Store(":memory:"))
    revenue = SqliteRevenueStore(":memory:", clock=clock)
    state = PipelineState(":memory:")
    monkeypatch.setattr(main, "revenue_store", revenue)
    monkeypatch.setattr(main, "pipeline_state", state)
    monkeypatch.setattr(main, "approval_queue", StoreApprovalQueue(
        revenue, state, lambda: main.store, postal_address=lambda: ""))
    monkeypatch.setattr(main.settings, "paused", False)
    # 10:00 EST on Sun 27 Dec 2026: "yesterday" is the 26th, the 28th is future.
    monkeypatch.setattr(rr, "_utc_now", lambda: utc(2026, 12, 27, 15))
    return TestClient(main.app), revenue


def test_routes_require_the_owner_token(api):
    client, _ = api
    assert client.post("/api/revenue/rollup/auto", json={}).status_code == 403
    assert client.post("/api/revenue/rollup/auto", json={},
                       headers={"X-Federation-Admin": "wrong"}).status_code == 403
    assert client.get("/api/revenue/digest").status_code == 403
    assert client.get("/api/revenue/digest?week_ending=2026-12-27",
                      headers={"X-Federation-Admin": "wrong"}).status_code == 403


def test_rollup_auto_route_defaults_to_yesterday_and_pauses_on_opt_outs(api, clock):
    client, revenue = api
    send(revenue, clock, 1, utc(2026, 12, 26, 15))
    send(revenue, clock, 2, utc(2026, 12, 26, 16))
    reply(revenue, clock, 2, utc(2026, 12, 26, 18), "stop")
    r = client.post("/api/revenue/rollup/auto", headers=H, json={})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["metrics"]["day"] == "2026-12-26"
    assert (body["metrics"]["emails_sent"], body["metrics"]["opt_outs"]) == (2, 1)
    assert body["should_pause_sending"] is True and body["sending_paused"] is True
    assert body["outbound_contact"] == "disabled"
    assert r.headers["cache-control"] == "no-store"
    explicit = client.post("/api/revenue/rollup/auto", headers=H, json={"day": "2026-12-25"})
    assert explicit.status_code == 200 and explicit.json()["metrics"]["emails_sent"] == 0
    today = client.post("/api/revenue/rollup/auto", headers=H, json={"day": "2026-12-27"})
    assert today.status_code == 200 and today.json()["partial_day"] is True


def test_rollup_auto_route_rejects_bad_and_future_days(api):
    client, _ = api
    for bad in ("2026-13-01", "12/26/2026", "2026-12-28"):
        r = client.post("/api/revenue/rollup/auto", headers=H, json={"day": bad})
        assert r.status_code == 422, (bad, r.text)
    assert client.post("/api/revenue/rollup/auto", headers=H,
                       json={"day": "2026-12-26T00:00:00Z"}).status_code == 422


def test_rollup_auto_route_respects_the_kill_switch(api, monkeypatch):
    client, _ = api
    monkeypatch.setattr(main.settings, "paused", True)
    assert client.post("/api/revenue/rollup/auto", headers=H, json={}).status_code == 503
    # The digest is read-only and still answers.
    assert client.get("/api/revenue/digest", headers=H).status_code == 200


def test_digest_route(api, clock):
    client, revenue = api
    send(revenue, clock, 1, utc(2026, 12, 23, 15))
    r = client.get("/api/revenue/digest", headers=H)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["week_ending"] == "2026-12-26" and body["week_start"] == "2026-12-20"
    assert body["numbers"]["emails_sent"] == 1 and body["numbers"]["leads_found"] == 0
    assert body["sends_anything"] is False and body["outbound_contact"] == "disabled"
    assert body["text"] and body["markdown"].startswith("## GhostCorp revenue digest")
    assert r.headers["cache-control"] == "no-store"
    assert client.get("/api/revenue/digest?week_ending=2026-12-27",
                      headers=H).json()["week_ending"] == "2026-12-27"
    assert client.get("/api/revenue/digest?week_ending=bad", headers=H).status_code == 422


# ==========================================================================
# Workflow file
# ==========================================================================

def _active_lines(text):
    return [line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]


def test_workflow_is_dispatch_only_with_a_commented_schedule():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert text.splitlines()[0] == ("# Disabled until the backend is hosted and the owner "
                                    "enables the schedule.")
    active = _active_lines(text)
    assert not any(re.match(r"\s*schedule\s*:", line) for line in active)
    assert not any("cron" in line for line in active)
    assert any(re.match(r"\s*#\s*schedule:", line) for line in text.splitlines())
    assert any(line.strip() == "workflow_dispatch:" for line in active)
    assert "${{ secrets.GHOSTCORP_API_URL }}" in text
    assert "${{ secrets.GHOSTCORP_OWNER_TOKEN }}" in text
    assert re.search(r'-z "\$API_URL" \|\| -z "\$OWNER_TOKEN"', text)
    assert "exit 1" in text
    assert "/api/revenue/rollup/auto" in text and "/api/revenue/digest" in text
    assert "permissions:\n  contents: read" in text
    assert "\t" not in text and not any(line != line.rstrip() for line in text.splitlines())


def test_workflow_parses_as_yaml_when_pyyaml_is_installed():
    yaml = pytest.importorskip("yaml")
    doc = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    triggers = doc.get("on", doc.get(True))
    assert set(triggers) == {"workflow_dispatch"}
    assert "schedule" not in triggers
    assert doc["permissions"] == {"contents": "read"}


def test_existing_workflows_do_not_reference_the_new_one():
    for path in (ROOT / ".github" / "workflows").glob("*.yml"):
        if path.name != WORKFLOW.name:
            assert "revenue-daily" not in path.read_text(encoding="utf-8")
