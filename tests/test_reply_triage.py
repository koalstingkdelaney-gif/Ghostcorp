import json
import re
from datetime import date

import pytest

from app.proposals import PACKAGES
from app.reply_triage import (BOOKING_LINK_PLACEHOLDER, apply_triage, classify_reply,
                              strip_quoted)
from app.store import Store

PITCH_QUOTE = (
    "\n\nOn Mon, Dec 22, 2026 at 9:14 AM Ghost Corp <hello@example.com> wrote:\n"
    "> Hi there, I ran a free web-presence scan of your site.\n"
    "> Would you like a quick demo of our AI Front Desk? Tell me more if yes.\n"
    "> Reply STOP to unsubscribe.\n"
)

# (subject, body, from_addr, headers, expected_label)
SAMPLES = [
    # --- bounces ---
    ("Delivery Status Notification (Failure)",
     "Address not found\n\nYour message wasn't delivered to info@plumber.example because "
     "the address couldn't be found, or is unable to receive mail.\n\n"
     "The response from the remote server was:\n550 5.1.1 The email account that you tried "
     "to reach does not exist.\n\n----- Original message -----\nWould you like a demo? "
     "Reply STOP to unsubscribe.",
     "Mail Delivery Subsystem <mailer-daemon@googlemail.com>", None, "bounce"),
    ("Undeliverable: Free web presence scan for Bayside Dental",
     "Delivery has failed to these recipients or groups:\n\nfrontdesk@dental.example\n"
     "The email address you entered couldn't be found.\n\nRemote Server returned "
     "'550 5.1.1 RESOLVER.ADR.RecipNotFound; not found'",
     "postmaster@dental.example", None, "bounce"),
    ("Returned mail: see transcript for details",
     "The original message was received.\n----- The following addresses had permanent "
     "fatal errors -----\n<owner@roofing.example>\n550 5.1.1 User unknown",
     "MAILER-DAEMON@mx.roofing.example", {"Content-Type":
                                          "multipart/report; report-type=delivery-status"},
     "bounce"),
    ("Re: quick question", "Sorry, no such user here. 550 5.1.1 recipient address rejected",
     "relay@mail.example", None, "bounce"),
    # --- auto replies ---
    ("Automatic reply: Free web presence scan for Oak Street Bakery",
     "Thank you for your email. I am out of the office until January 5 with limited "
     "access to email.", "maria@bakery.example", None, "auto_reply"),
    ("Out of Office", "I'm currently away and will respond as soon as I return.",
     "joe@hvac.example", None, "auto_reply"),
    ("Re: Your website", "Thanks for contacting us, a team member will be in touch.",
     "support@salon.example", {"Auto-Submitted": "auto-replied"}, "auto_reply"),
    # --- stop ---
    ("Re: Free scan", "Please remove me from your list.", "tom@garage.example", None, "stop"),
    ("Re: Free scan", "STOP", "a@b.example", None, "stop"),
    ("Re: Free scan", "not interested thanks", "a@b.example", None, "stop"),
    ("Re: Free scan", "Stop emailing me or I'm reporting this as spam!!",
     "angry@shop.example", None, "stop"),
    ("Unsubscribe", "", "x@y.example", None, "stop"),
    ("Re: Free scan", "Do not contact us again.", "x@y.example", None, "stop"),
    ("Re: Free scan", "Not interested right now, maybe next year.", "x@y.example", None,
     "stop"),  # ambiguous stop vs not_now -> stop
    ("Re: Free scan", "Sure, but actually please take me off your list.", "x@y.example",
     None, "stop"),  # ambiguous stop vs interested -> stop
    ("Re: Free scan", "stop" + PITCH_QUOTE, "x@y.example", None, "stop"),
    # --- wrong person ---
    ("Re: Free scan", "Wrong person, try our office manager Linda.", "x@y.example", None,
     "wrong_person"),
    ("Re: Free scan", "Dave no longer works here.", "x@y.example", None, "wrong_person"),
    # --- not now ---
    ("Re: Free scan", "Maybe after the holidays.", "x@y.example", None, "not_now"),
    ("Re: Free scan", "We're in our busy season, reach out next quarter.", "x@y.example",
     None, "not_now"),
    # --- interested ---
    ("Re: Free scan", "How much does this cost?", "x@y.example", None, "interested"),
    ("Re: Free scan", "Sure, send me more info", "x@y.example", None, "interested"),
    ("Re: Free scan", "Can you show me how the chat would work on our site? Call me "
     "after 3.", "x@y.example", None, "interested"),
    ("Re: Free scan", "Yes" + PITCH_QUOTE, "x@y.example", None, "interested"),
    # --- question / unknown ---
    ("Re: Free scan", "Does it work with Squarespace?", "x@y.example", None, "question"),
    ("Re: Free scan", "Who gave you this address?", "x@y.example", None, "question"),
    ("Re: Free scan", "Got it.", "x@y.example", None, "unknown"),
    # quoted pitch alone must not trigger anything
    ("Re: Free scan", "Ok noted." + PITCH_QUOTE, "x@y.example", None, "unknown"),
    ("Re: Free scan", "Received." + PITCH_QUOTE, "x@y.example", None, "unknown"),
]


