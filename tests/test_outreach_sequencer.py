import os
import sys
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("AGENCY_DB_PATH", ":memory:")

import pytest

from app.outreach_sequencer import (
    OPT_OUT_LINE,
    ApprovalError,
    ComplianceError,
    NotSendable,
    add_business_days,
    assert_sendable,
    classify_reply_text,
    compliance_footer,
    email_quality,
    plan_due_touches,
    record_approval,
    render_touch,
    sequence_state,
    suppressions_from_replies,
    suppressions_from_store,
)

MON = date(2026, 12, 28)  # Monday
SAT = date(2026, 12, 26)
SUN = date(2026, 12, 27)

SENDER = {
    "business_name": "GhostCorp Web Services",
    "postal_address": "PO Box 4821, Elkhart, IN 46515",
    "from_name": "Sam at GhostCorp",
}


def lead(i, email=None, **extra):
    base = {"id": i, "name": f"Biz {i}", "email": email or f"owner@biz{i}.com",
            "prospect_key": f"pk{i}", "city": "Elkhart", "score": 50}
    base.update(extra)
    return base


def sent(lead_id, n, day):
    return {"lead_id": lead_id, "touch_number": n, "status": "sent", "sent_at": day.isoformat()}


def plan(leads, touches=(), replies=(), suppressions=None, now=MON, **kw):
    return plan_due_touches(leads, list(touches), list(replies), suppressions, now, **kw)


# --- sequence timing -------------------------------------------------------

def test_new_lead_gets_touch_one_as_draft_never_sent():
    drafts = plan([lead(1)], sender=SENDER)
    assert len(drafts) == 1
    d = drafts[0]
    assert d["touch_number"] == 1 and d["status"] == "awaiting_approval"
    assert d["body"].endswith(d["footer"])


def test_touch_two_due_three_business_days_after_touch_one():
    # Touch 1 sent Thu Dec 24 -> +3 business days = Tue Dec 29.
    t = [sent(1, 1, date(2026, 12, 24))]
    assert plan([lead(1)], t, now=MON) == []
    drafts = plan([lead(1)], t, now=date(2026, 12, 29))
    assert [d["touch_number"] for d in drafts] == [2]


def test_touch_three_spaced_five_business_days_after_touch_two():
    t = [sent(1, 1, date(2026, 12, 21)), sent(1, 2, date(2026, 12, 24))]
    assert add_business_days(date(2026, 12, 24), 5) == date(2026, 12, 31)
    assert plan([lead(1)], t, now=date(2026, 12, 30)) == []
    assert [d["touch_number"] for d in plan([lead(1)], t, now=date(2026, 12, 31))] == [3]


def test_sequence_complete_after_touch_three():
    t = [sent(1, 1, date(2026, 12, 1)), sent(1, 2, date(2026, 12, 4)),
         sent(1, 3, date(2026, 12, 11))]
    assert plan([lead(1)], t, now=MON) == []


def test_weekend_skip_no_drafts_on_saturday_or_sunday():
    assert plan([lead(1)], now=SAT) == []
    assert plan([lead(1)], now=SUN) == []
    assert len(plan([lead(1)], now=MON)) == 1


def test_business_day_math_skips_weekend():
    # Fri Dec 25 + 3 business days = Wed Dec 30.
    assert add_business_days(date(2026, 12, 25), 3) == date(2026, 12, 30)


def test_holiday_is_not_a_send_day():
    assert plan([lead(1)], now=MON, holidays={MON}) == []


def test_in_flight_draft_is_not_duplicated():
    t = [{"lead_id": 1, "touch_number": 1, "status": "awaiting_approval"}]
    assert plan([lead(1)], t) == []


# --- stop rules ------------------------------------------------------------

def test_stop_on_reply():
    t = [sent(1, 1, date(2026, 12, 21))]
    replies = [{"lead_id": 1, "kind": "reply"}]
    assert plan([lead(1)], t, replies, now=date(2026, 12, 29)) == []
    assert sequence_state(lead(1), t, replies, None)["reason"] == "stopped on reply"


