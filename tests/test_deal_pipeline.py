import re
from datetime import datetime, timezone
from itertools import product

import pytest

from app.deal_pipeline import (BOOKING_HOSTS, OWNER_EDIT_MARKER, PILOT_LABEL, STAGES,
                               DealError, advance, allowed_transitions, booking_reply,
                               invoice_draft, invoice_lines, mrr, pipeline_value,
                               proposal_for_deal, validate_booking_url)
from app.proposals import PACKAGES
from app.reply_triage import BOOKING_LINK_PLACEHOLDER, classify_reply

AT = datetime(2026, 12, 26, 15, 30, tzinfo=timezone.utc)

VALID = {("new", "replied"), ("replied", "demo_booked"),
         ("demo_booked", "proposal_sent"), ("proposal_sent", "won"),
         ("new", "lost"), ("replied", "lost"), ("demo_booked", "lost"),
         ("proposal_sent", "lost")}


def deal(stage="new", package="AI Front Desk", **extra):
    return {"id": 7, "lead_id": 3, "stage": stage, "package": package, **extra}


# --- stage machine -----------------------------------------------------------

@pytest.mark.parametrize("src,dst", sorted(VALID))
def test_valid_transitions(src, dst):
    original = deal(src)
    kwargs = {"lost_reason": "went with a competitor"} if dst == "lost" else {}
    moved = advance(original, dst, at=AT, **kwargs)
    assert moved["stage"] == dst
    assert moved["updated_at"] == AT.isoformat()
    assert moved["history"][-1] == {"from": src, "to": dst, "at": AT.isoformat()}
    assert original["stage"] == src and "history" not in original  # input untouched


INVALID = sorted(set(product(STAGES, STAGES)) - VALID)


@pytest.mark.parametrize("src,dst", INVALID)
def test_invalid_transitions(src, dst):
    kwargs = {"lost_reason": "reason"} if dst == "lost" else {}
    with pytest.raises(DealError):
        advance(deal(src), dst, at=AT, **kwargs)


def test_invalid_transition_count_covers_full_matrix():
    assert len(VALID) + len(INVALID) == len(STAGES) ** 2 == 36


@pytest.mark.parametrize("terminal", ["won", "lost"])
def test_terminal_stages_have_no_transitions(terminal):
    assert allowed_transitions(terminal) == ()


@pytest.mark.parametrize("src", ["new", "replied", "demo_booked", "proposal_sent"])
@pytest.mark.parametrize("reason", ["", "   ", None])
def test_lost_requires_reason(src, reason):
    with pytest.raises(DealError, match="lost_reason"):
        advance(deal(src), "lost", at=AT, lost_reason=reason)


def test_lost_reason_stored_trimmed_and_length_capped():
    moved = advance(deal("replied"), "lost", at=AT, lost_reason="  price  ")
    assert moved["lost_reason"] == "price"
    with pytest.raises(DealError):
        advance(deal("replied"), "lost", at=AT, lost_reason="x" * 501)


def test_lost_reason_rejected_on_non_lost_move():
    with pytest.raises(DealError):
        advance(deal("new"), "replied", at=AT, lost_reason="oops")


def test_timestamps_set_for_booked_and_won():
    booked = advance(deal("replied"), "demo_booked", at=AT)
    assert booked["booked_at"] == AT.isoformat()
    won = advance(deal("proposal_sent"), "won", at="2026-12-27T10:00:00-05:00")
    assert won["won_at"] == "2026-12-27T10:00:00-05:00"


def test_full_path_accumulates_history():
    d = deal("new")
    for step in ("replied", "demo_booked", "proposal_sent", "won"):
        d = advance(d, step, at=AT)
    assert [h["to"] for h in d["history"]] == ["replied", "demo_booked",
                                               "proposal_sent", "won"]


@pytest.mark.parametrize("bad_at", [datetime(2026, 12, 26), "2026-12-26T10:00:00",
                                    "yesterday", "", None, 123])
def test_naive_or_bad_timestamp_rejected(bad_at):
    with pytest.raises(DealError):
        advance(deal("new"), "replied", at=bad_at)


def test_unknown_stages_rejected():
    with pytest.raises(DealError):
        advance(deal("negotiating"), "won", at=AT)
    with pytest.raises(DealError):
        advance(deal("new"), "closed", at=AT)
    with pytest.raises(DealError):
        allowed_transitions("closed")


# --- booking reply -----------------------------------------------------------

def triage(body="Yes, tell me more about the demo."):
    return classify_reply("Re: quick question", body, "owner@shop.example")


def test_booking_reply_fills_placeholders():
    result = triage()
    assert result["label"] == "interested"
    out = booking_reply(result, "https://calendar.app.google/abc123", "Kelsey")
    assert BOOKING_LINK_PLACEHOLDER not in out["draft"]
    assert "{SENDER_NAME}" not in out["draft"]
    assert "https://calendar.app.google/abc123" in out["draft"]
    assert out["draft"].rstrip().endswith("Kelsey")
    assert out["status"] == "awaiting_owner_approval"
    assert out["requires_owner_approval"] is True
    assert out["sends_anything"] is False
    assert out["needs_owner_edit"] is False


