"""Invariants of the offline revenue-loop dry run (scripts/revenue_pipeline_dryrun.py)."""
import json
import socket
import sqlite3
from collections import Counter, defaultdict

import pytest

from app import outreach_sequencer as seq
from scripts import revenue_pipeline_dryrun as dryrun

SMALL = dict(days=10, seed=11, leads=60)


def _run(tmp_path, name="run", **overrides):
    cfg = dryrun.DryRunConfig(**{**SMALL, **overrides})
    out_dir = tmp_path / name
    out_dir.mkdir()
    report = dryrun.run_simulation(cfg, db_dir=out_dir, environ={})
    return report, sqlite3.connect(report["database_path"])


@pytest.fixture(scope="module")
def small_run(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("dryrun")
    report, conn = _run(tmp, reply_rate_scale=3.0)
    conn.row_factory = sqlite3.Row
    yield report, conn
    conn.close()


def _sent_touches(conn):
    return conn.execute(
        "SELECT t.*, s.lead_id FROM gc_agency_touches t "
        "JOIN gc_agency_sequences s ON s.id = t.sequence_id WHERE t.status='sent'").fetchall()


def test_runs_offline_and_reports_nothing_sent(small_run):
    report, _ = small_run
    safety = report["safety"]
    assert safety["real_emails_sent"] == 0
    assert safety["gmail_api_calls"] == 0
    assert safety["network_connections_attempted"] == 0
    assert safety["network_used"] is False
    assert report["outreach"]["touches_recorded_sent_simulated"] > 0
    assert report["inbox"]["replies_by_label"], "scaled rates should produce replies"


def test_no_lead_gets_more_than_three_touches(small_run):
    _, conn = small_run
    per_lead = Counter(row["lead_id"] for row in _sent_touches(conn))
    assert per_lead and max(per_lead.values()) <= seq.MAX_TOUCH
    numbers = defaultdict(list)
    for row in _sent_touches(conn):
        numbers[row["lead_id"]].append(row["touch_number"])
    for touch_numbers in numbers.values():
        assert sorted(touch_numbers) == list(range(1, len(touch_numbers) + 1))


def test_no_touch_after_stop_bounce_or_reply(small_run):
    _, conn = small_run
    first_reply = {}
    for row in conn.execute("SELECT lead_id, MIN(received_at) AS at FROM gc_agency_replies "
                            "GROUP BY lead_id"):
        first_reply[row["lead_id"]] = row["at"]
    assert first_reply, "expected some replies in the scaled run"
    for row in _sent_touches(conn):
        stop_at = first_reply.get(row["lead_id"])
        if stop_at is not None:
            assert row["sent_at"] < stop_at, (row["lead_id"], row["sent_at"], stop_at)
    # Suppressed addresses never receive a touch recorded after their suppression reply.
    suppressed = {r[0] for r in conn.execute("SELECT email FROM suppressions")}
    assert suppressed
    stopped = {r[0] for r in conn.execute(
        "SELECT lead_id FROM gc_agency_replies WHERE label IN ('stop','bounce')")}
    leads = {r[0]: r[1] for r in conn.execute("SELECT id, email FROM leads")}
    assert {leads[i] for i in stopped} <= suppressed


def test_daily_cap_respected(tmp_path):
    report, conn = _run(tmp_path, daily_cap=7, leads=80)
    per_day = Counter(row[0][:10] for row in conn.execute(
        "SELECT sent_at FROM gc_agency_touches WHERE status='sent'"))
    conn.close()
    assert max(per_day.values()) == 7
    assert report["outreach"]["max_sent_in_one_day"] == 7
    assert all(day["emails_sent"] <= 7 for day in report["metrics"]["daily"])


def test_default_cap_is_25_and_above_25_refused(tmp_path):
    report, conn = _run(tmp_path, leads=120)
    conn.close()
    assert report["outreach"]["max_sent_in_one_day"] <= 25
    with pytest.raises(ValueError):
        dryrun.run_simulation(dryrun.DryRunConfig(daily_cap=26), environ={})


def test_every_sent_touch_has_footer_and_approver(small_run):
    _, conn = small_run
    rows = _sent_touches(conn)
    assert rows
    for row in rows:
        assert row["footer_present"] == 1
        assert row["approved_by"] == dryrun.DRYRUN_APPROVER
        assert row["approved_at"] and row["provider_message_id"].startswith("dryrun-")
        assert seq.OPT_OUT_LINE in row["body"]
        assert dryrun.SAMPLE_POSTAL_ADDRESS in row["body"]
    queued = conn.execute("SELECT status, approved_by FROM outreach_approval_queue").fetchall()
    assert len(queued) == len(rows)
    assert {(r["status"], r["approved_by"]) for r in queued} == {("approved", "dryrun-owner")}


def test_only_fictional_reserved_domains(small_run):
    _, conn = small_run
    for (email,) in conn.execute("SELECT email FROM leads"):
        domain = email.rsplit("@", 1)[1]
        assert domain.endswith((".example.com", ".example.org", ".test")), email


def test_deterministic_for_same_seed(tmp_path):
    a, ca = _run(tmp_path, "a", reply_rate_scale=2.0)
    b, cb = _run(tmp_path, "b", reply_rate_scale=2.0)
    c, cc = _run(tmp_path, "c", reply_rate_scale=2.0, seed=99)
    for conn in (ca, cb, cc):
        conn.close()
    for report in (a, b, c):
        report.pop("database_path")
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    assert json.dumps(a, sort_keys=True) != json.dumps(c, sort_keys=True)


def test_opt_out_flag_fires_when_scaled_up(tmp_path):
    calm, c1 = _run(tmp_path, "calm", reply_rate_scale=0.0)
    hot, c2 = _run(tmp_path, "hot", reply_rate_scale=10.0)
    c1.close()
    c2.close()
    assert "opt_out_rate_high" not in calm["health"]["daily_flag_counts"]
    assert not calm["health"]["days_where_sending_would_pause"]
    assert hot["health"]["daily_flag_counts"].get("opt_out_rate_high", 0) >= 1
    assert "opt_out_rate_high" in {f["code"] for f in hot["health"]["final_flags"]}
    assert hot["health"]["days_where_sending_would_pause"]


def test_honor_pause_stops_sending(tmp_path):
    report, conn = _run(tmp_path, reply_rate_scale=10.0, honor_pause=True)
    conn.close()
    paused = set(report["health"]["paused_days"])
    assert paused
    for day in report["metrics"]["daily"]:
        if day["day"] in paused:
            assert day["emails_sent"] == 0


def test_deals_flow_to_invoice_drafts(tmp_path):
    report, conn = _run(tmp_path, days=30, leads=300, reply_rate_scale=3.0,
                        demo_rate=1.0, proposal_rate=1.0, win_rate=1.0)
    invoices = conn.execute("SELECT status, checkout_url FROM gc_agency_invoices").fetchall()
    conn.close()
    deals = report["deals"]
    assert deals["won"] >= 1
    assert deals["invoice_drafts"] == deals["won"] == len(invoices)
    assert all(status == "draft" and url == "" for status, url in invoices)
    assert deals["demos_booked"] >= deals["proposals_sent"] >= deals["won"]
    assert report["metrics"]["totals"]["revenue_usd"] == deals["invoice_draft_total_usd"]


def test_refuses_live_environment(tmp_path):
    cfg = dryrun.DryRunConfig(**SMALL)
    with pytest.raises(dryrun.DryRunRefused):
        dryrun.run_simulation(cfg, db_dir=tmp_path, environ={"SUPABASE_URL": "https://x.test"})
    with pytest.raises(dryrun.DryRunRefused):
        dryrun.check_environment({"DATABASE_URL": "postgresql://db.test/x"})
    dryrun.check_environment({"DATABASE_URL": "sqlite:///tmp/x.db", "SUPABASE_URL": ""})
    assert not list(tmp_path.iterdir())


def test_cli_refuses_with_supabase_env(monkeypatch, capsys):
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "not-a-real-key")
    assert dryrun.main(["--days", "1", "--leads", "1"]) == 2
    assert "REFUSED" in capsys.readouterr().err