def test_stop_on_reply_matched_by_email():
    t = [sent(1, 1, date(2026, 12, 21))]
    replies = [{"email": "OWNER@biz1.com", "kind": "auto_reply"}]
    assert plan([lead(1)], t, replies, now=date(2026, 12, 29)) == []


def test_stop_on_bounce():
    t = [sent(1, 1, date(2026, 12, 21))]
    replies = [{"lead_id": 1, "email": "owner@biz1.com", "kind": "bounce"}]
    assert plan([lead(1)], t, replies, now=date(2026, 12, 29)) == []
    assert suppressions_from_replies(replies) == [{"email": "owner@biz1.com", "reason": "bounce"}]


def test_known_bounce_set_blocks_lead():
    assert plan([lead(1)], known_bounces={"owner@biz1.com"}) == []


def test_stop_on_opt_out():
    t = [sent(1, 1, date(2026, 12, 21))]
    replies = [{"lead_id": 1, "email": "owner@biz1.com", "kind": "opt_out"}]
    assert plan([lead(1)], t, replies, now=date(2026, 12, 29)) == []
    assert suppressions_from_replies(replies)[0]["reason"] == "explicit opt-out"


def test_classify_stop_text_as_opt_out():
    assert classify_reply_text("STOP") == "opt_out"
    assert classify_reply_text("Please remove me from your list") == "opt_out"
    assert classify_reply_text("Sure, send the scan") == "reply"


def test_lead_marked_opted_out_never_planned():
    assert plan([lead(1, contact_permission="opted_out")]) == []


def test_owner_rejected_draft_stops_sequence():
    t = [{"lead_id": 1, "touch_number": 1, "status": "rejected"}]
    assert plan([lead(1)], t) == []


def test_email_suppression_and_prospect_suppression():
    assert plan([lead(1)], suppressions={"emails": ["owner@biz1.com"]}) == []
    assert plan([lead(1)], suppressions=[{"kind": "prospect", "value": "pk1"}]) == []


def test_domain_suppression_blocks_every_address_on_domain():
    leads = [lead(1, "a@firm.com"), lead(2, "b@firm.com"), lead(3, "c@other.com")]
    drafts = plan(leads, suppressions=[{"kind": "domain", "value": "firm.com"}])
    assert [d["email"] for d in drafts] == ["c@other.com"]


def test_suppressions_from_store_reads_store_only():
    from app.store import Store
    s = Store(":memory:")
    s.suppress("owner@biz1.com", "explicit opt-out")
    s.suppress_prospect("pk2", "explicit opt-out")
    sup = suppressions_from_store(s, [lead(1), lead(2), lead(3)])
    drafts = plan([lead(1), lead(2), lead(3)], suppressions=sup)
    assert [d["lead_id"] for d in drafts] == [3]


# --- caps ------------------------------------------------------------------

def test_daily_cap_respected():
    leads = [lead(i) for i in range(1, 41)]
    assert len(plan(leads)) == 25
    assert len(plan(leads, daily_cap=5)) == 5
    assert plan(leads, daily_cap=0) == []


def test_per_domain_cap_one_per_day():
    leads = [lead(1, "a@firm.com"), lead(2, "b@firm.com"), lead(3, "c@other.com")]
    drafts = plan(leads)
    domains = [d["email"].split("@")[1] for d in drafts]
    assert sorted(domains) == ["firm.com", "other.com"]


def test_per_domain_cap_counts_touches_sent_today():
    leads = [lead(1, "a@firm.com"), lead(2, "b@firm.com")]
    t = [sent(1, 1, MON)]
    assert plan(leads, t, now=MON) == []


def test_free_webmail_capped_per_address_not_per_domain():
    leads = [lead(1, "joeshvac@gmail.com"), lead(2, "smithlaw@gmail.com")]
    assert len(plan(leads)) == 2


def test_follow_ups_prioritized_over_new_leads_under_cap():
    leads = [lead(1), lead(2, score=99)]
    t = [sent(1, 1, date(2026, 12, 21))]
    drafts = plan(leads, t, now=date(2026, 12, 29), daily_cap=1)
    assert [(d["lead_id"], d["touch_number"]) for d in drafts] == [(1, 2)]


# --- rendering and compliance ---------------------------------------------