def test_booking_reply_question_flags_owner_edit():
    result = triage("Do you work with HVAC companies?")
    assert result["label"] == "question"
    out = booking_reply(result, "https://cal.com/ghostcorp/15min", "Kelsey")
    assert OWNER_EDIT_MARKER in out["draft"]
    assert out["needs_owner_edit"] is True


@pytest.mark.parametrize("url", [
    "https://calendar.google.com/calendar/appointments/schedules/AcZ",
    "https://calendar.app.google/abc123",
    "https://cal.com/ghostcorp/15min",
    "https://calendly.com/ghostcorp/demo",
    "https://CALENDLY.com/ghostcorp/demo",
    "https://calendly.com:443/ghostcorp",
])
def test_booking_url_accepted(url):
    assert validate_booking_url(url) == url


@pytest.mark.parametrize("url", [
    "http://calendly.com/ghostcorp/demo",
    "https://evil.com/calendly.com",
    "https://calendly.com.evil.com/demo",
    "https://evilcalendly.com/demo",
    "https://www.calendly.com/demo",
    "https://calendly.com@evil.com/demo",
    "https://user:pw@calendly.com/demo",
    "https://calendly.com:8443/demo",
    "javascript:alert(1)",
    "//calendly.com/demo",
    "calendly.com/demo",
    " https://calendly.com/demo",
    "https://calendly.com/de mo",
    "https://calendly.com/demo\n",
    "https://calendly.com/{SENDER_NAME}",
    "https://calendly.com\\@evil.com",
    "",
    None,
])
def test_booking_url_rejected(url):
    with pytest.raises(DealError):
        validate_booking_url(url)
    with pytest.raises(DealError):
        booking_reply(triage(), url, "Kelsey")


def test_booking_hosts_are_exactly_the_allowlist():
    assert BOOKING_HOSTS == {"calendar.google.com", "calendar.app.google",
                             "cal.com", "calendly.com"}


@pytest.mark.parametrize("body", ["STOP", "Not interested, remove me.",
                                  "Maybe next quarter.", "Hello"])
def test_booking_reply_refuses_labels_without_draft(body):
    with pytest.raises(DealError):
        booking_reply(triage(body), "https://cal.com/x", "Kelsey")


@pytest.mark.parametrize("name", ["", "   ", "A" * 81, "Kel\nsey", "{BOOKING_LINK}", None])
def test_booking_reply_rejects_bad_sender_name(name):
    with pytest.raises(DealError):
        booking_reply(triage(), "https://cal.com/x", name)


# --- proposals ---------------------------------------------------------------

LEAD = {"name": "Bayside Plumbing"}


@pytest.mark.parametrize("package", sorted(PACKAGES))
def test_proposal_uses_rate_card(package):
    out = proposal_for_deal(deal("demo_booked", package), LEAD)
    assert out["package"] == package
    assert out["total_upfront_usd"] == PACKAGES[package]["upfront_usd"]
    assert out["monthly_usd"] == PACKAGES[package]["monthly_usd"]
    assert out["pilot"] is False
    assert out["requires_owner_pricing_approval"] is False
    assert out["status"] == "draft" and out["sends_anything"] is False


def test_pilot_front_desk_requires_owner_pricing_approval():
    out = proposal_for_deal(deal("demo_booked"), LEAD,
                            audit={"findings": ["No booking button"]}, pilot=True)
    assert out["pilot"] is True
    assert out["requires_owner_pricing_approval"] is True
    assert out["total_upfront_usd"] == 0
    assert out["first_month_usd"] == 149 and out["monthly_usd"] == 149
    assert out["standard_upfront_usd"] == 299
    assert out["body"].startswith(PILOT_LABEL)
    assert "$0 setup" in out["body"] and "Cancel anytime" in out["body"]
    assert "No booking button" in out["body"]
    assert "Price: $299" not in out["body"]
    # only rate-card dollar figures (plus the $0 pilot setup) appear
    amounts = set(re.findall(r"\$(\d+)", out["body"]))
    assert amounts <= {"0", "299", "149"}


@pytest.mark.parametrize("package", ["AI Website", "Property Video Walkthroughs"])
def test_pilot_only_for_front_desk(package):
    with pytest.raises(DealError):
        proposal_for_deal(deal("demo_booked", package), LEAD, pilot=True)


@pytest.mark.parametrize("package", ["", "SEO Retainer", None])
def test_proposal_rejects_unknown_package(package):
    with pytest.raises(DealError):
        proposal_for_deal(deal("replied", package), LEAD)


@pytest.mark.parametrize("stage", ["won", "lost"])
def test_proposal_refused_for_closed_deal(stage):
    with pytest.raises(DealError):
        proposal_for_deal(deal(stage), LEAD)


# --- invoices ----------------------------------------------------------------

