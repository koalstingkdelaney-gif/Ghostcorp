import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.revenue_metrics import (
    FUNNEL_STAGES,
    REPLY_RATE_BENCHMARK,
    MetricsError,
    daily_rollup,
    funnel,
    health_flags,
    projection,
    should_pause_sending,
)

ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "supabase" / "migrations" / "20261226000000_revenue_workflow.sql"
ROLLBACK = ROOT / "supabase" / "rollback" / "20261226000000_revenue_workflow_down.sql"
NEW_TABLES = {
    "gc_agency_sequences",
    "gc_agency_touches",
    "gc_agency_replies",
    "gc_agency_deals",
    "gc_agency_invoices",
    "gc_agency_metrics_daily",
}
EXISTING_TABLES = {
    "gc_agency_leads",
    "gc_agency_suppressions",
    "gc_agency_prospect_suppressions",
    "gc_agency_proposals",
    "gc_agency_jobs",
    "gc_agency_audit_log",
}


def _sql(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    # Strip line comments so prose cannot satisfy or break a check.
    return "\n".join(line.split("--", 1)[0] for line in text.splitlines())


# ---------------------------------------------------------------- funnel

def test_funnel_rates_and_overall():
    result = funnel({"leads_found": 100, "emails_sent": 300, "replies": 3, "positive_replies": 1,
                     "demos_booked": 1, "proposals_sent": 1, "deals_won": 1})
    steps = {(s["from"], s["to"]): s["rate"] for s in result["steps"]}
    assert steps[("leads_found", "emails_sent")] == 3.0  # not clamped: 3 touches per lead
    assert steps[("emails_sent", "replies")] == pytest.approx(0.01)
    assert steps[("replies", "positive_replies")] == pytest.approx(1 / 3)
    assert result["overall"]["rate"] == pytest.approx(0.01)
    assert [s["stage"] for s in result["stages"]] == list(FUNNEL_STAGES)
    assert len(result["steps"]) == len(FUNNEL_STAGES) - 1


def test_funnel_zero_denominator_is_none_not_error():
    result = funnel({})
    assert all(step["rate"] is None for step in result["steps"])
    assert result["overall"]["rate"] is None
    partial = funnel({"leads_found": 10, "emails_sent": 0, "replies": 0})
    assert partial["steps"][0]["rate"] == 0.0
    assert partial["steps"][1]["rate"] is None


def test_funnel_custom_stages_and_validation():
    deals = funnel({"new": 10, "replied": 4, "won": 1}, stages=("new", "replied", "won"))
    assert deals["steps"][0]["rate"] == pytest.approx(0.4)
    assert deals["overall"]["rate"] == pytest.approx(0.1)
    with pytest.raises(MetricsError):
        funnel({"leads_found": -1})
    with pytest.raises(MetricsError):
        funnel({"leads_found": 1.5})
    with pytest.raises(MetricsError):
        funnel({"leads_found": True})
    with pytest.raises(MetricsError):
        funnel({}, stages=("only",))
    with pytest.raises(MetricsError):
        funnel({}, stages=("a", "a"))
    with pytest.raises(MetricsError):
        funnel([1, 2])


# ---------------------------------------------------------- daily_rollup

def _events():
    day = "2026-12-26"
    return [
        {"kind": "lead_found", "at": f"{day}T09:00:00Z"},
        {"kind": "lead_found", "at": f"{day}T09:05:00Z"},
        {"kind": "email_sent", "at": f"{day}T10:00:00Z"},
        {"kind": "email_sent", "at": f"{day}T10:01:00Z"},
        {"kind": "email_sent", "at": datetime(2026, 12, 26, 11, tzinfo=timezone.utc)},
        {"kind": "reply", "at": f"{day}T12:00:00+00:00", "label": "Interested"},
        {"kind": "reply", "at": f"{day}T12:30:00Z", "label": "not_interested"},
        {"kind": "reply", "at": f"{day}T12:45:00Z"},
        {"kind": "bounce", "at": date(2026, 12, 26)},
        {"kind": "opt_out", "at": f"{day}T13:00:00Z"},
        {"kind": "demo_booked", "at": f"{day}T14:00:00Z"},
        {"kind": "proposal_sent", "at": f"{day}T15:00:00Z"},
        {"kind": "deal_won", "at": f"{day}T16:00:00Z", "amount": 1500},
        {"kind": "deal_won", "at": f"{day}T17:00:00Z", "amount": 500},
        # Other days are ignored.
        {"kind": "email_sent", "at": "2026-12-25T23:59:59Z"},
        {"kind": "deal_won", "at": "2026-12-27T00:00:00Z", "amount": 9999},
    ]


def test_daily_rollup_counts_every_kind():
    row = daily_rollup(_events(), "2026-12-26")
    assert row == {
        "day": "2026-12-26",
        "leads_found": 2,
        "emails_sent": 3,
        "replies": 3,
        "positive_replies": 1,
        "bounces": 1,
        "opt_outs": 1,
        "demos_booked": 1,
        "proposals_sent": 1,
        "deals_won": 2,
        "revenue_usd": 2000,
    }
    # Output feeds funnel() directly.
    assert funnel(row)["steps"][1]["rate"] == pytest.approx(1.0)


def test_daily_rollup_converts_offsets_to_utc_and_accepts_date_objects():
    # 2026-12-26 20:00 at -05:00 is 2026-12-27 01:00 UTC.
    est = timezone(timedelta(hours=-5))
    events = [{"kind": "email_sent", "at": datetime(2026, 12, 26, 20, tzinfo=est)},
              {"kind": "email_sent", "at": "2026-12-26T20:00:00-05:00"}]
    assert daily_rollup(events, date(2026, 12, 26))["emails_sent"] == 0
    assert daily_rollup(events, datetime(2026, 12, 27, 5))["emails_sent"] == 2


def test_daily_rollup_empty_and_errors():
    empty = daily_rollup([], "2026-12-26")
    assert empty["day"] == "2026-12-26" and empty["emails_sent"] == 0 and empty["revenue_usd"] == 0
    with pytest.raises(MetricsError):
        daily_rollup([{"kind": "mystery", "at": "2026-12-26"}], "2026-12-26")
    with pytest.raises(MetricsError):
        daily_rollup([{"kind": "email_sent"}], "2026-12-26")
    with pytest.raises(MetricsError):
        daily_rollup([{"kind": "email_sent", "at": "yesterday"}], "2026-12-26")
    with pytest.raises(MetricsError):
        daily_rollup([{"kind": "deal_won", "at": "2026-12-26", "amount": -5}], "2026-12-26")
    with pytest.raises(MetricsError):
        daily_rollup([{"kind": "deal_won", "at": "2026-12-26", "amount": 10.5}], "2026-12-26")
    with pytest.raises(MetricsError):
        daily_rollup(["not a dict"], "2026-12-26")
    with pytest.raises(MetricsError):
        daily_rollup([], 20261226)


# ---------------------------------------------------------- health_flags

def _codes(flags):
    return {flag["code"] for flag in flags}


def test_health_flags_nothing_sent_is_empty():
    assert health_flags({"emails_sent": 0}) == []
    assert health_flags({}) == []


def test_health_flags_bounce_threshold_is_strictly_above_three_percent():
    assert "bounce_rate_high" not in _codes(health_flags({"emails_sent": 100, "bounces": 3, "replies": 1}))
    flags = health_flags({"emails_sent": 100, "bounces": 4, "replies": 1})
    bounce = next(f for f in flags if f["code"] == "bounce_rate_high")
    assert bounce["value"] == pytest.approx(0.04)
    assert bounce["severity"] == "warning"


def test_health_flags_opt_out_above_one_percent_pauses_sending():
    ok = health_flags({"emails_sent": 200, "opt_outs": 2, "replies": 1})
    assert "opt_out_rate_high" not in _codes(ok) and not should_pause_sending(ok)
    bad = health_flags({"emails_sent": 200, "opt_outs": 3, "replies": 1})
    flag = next(f for f in bad if f["code"] == "opt_out_rate_high")
    assert flag["severity"] == "critical" and flag["action"] == "pause_sending"
    assert should_pause_sending(bad)


def test_health_flags_zero_replies_after_150_sends():
    assert "zero_replies" not in _codes(health_flags({"emails_sent": 149, "replies": 0}))
    flags = health_flags({"emails_sent": 150, "replies": 0})
    assert "zero_replies" in _codes(flags)
    assert next(f for f in flags if f["code"] == "zero_replies")["action"] == "rewrite_offer_or_targeting"
    # Not double-reported as below benchmark.
    assert "reply_rate_below_benchmark" not in _codes(flags)


def test_health_flags_reply_rate_vs_benchmark():
    assert REPLY_RATE_BENCHMARK == pytest.approx(0.0045)
    small = health_flags({"emails_sent": 100, "replies": 0})
    assert _codes(small) == {"reply_rate_sample_too_small"}
    below = health_flags({"emails_sent": 1000, "replies": 4})  # 0.40%
    assert "reply_rate_below_benchmark" in _codes(below)
    at = health_flags({"emails_sent": 1000, "replies": 5})  # 0.50%
    assert "reply_rate_at_or_above_benchmark" in _codes(at)
    assert all(f["severity"] == "info" for f in at)
    assert "Belkins" in next(f for f in below if f["code"] == "reply_rate_below_benchmark")["message"]


def test_health_flags_combined_and_validation():
    flags = health_flags({"emails_sent": 200, "bounces": 10, "opt_outs": 5, "replies": 0})
    assert {"bounce_rate_high", "opt_out_rate_high", "zero_replies"} <= _codes(flags)
    with pytest.raises(MetricsError):
        health_flags({"emails_sent": -1})
    with pytest.raises(MetricsError):
        health_flags("not a mapping")


# ------------------------------------------------------------ projection

def test_projection_expected_values():
    p = projection(sends_per_week=500, reply_rate=0.01, reply_to_demo=0.4,
                   demo_to_win=0.25, upfront=1500, monthly=300)
    assert p["replies_per_week"] == pytest.approx(5)
    assert p["demos_per_week"] == pytest.approx(2)
    assert p["wins_per_week"] == pytest.approx(0.5)
    assert p["upfront_usd_per_week"] == pytest.approx(750)
    assert p["mrr_added_per_week"] == pytest.approx(150)
    assert p["weeks_per_win"] == pytest.approx(2)
    assert p["sends_per_win"] == pytest.approx(1000)


def test_projection_at_benchmark_and_zero_volume():
    p = projection(1000, REPLY_RATE_BENCHMARK, 0.5, 0.3, 1000, 200)
    assert p["wins_per_week"] == pytest.approx(0.675)
    zero = projection(0, 0.01, 0.5, 0.5, 1000, 100)
    assert zero["wins_per_week"] == 0
    assert zero["weeks_per_win"] is None and zero["sends_per_win"] is None


@pytest.mark.parametrize("kwargs", [
    {"reply_rate": 1.5},
    {"reply_rate": -0.1},
    {"reply_to_demo": "0.5"},
    {"demo_to_win": True},
    {"sends_per_week": -1},
    {"upfront": -1},
    {"monthly": None},
])
def test_projection_rejects_bad_inputs(kwargs):
    args = {"sends_per_week": 100, "reply_rate": 0.01, "reply_to_demo": 0.5,
            "demo_to_win": 0.5, "upfront": 100, "monthly": 10}
    args.update(kwargs)
    with pytest.raises(MetricsError):
        projection(**args)


# ------------------------------------------------- migration text checks

def test_migration_is_additive_only():
    sql = _sql(MIGRATION)
    assert not re.search(r"\bdrop\b", sql, re.IGNORECASE)
    assert not re.search(r"\btruncate\b", sql, re.IGNORECASE)
    assert not re.search(r"\bdelete\s+from\b", sql, re.IGNORECASE)
    assert not re.search(r"alter\s+table[^;]*\b(drop|rename|alter\s+column|type)\b", sql, re.IGNORECASE)
    # The only ALTER TABLE statements enable RLS.
    for stmt in re.findall(r"alter\s+table[^;]*;", sql, re.IGNORECASE):
        assert re.search(r"enable\s+row\s+level\s+security", stmt, re.IGNORECASE), stmt
    # Existing tables are only referenced as foreign-key targets.
    for table in EXISTING_TABLES:
        assert not re.search(rf"create\s+table[^(]*\b{table}\b", sql, re.IGNORECASE)
        assert not re.search(rf"alter\s+table\s+(if\s+exists\s+)?public\.{table}\b", sql, re.IGNORECASE)
        assert not re.search(rf"(revoke|grant)[^;]*\bpublic\.{table}\b", sql, re.IGNORECASE)


def test_every_created_table_has_rls_and_no_client_access():
    sql = _sql(MIGRATION)
    created = set(re.findall(r"create\s+table\s+if\s+not\s+exists\s+public\.(\w+)", sql, re.IGNORECASE))
    assert created == NEW_TABLES
    # Every CREATE TABLE uses IF NOT EXISTS.
    assert len(re.findall(r"create\s+table\b", sql, re.IGNORECASE)) == len(created)
    for table in created:
        assert re.search(rf"alter\s+table\s+public\.{table}\s+enable\s+row\s+level\s+security\s*;",
                         sql, re.IGNORECASE), table
        assert re.search(rf"revoke\s+all\s+on\s+public\.{table}\s+from\s+public,\s*anon,\s*authenticated",
                         sql, re.IGNORECASE), table
    assert not re.search(r"create\s+policy", sql, re.IGNORECASE)
    assert not re.search(r"grant[^;]*\bto\s+(anon|authenticated|public)\b", sql, re.IGNORECASE)


def test_migration_constraints_and_view():
    sql = _sql(MIGRATION)
    compact = re.sub(r"\s+", " ", sql.lower())
    assert "check (status not in ('approved','sent') or footer_present)" in compact
    assert "footer_present boolean not null default false" in compact
    assert "check (touch_number between 1 and 3)" in compact
    assert "check (char_length(snippet) <= 500)" in compact
    assert "amount_usd integer not null check (amount_usd >= 0)" in compact
    assert "day date primary key" in compact
    for stage in ("new", "replied", "demo_booked", "proposal_sent", "won", "lost"):
        assert f"'{stage}'" in compact
    assert "create or replace view public.gc_agency_funnel" in compact
    assert "security_invoker = true" in compact
    assert "revoke all on public.gc_agency_funnel from public, anon, authenticated" in compact
    for fk_index in ("gc_agency_sequences(lead_id)", "gc_agency_touches(sequence_id)",
                     "gc_agency_replies(lead_id", "gc_agency_deals(lead_id)", "gc_agency_invoices(deal_id)"):
        assert f"on public.{fk_index}" in compact, fk_index


def test_rollback_drops_only_new_objects():
    sql = _sql(ROLLBACK)
    dropped = re.findall(r"drop\s+(table|view)\s+if\s+exists\s+public\.(\w+)\s*;", sql, re.IGNORECASE)
    names = {name for _, name in dropped}
    assert names == NEW_TABLES | {"gc_agency_funnel"}
    assert len(re.findall(r"\bdrop\b", sql, re.IGNORECASE)) == len(dropped)
    assert not re.search(r"\bcascade\b", sql, re.IGNORECASE)
    for table in EXISTING_TABLES:
        assert table not in sql
    # Children are dropped before their parents.
    order = [name for _, name in dropped]
    assert order.index("gc_agency_touches") < order.index("gc_agency_sequences")
    assert order.index("gc_agency_invoices") < order.index("gc_agency_deals")
    assert order.index("gc_agency_funnel") < order.index("gc_agency_deals")