@pytest.mark.parametrize("subject,body,sender,headers,expected", SAMPLES)
def test_realistic_samples(subject, body, sender, headers, expected):
    result = classify_reply(subject, body, sender, headers)
    assert result["label"] == expected, result["reasons"]
    assert 0 < result["confidence"] <= 0.99
    assert result["sends_anything"] is False
    if expected != "unknown":
        assert result["reasons"]


def test_sample_count_is_at_least_twenty():
    assert len(SAMPLES) >= 20


def test_strip_quoted_removes_quotes_and_thread():
    assert strip_quoted("stop" + PITCH_QUOTE) == "stop"
    assert strip_quoted("hi\n> demo please\nthanks") == "hi\nthanks"
    outlook = "Not for us.\n\n-----Original Message-----\nFrom: G\nSubject: demo"
    assert strip_quoted(outlook) == "Not for us."
    header_block = "No.\n\nFrom: Ghost Corp <a@b.c>\nSent: Monday\nTo: x\nDemo?"
    assert strip_quoted(header_block) == "No."


def test_quoted_demo_does_not_make_stop_interested():
    result = classify_reply("Re: Free scan", "Please stop." + PITCH_QUOTE, "x@y.example")
    assert result["label"] == "stop"
    assert all("demo" not in reason for reason in result["reasons"])


def test_actions_per_label():
    def types(label_body):
        return [a["type"] for a in classify_reply("Re: x", label_body, "x@y.example")["actions"]]

    stop = classify_reply("Re: x", "unsubscribe", "x@y.example")["actions"]
    assert stop[0] == {**stop[0], "type": "suppress_email", "reason": "opt_out",
                       "must_honor": True}
    assert "10 business days" in stop[0]["note"]
    bounce = classify_reply("Undeliverable: x", "", "postmaster@x.example")["actions"]
    assert bounce[0] == {"type": "suppress_email", "reason": "hard_bounce"}
    auto = classify_reply("Automatic reply: x", "", "x@y.example")["actions"]
    assert auto == [{"type": "no_change"}, {"type": "pause_sequence", "days": 2}]
    assert types("Wrong person, sorry") == ["stop_sequence", "flag_for_owner"]
    nurture = classify_reply("Re: x", "maybe later", "x@y.example")["actions"]
    assert nurture == [{"type": "stop_sequence"}, {"type": "set_nurture_date", "days": 90}]
    assert types("tell me more") == ["stop_sequence", "create_item"]
    assert types("Is it hard to set up?") == ["stop_sequence", "create_item"]


def _allowed_prices():
    allowed = set()
    for pkg in PACKAGES.values():
        allowed |= {pkg["upfront_usd"], pkg["monthly_usd"], pkg["optional_care_monthly_usd"]}
    return allowed


@pytest.mark.parametrize("body", ["How much does this cost?", "Sure, send me more info",
                                  "What's your pricing for the chat thing?",
                                  "Does it handle phone calls?"])
def test_suggested_reply_uses_rate_card_only_and_booking_placeholder(body):
    result = classify_reply("Re: Free scan", body, "x@y.example")
    item = result["actions"][1]
    assert item["kind"] == "reply_draft_needed" and item["requires_owner_approval"] is True
    draft = item["suggested_reply"]
    assert BOOKING_LINK_PLACEHOLDER in draft and "15-minute demo" in draft
    prices = {int(p) for p in re.findall(r"\$(\d+)", draft)}
    assert prices <= _allowed_prices()
    if "cost" in body or "pricing" in body:
        front = PACKAGES["AI Front Desk"]
        assert f"${front['upfront_usd']}" in draft and f"${front['monthly_usd']}/month" in draft
        assert "not phone calls" in draft
    else:
        assert "$" not in draft


def test_classification_is_deterministic():
    args = ("Re: Free scan", "How much?" + PITCH_QUOTE, "x@y.example", None)
    assert classify_reply(*args) == classify_reply(*args)


def _audit(store):
    return [dict(r) for r in store.conn.execute(
        "SELECT actor, action, detail FROM audit_log ORDER BY id")]