@pytest.mark.parametrize("package,care,pilot,total,kinds", [
    ("AI Front Desk", False, False, 448, ["setup", "first_month"]),
    ("AI Front Desk", False, True, 149, ["setup", "first_month"]),
    ("AI Website", False, False, 499, ["one_time"]),
    ("AI Website", True, False, 598, ["one_time", "care_first_month"]),
    ("Property Video Walkthroughs", False, False, 199, ["one_time"]),
])
def test_invoice_totals_per_package(package, care, pilot, total, kinds):
    out = invoice_lines(deal("won", package, care_plan=care), pilot=pilot)
    assert out["total_usd"] == total
    assert [line["kind"] for line in out["lines"]] == kinds
    assert all(isinstance(line["amount_usd"], int) for line in out["lines"])
    assert out["currency"] == "USD"
    assert out["requires_owner_pricing_approval"] is pilot


@pytest.mark.parametrize("package", ["AI Front Desk", "Property Video Walkthroughs"])
def test_care_plan_rejected_where_rate_card_has_none(package):
    with pytest.raises(DealError):
        invoice_lines(deal("won", package, care_plan=True))


@pytest.mark.parametrize("package", ["AI Website", "Property Video Walkthroughs"])
def test_invoice_pilot_only_for_front_desk(package):
    with pytest.raises(DealError):
        invoice_lines(deal("won", package), pilot=True)


def test_invoice_draft_creates_no_checkout():
    out = invoice_draft(deal("won", "AI Website", care_plan=True))
    assert out["amount_usd"] == 598
    assert out["status"] == "draft"
    assert out["checkout_url"] == ""
    assert out["provider"] == "" and out["provider_ref"] == ""
    assert out["creates_checkout"] is False and out["charges_anything"] is False
    assert "owner-approved" in out["next_step"]


def test_invoice_draft_pilot_flagged():
    out = invoice_draft(deal("won"), pilot=True)
    assert out["amount_usd"] == 149
    assert out["requires_owner_pricing_approval"] is True


@pytest.mark.parametrize("stage", ["new", "replied", "demo_booked", "proposal_sent", "lost"])
def test_invoice_draft_only_for_won(stage):
    with pytest.raises(DealError):
        invoice_draft(deal(stage))


# --- summaries ---------------------------------------------------------------

def test_mrr_counts_won_recurring_only():
    deals = [
        deal("won", "AI Front Desk"),                        # 149
        deal("won", "AI Front Desk"),                        # 149
        deal("won", "AI Website", care_plan=True),           # 99
        deal("won", "AI Website"),                           # 0
        deal("won", "Property Video Walkthroughs"),          # 0
        deal("proposal_sent", "AI Front Desk"),              # open: excluded
        deal("lost", "AI Front Desk", lost_reason="price"),  # excluded
        {"id": 99, "stage": "won", "package": "Mystery"},    # unpriced
    ]
    out = mrr(deals)
    assert out["mrr_usd"] == 397
    assert out["won_deals"] == 6
    assert out["by_package"] == {"AI Front Desk": 298, "AI Website": 99,
                                 "Property Video Walkthroughs": 0}
    assert out["unpriced_deal_ids"] == [99]


def test_mrr_empty():
    assert mrr([])["mrr_usd"] == 0


def test_pipeline_value_weights_by_stage():
    deals = [
        deal("new", "AI Front Desk"),                      # p=0
        deal("replied", "AI Front Desk"),                  # .1 * (299 + 149)
        deal("demo_booked", "AI Website", care_plan=True),  # .3 * (499 + 99)
        deal("proposal_sent", "Property Video Walkthroughs"),  # .5 * 199
        deal("won", "AI Front Desk"),                      # excluded
        deal("lost", "AI Website", lost_reason="ghosted"),  # excluded
    ]
    out = pipeline_value(deals)
    assert out["open_deals"] == 4
    assert out["weighted_upfront_usd"] == 279.1  # 29.9 + 149.7 + 99.5
    assert out["weighted_mrr_usd"] == 44.6  # 14.9 + 29.7
    assert out["weighted_first_invoice_usd"] == 323.7
    assert out["by_stage"]["new"] == {"deals": 1, "weighted_first_invoice_usd": 0.0}
    assert out["by_stage"]["replied"]["weighted_first_invoice_usd"] == 44.8
    assert out["by_stage"]["demo_booked"]["weighted_first_invoice_usd"] == 179.4
    assert out["by_stage"]["proposal_sent"]["weighted_first_invoice_usd"] == 99.5
    assert out["stage_probability"] == {"new": 0.0, "replied": 0.1,
                                        "demo_booked": 0.3, "proposal_sent": 0.5}
    assert out["unpriced_deal_ids"] == []


def test_pipeline_value_lists_unpriced_open_deals():
    out = pipeline_value([{"id": 5, "stage": "replied", "package": ""}])
    assert out["open_deals"] == 1
    assert out["weighted_first_invoice_usd"] == 0.0
    assert out["unpriced_deal_ids"] == [5]


def test_summaries_reject_unknown_stage():
    with pytest.raises(DealError):
        mrr([{"id": 1, "stage": "negotiating", "package": "AI Website"}])
    with pytest.raises(DealError):
        pipeline_value([{"id": 1, "stage": "negotiating", "package": "AI Website"}])