def test_footer_required_missing_address_raises():
    with pytest.raises(ComplianceError):
        compliance_footer({"business_name": "GhostCorp"})
    with pytest.raises(ComplianceError):
        render_touch(lead(1), 1, {"business_name": "GhostCorp", "postal_address": ""})


@pytest.mark.parametrize("address", ["TBD", "123 Main St", "123 Main St, Anytown",
                                     "   ", "Elkhart Indiana", "address here 1"])
def test_placeholder_address_raises(address):
    with pytest.raises(ComplianceError):
        compliance_footer({"business_name": "GhostCorp", "postal_address": address})


def test_planner_fails_closed_on_bad_sender():
    with pytest.raises(ComplianceError):
        plan([lead(1)], sender={"business_name": "GhostCorp", "postal_address": "TBD"})


def test_footer_contents():
    footer = compliance_footer(SENDER)
    assert "GhostCorp Web Services" in footer
    assert "PO Box 4821, Elkhart, IN 46515" in footer
    assert OPT_OUT_LINE in footer
    assert "business offer" in footer


def test_no_re_or_fwd_on_touch_one_and_footer_on_every_touch():
    for n in (1, 2, 3):
        r = render_touch(lead(1), n, SENDER)
        assert not r["subject"].lower().startswith(("re:", "fwd:", "fw:"))
        assert r["body"].endswith(r["footer"])


def test_touch_one_uses_audit_findings_and_skips_crawler_problems():
    ld = lead(1, audit={"findings": ["site is not on HTTPS",
                                    "robots.txt disallows our audit crawler — audit skipped",
                                    "missing meta description (SEO basics)"]})
    body = render_touch(ld, 1, SENDER)["body"]
    assert "site is not on HTTPS" in body and "missing meta description" in body
    assert "robots.txt" not in body


def test_touch_one_generic_without_audit_does_not_claim_a_scan():
    body = render_touch(lead(1), 1, SENDER)["body"]
    assert "noticed" not in body and "Would you like one" in body


def test_audit_as_json_string_is_read():
    ld = lead(1, audit='{"findings": ["no <h1> heading on homepage"]}')
    assert "no <h1> heading" in render_touch(ld, 1, SENDER)["body"]


# --- email quality ---------------------------------------------------------

def test_email_quality_flags():
    assert email_quality("info@firm.com") == {"email": "info@firm.com", "blocked": False,
                                             "flags": ["role_inbox"]}
    assert email_quality("joe@gmail.com")["flags"] == ["free_webmail"]
    assert email_quality("not-an-email")["blocked"] is True
    assert email_quality("a@b")["flags"] == ["malformed"]
    assert email_quality("x@firm.com", known_bounces={"X@firm.com"})["blocked"] is True


def test_malformed_email_lead_not_planned():
    assert plan([lead(1, "bad@@firm")]) == []


def test_role_inbox_planned_but_flagged():
    drafts = plan([lead(1, "office@firm.com")])
    assert drafts[0]["quality_flags"] == ["role_inbox"]


# --- approval guard --------------------------------------------------------

def _draft():
    return plan([lead(1)], sender=SENDER)[0]


def test_assert_sendable_refuses_unapproved():
    with pytest.raises(NotSendable):
        assert_sendable(_draft())


def test_assert_sendable_refuses_draft_without_footer():
    d = plan([lead(1)])[0]  # no sender -> no body/footer
    with pytest.raises(ApprovalError):
        record_approval(d, "owner")
    d.update(status="approved", approved_by="owner")
    with pytest.raises(NotSendable):
        assert_sendable(d)


def test_approved_compliant_draft_is_sendable():
    approved = record_approval(_draft(), "owner", now="2026-12-28T15:00:00Z")
    assert approved["status"] == "approved" and approved["approved_by"] == "owner"
    assert_sendable(approved)


def test_edit_after_approval_voids_it():
    approved = record_approval(_draft(), "owner")
    approved["body"] = approved["body"].replace("Hi", "Hey", 1)
    with pytest.raises(NotSendable):
        assert_sendable(approved)


def test_record_approval_requires_name_and_awaiting_status():
    with pytest.raises(ApprovalError):
        record_approval(_draft(), "  ")
    approved = record_approval(_draft(), "owner")
    with pytest.raises(ApprovalError):
        record_approval(approved, "owner")