def test_cli_json(monkeypatch, capsys):
    for name in list(dryrun.os.environ):
        if name.startswith("SUPABASE_") or name in dryrun.GUARDED_ENV_NAMES:
            monkeypatch.delenv(name, raising=False)
    assert dryrun.main(["--days", "3", "--leads", "10", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["safety"]["real_emails_sent"] == 0
    assert "database_path" not in report


def test_network_guard_blocks_and_restores():
    original = socket.create_connection
    with dryrun.network_guard() as net:
        with pytest.raises(dryrun.NetworkBlocked):
            socket.create_connection(("192.0.2.1", 80), timeout=0.1)
    assert net["count"] == 1
    assert socket.create_connection is original


def test_brief_sample_address_is_refused_by_sequencer_guard():
    # The sequencer refuses placeholder-looking addresses; the dry run's own
    # sample address passes validation while still being marked as a sample.
    with pytest.raises(seq.ComplianceError):
        seq.validate_sender({**dryrun.SAMPLE_SENDER, "postal_address": dryrun.BRIEF_SAMPLE_ADDRESS})
    assert seq.validate_sender(dryrun.SAMPLE_SENDER)["postal_address"].endswith("DRY RUN ONLY)")


def test_no_sends_on_federal_holidays_and_queue_records_sends(tmp_path):
    from datetime import date
    report, conn = _run(tmp_path, days=3, start=date(2027, 1, 15))  # Fri; Mon 18th is MLK Day
    days = [d["day"] for d in report["metrics"]["daily"]]
    assert days == ["2027-01-15", "2027-01-19", "2027-01-20"]
    sent_days = {r[0][:10] for r in conn.execute(
        "SELECT sent_at FROM gc_agency_touches WHERE status='sent'")}
    assert "2027-01-18" not in sent_days
    # The approval queue mirrors the recorded sends, so its touch history
    # never leaves a sent touch "in flight".
    unsent = conn.execute(
        "SELECT COUNT(*) FROM outreach_approval_queue WHERE status='approved' AND sent_at=''").fetchone()[0]
    assert unsent == 0
    conn.close()