def test_apply_triage_stop_suppresses_and_logs(tmp_path):
    store = Store(str(tmp_path / "triage.db"))
    result = classify_reply("Re: Free scan", "Please remove me from your list." + PITCH_QUOTE,
                            "Tom <Tom@Garage.example>")
    summary = apply_triage(store, " Tom@Garage.example ", result)
    assert summary["suppressed"] is True and summary["suppression_reason"] == "opt_out"
    assert summary["sent"] is False
    assert store.is_suppressed("tom@garage.example")
    row = store.conn.execute("SELECT reason FROM suppressions").fetchone()
    assert row["reason"] == "opt_out"
    events = _audit(store)
    assert summary["audit_events"] == len(events) == 3
    assert {e["actor"] for e in events} == {"reply_triage"}
    assert [e["action"] for e in events] == ["reply_triage.classified.stop",
                                             "reply_triage.suppressed",
                                             "reply_triage.stop_sequence"]
    assert all("remove me" not in e["detail"] for e in events)  # body never logged
    # suppressed address can no longer be added as a lead
    assert store.add_lead({"name": "Garage", "email": "tom@garage.example"}) == "suppressed"


def test_apply_triage_bounce_uses_lead_email_not_daemon(tmp_path):
    store = Store(str(tmp_path / "triage.db"))
    result = classify_reply(*SAMPLES[0][:4])
    summary = apply_triage(store, "info@plumber.example", result)
    assert summary["suppression_reason"] == "hard_bounce"
    assert store.is_suppressed("info@plumber.example")
    assert not store.is_suppressed("mailer-daemon@googlemail.com")


def test_apply_triage_interested_creates_owner_item_without_suppressing(tmp_path):
    store = Store(str(tmp_path / "triage.db"))
    result = classify_reply("Re: Free scan", "How much does this cost?", "x@y.example")
    summary = apply_triage(store, "x@y.example", result)
    assert summary["suppressed"] is False and not store.is_suppressed("x@y.example")
    assert summary["owner_items"][0]["kind"] == "reply_draft_needed"
    assert BOOKING_LINK_PLACEHOLDER in summary["owner_items"][0]["suggested_reply"]
    actions = [e["action"] for e in _audit(store)]
    assert actions == ["reply_triage.classified.interested", "reply_triage.stop_sequence",
                       "reply_triage.create_item"]
    assert store.summary()["jobs_pending"] == 0  # nothing queued for sending


def test_apply_triage_dates_for_nurture_and_pause(tmp_path):
    store = Store(str(tmp_path / "triage.db"))
    today = date(2026, 12, 25)
    nurture = apply_triage(store, "a@b.example",
                           classify_reply("Re: x", "Maybe after the holidays.", "a@b.example"),
                           today=today)
    assert nurture["recorded_actions"][1] == {"type": "set_nurture_date",
                                              "nurture_on": "2027-03-25"}
    pause = apply_triage(store, "a@b.example",
                         classify_reply("Automatic reply: x", "", "a@b.example"), today=today)
    assert pause["recorded_actions"][1] == {"type": "pause_sequence", "until": "2026-12-27"}
    detail = json.loads(_audit(store)[-1]["detail"])
    assert detail == {"lead_email": "a@b.example", "type": "pause_sequence",
                      "until": "2026-12-27"}


def test_apply_triage_without_email_logs_skip_and_rejects_bad_label(tmp_path):
    store = Store(str(tmp_path / "triage.db"))
    summary = apply_triage(store, "", classify_reply("Re: x", "STOP", "a@b.example"))
    assert summary["suppressed"] is False
    assert "reply_triage.suppression_skipped_no_email" in [e["action"] for e in _audit(store)]
    with pytest.raises(ValueError):
        apply_triage(store, "a@b.example", {"label": "send_now", "actions": []})


def test_bare_no_is_stop_like_the_sequencer():
    from app import outreach_sequencer
    from app.reply_triage import classify_reply as _classify
    for text in ("No", "No.", "no", " NO! ", "No.\n\nOn Mon, Dec 28, 2026 at 10:00 AM Ghost Corp wrote:\n> Hi"):
        assert _classify("Re: scan", text, "owner@acme.com")["label"] == "stop", text
    assert outreach_sequencer.classify_reply_text("No.") == "opt_out"
    # "No" inside a longer reply is not a bare refusal.
    assert _classify("Re: scan", "No problem, send it over please", "owner@acme.com")["label"] != "stop"
    assert _classify("Re: scan", "Not today, maybe next quarter", "owner@acme.com")["label"] != "stop"