def test_assert_sendable_rechecks_suppression_at_send_time():
    approved = record_approval(_draft(), "owner")
    with pytest.raises(NotSendable):
        assert_sendable(approved, suppressions={"domains": ["biz1.com"]})
    with pytest.raises(NotSendable):
        assert_sendable(approved, suppressions=[{"kind": "prospect", "value": "pk1"}])


def test_assert_sendable_refuses_re_subject_on_touch_one():
    d = _draft()
    d["subject"] = "Re: " + d["subject"]
    approved = record_approval(d, "owner")
    with pytest.raises(NotSendable):
        assert_sendable(approved)


# -- header safety (CR/LF in lead names never reaches a subject) -----------

from app import outreach_sequencer as seq  # noqa: E402

def test_render_touch_refuses_line_breaks_in_subject():
    sender = {"business_name": "Ghost Corp", "postal_address": "742 Evergreen Terrace, Springfield, IN 47001"}
    for name in ("Acme\r\nBcc: victim@example.com", "Acme\nHVAC", "Acme\x00", "Acme\u2028HVAC"):
        with pytest.raises(seq.ComplianceError):
            seq.render_touch({"name": name}, 1, sender)


def test_planner_skips_lead_with_unsafe_name_and_keeps_others():
    sender = {"business_name": "Ghost Corp", "postal_address": "742 Evergreen Terrace, Springfield, IN 47001"}
    leads = [{"id": 1, "email": "a@one.com", "name": "Bad\r\nBcc: x@evil.example"},
             {"id": 2, "email": "b@one.com", "name": "Good Co"},   # same domain, gets the slot
             {"id": 3, "email": "c@two.com", "name": "Other Co"}]
    drafts = seq.plan_due_touches(leads, [], [], {}, "2026-12-28", 25, sender=sender)
    assert sorted(d["lead_id"] for d in drafts) == [2, 3]
    assert all("\n" not in d["subject"] and "\r" not in d["subject"] for d in drafts)


def test_sender_name_with_line_break_is_refused():
    with pytest.raises(seq.ComplianceError):
        seq.validate_sender({"business_name": "Ghost\r\nCorp",
                             "postal_address": "742 Evergreen Terrace, Springfield, IN 47001"})
    with pytest.raises(seq.ComplianceError):
        seq.validate_sender({"business_name": "Ghost Corp", "from_name": "Pat\nX",
                             "postal_address": "742 Evergreen Terrace, Springfield, IN 47001"})


def test_approval_and_send_guard_refuse_line_breaks_in_subject():
    sender = {"business_name": "Ghost Corp", "postal_address": "742 Evergreen Terrace, Springfield, IN 47001"}
    [draft] = seq.plan_due_touches([{"id": 1, "email": "a@one.com", "name": "Acme"}],
                                   [], [], {}, "2026-12-28", 25, sender=sender)
    bad = dict(draft, subject="Hello\r\nBcc: x@evil.example")
    with pytest.raises(seq.ApprovalError):
        seq.record_approval(bad, "Owner")
    approved = seq.record_approval(draft, "Owner")
    tampered = dict(approved, subject="Hi\nBcc: x@evil.example")
    tampered["approval_hash"] = seq._content_hash(tampered)  # even with a matching hash
    with pytest.raises(seq.NotSendable):
        seq.assert_sendable(tampered)


def test_postal_address_must_be_a_line_of_the_trailing_footer():
    sender = {"business_name": "Ghost Corp", "postal_address": "742 Evergreen Terrace, Springfield, IN 47001"}
    [draft] = seq.plan_due_touches([{"id": 1, "email": "a@one.com", "name": "Acme"}],
                                   [], [], {}, "2026-12-28", 25, sender=sender)
    assert seq.postal_address_problem(draft["body"], None) == ""
    assert seq.postal_address_problem(draft["body"], sender["postal_address"]) == ""
    assert "not configured" in seq.postal_address_problem(draft["body"], "  ")
    assert seq.postal_address_problem(draft["body"], "PO Box 1, Elsewhere, IN 47000")
    # The address only in the message text above the footer does not count.
    moved = "Visit 9 Other St, Muncie, IN 47302\n\n" + draft["body"]
    assert seq.postal_address_problem(moved, "9 Other St, Muncie, IN 47302")
    with pytest.raises(seq.ApprovalError):
        seq.record_approval(draft, "Owner", postal_address="PO Box 1, Elsewhere, IN 47000")
    approved = seq.record_approval(draft, "Owner", postal_address=sender["postal_address"])
    seq.assert_sendable(approved, postal_address=sender["postal_address"])
    with pytest.raises(seq.NotSendable):
        seq.assert_sendable(approved, postal_address="")


def test_footer_must_be_the_last_block_of_the_body():
    sender = {"business_name": "Ghost Corp", "postal_address": "742 Evergreen Terrace, Springfield, IN 47001"}
    [draft] = seq.plan_due_touches([{"id": 1, "email": "a@one.com", "name": "Acme"}],
                                   [], [], {}, "2026-12-28", 25, sender=sender)
    trailing = dict(draft, body=draft["body"] + "\n\nP.S. call me")
    with pytest.raises(seq.ApprovalError):
        seq.record_approval(trailing, "Owner")


# -- business-local "today" and US federal holidays -------------------------

def test_local_today_uses_indiana_time():
    assert seq.local_today("2026-12-29T03:00:00Z") == date(2026, 12, 28)       # 10pm Monday in Indiana
    assert seq.local_today("2026-12-29T03:00:00+00:00") == date(2026, 12, 28)
    assert seq.local_today("2026-12-28T23:30:00-05:00") == date(2026, 12, 28)
    assert seq.local_today("2026-12-28") == date(2026, 12, 28)
    assert seq.local_today("2026-12-28T23:30:00") == date(2026, 12, 28)       # naive = local
    from datetime import datetime as _dt, timezone as _tz
    assert seq.local_today(_dt(2026, 7, 1, 2, 0, tzinfo=_tz.utc)) == date(2026, 6, 30)  # EDT
    for bad in ("tomorrow", "2026-13-01", "2026-12-28garbage", "", 12):
        with pytest.raises((ValueError, TypeError)):
            seq.local_today(bad)


def test_us_federal_holidays_observed_rules():
    h2026 = seq.us_federal_holidays(2026)
    assert date(2026, 7, 3) in h2026 and date(2026, 7, 4) not in h2026   # Sat -> Fri
    assert date(2026, 11, 26) in h2026 and date(2026, 1, 19) in h2026     # Thanksgiving, MLK
    assert len(h2026) == 11
    assert date(2021, 12, 31) in seq.us_federal_holidays(2021)            # New Year 2022 is a Saturday
    assert date(2022, 1, 1) not in seq.us_federal_holidays(2022)
    assert date(2027, 12, 24) in seq.us_federal_holidays(2027)            # Christmas 2027 is a Saturday
    assert date(2027, 5, 31) in seq.us_federal_holidays(2027)             # last Monday in May
    assert seq.planning_holidays(date(2026, 12, 28)) >= {date(2027, 1, 1), date(2026, 12, 25)}


def test_planner_skips_holidays_and_counts_them_out_of_the_gap():
    sender = {"business_name": "Ghost Corp", "postal_address": "742 Evergreen Terrace, Springfield, IN 47001"}
    leads = [{"id": 1, "email": "a@one.com", "name": "Acme"}]
    hol = seq.planning_holidays(date(2026, 12, 28))
    assert seq.plan_due_touches(leads, [], [], {}, "2027-01-01", 25, sender=sender, holidays=hol) == []
    sent = [{"lead_id": 1, "touch_number": 1, "status": "sent", "sent_at": "2026-12-29T15:00:00+00:00"}]
    # Tue 29 + 3 business days, skipping Fri 1 Jan (holiday) -> Mon 4 Jan.
    assert seq.plan_due_touches(leads, sent, [], {}, "2026-12-31", 25, sender=sender, holidays=hol) == []
    [d] = seq.plan_due_touches(leads, sent, [], {}, "2027-01-04", 25, sender=sender, holidays=hol)
    assert d["touch_number"] == 2 and d["planned_for"] == "2027-01-04"
