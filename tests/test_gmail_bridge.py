import base64
import email
import email.policy
import os
import re
import sys
from datetime import date, datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("AGENCY_DB_PATH", ":memory:")

import pytest

from app.gmail_bridge import (
    DRAFT_ENDPOINT,
    bounced_recipients,
    build_sent_index,
    draft_payload_for_touch,
    gmail_search_query,
    html_to_text,
    match_reply,
    match_reply_to_lead,
    normalize_gmail_message,
    triage_inbox_batch,
)
from app.outreach_sequencer import (
    OPT_OUT_LINE,
    NotSendable,
    plan_due_touches,
    record_approval,
)

OWNER = "owner@ghostcorp.example"
SENDER = {
    "business_name": "GhostCorp Web Services",
    "postal_address": "PO Box 4821, Elkhart, IN 46515",
    "from_name": "Sam at GhostCorp",
}

LEADS = [
    {"id": 1, "name": "Rivera Plumbing", "email": "jane@riveraplumbing.com", "prospect_key": "k1"},
    {"id": 2, "name": "Oak Dental", "email": "frontdesk@oakdental.com", "prospect_key": "k2"},
    {"id": 3, "name": "Contoso Roofing", "email": "mike@contosoroofing.com", "prospect_key": "k3"},
    {"id": 4, "name": "Never Emailed Bakery", "email": "hello@neveremailed.com", "prospect_key": "k4"},
]
TOUCHES = [
    {"lead_id": 1, "touch_number": 1, "status": "sent", "sent_at": "2026-12-14",
     "thread_id": "thr-rivera"},
    {"lead_id": 2, "touch_number": 1, "status": "sent", "sent_at": "2026-12-14",
     "gmail_thread_id": "thr-oak"},
    {"lead_id": 3, "touch_number": 1, "status": "sent", "sent_at": "2026-12-15"},
    {"lead_id": 4, "touch_number": 1, "status": "awaiting_approval"},
]


def b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii").rstrip("=")


def hdrs(**pairs):
    return [{"name": k.replace("_", "-"), "value": v} for k, v in pairs.items()]


def full_message(mid, thread, headers, parts=None, body=None, labels=("INBOX", "UNREAD"),
                 mime="multipart/alternative", internal="1798286400000"):
    payload = {"partId": "", "mimeType": mime, "filename": "", "headers": headers,
               "body": {"size": 0}}
    if parts is not None:
        payload["parts"] = parts
    if body is not None:
        payload["body"] = {"size": len(body), "data": b64(body)}
    return {"id": mid, "threadId": thread, "labelIds": list(labels), "snippet": "",
            "internalDate": internal, "payload": payload}


def text_part(pid, text, mime="text/plain"):
    return {"partId": pid, "mimeType": mime, "filename": "",
            "headers": [{"name": "Content-Type", "value": f'{mime}; charset="UTF-8"'}],
            "body": {"size": len(text), "data": b64(text)}}


@pytest.fixture
def index():
    return build_sent_index(TOUCHES, LEADS)


# --- fixtures ---------------------------------------------------------------

GMAIL_BOUNCE_TEXT = (
    "\r\n** Address not found **\r\n\r\n"
    "Your message wasn't delivered to mike@contosoroofing.com because the address "
    "couldn't be found, or is unable to receive mail.\r\n\r\n"
    "Learn more here: https://support.google.com/mail/?p=NoSuchUser\r\n\r\n"
    "The response from the remote server was:\r\n"
    "550 5.1.1 The email account that you tried to reach does not exist.\r\n"
)


def gmail_bounce():
    return full_message(
        "m-bounce-gmail", "thr-unknown-bounce",
        hdrs(From="Mail Delivery Subsystem <mailer-daemon@googlemail.com>",
             To=OWNER, Subject="Delivery Status Notification (Failure)",
             Date="Fri, 26 Dec 2026 09:00:00 -0500",
             Content_Type='multipart/report; boundary="b1"; report-type=delivery-status'),
        mime="multipart/report",
        parts=[
            {"partId": "0", "mimeType": "multipart/alternative", "filename": "", "headers": [],
             "body": {"size": 0},
             "parts": [text_part("0.0", GMAIL_BOUNCE_TEXT),
                       text_part("0.1", "<p><b>Address not found</b></p>", "text/html")]},
            {"partId": "1", "mimeType": "message/delivery-status", "filename": "",
             "headers": [{"name": "Content-Type", "value": "message/delivery-status"}],
             "body": {"size": 10, "data": b64(
                 "Reporting-MTA: dns; googlemail.com\n\n"
                 "Final-Recipient: rfc822; mike@contosoroofing.com\n"
                 "Action: failed\nStatus: 5.1.1\n")}},
            {"partId": "2", "mimeType": "message/rfc822", "filename": "", "headers": [],
             "body": {"size": 0},
             "parts": [text_part("2.0", "Hi Contoso Roofing team, free scan... To: jane@riveraplumbing.com")]},
        ],
    )


O365_BODY = (
    "Your message to mike@contosoroofing.com couldn't be delivered.\r\n\r\n"
    "mike wasn't found at contosoroofing.com.\r\n\r\n"
    "Action Required\r\nUnknown To address\r\n\r\n"
    "Diagnostic information for administrators:\r\n"
    "Generating server: BN8PR12MB.namprd12.prod.outlook.com\r\n"
    "mike@contosoroofing.com\r\n"
    "Remote Server returned '550 5.1.10 RESOLVER.ADR.RecipientNotFound; "
    "Recipient not found by SMTP address lookup'\r\n"
)


def o365_bounce():
    return full_message(
        "m-bounce-o365", "thr-o365",
        hdrs(From="Microsoft Outlook <postmaster@contosoroofing.onmicrosoft.com>",
             To=OWNER, Subject="Undeliverable: Free web-presence scan for Contoso Roofing"),
        parts=[text_part("0", O365_BODY),
               text_part("1", "<html><body><p>Your message couldn't be delivered.</p></body></html>",
                         "text/html")],
    )


def human_reply():
    return full_message(
        "m-human", "thr-rivera",
        hdrs(From='"Jane Rivera" <Jane@RiveraPlumbing.com>', To=OWNER,
             Subject="Re: Free web-presence scan for Rivera Plumbing",
             Date="Fri, 26 Dec 2026 10:15:00 -0500"),
        parts=[text_part("0", "Yes please, how much would the full thing cost?\r\n\r\n"
                              "On Mon, Dec 14, 2026 at 9:00 AM Sam <owner@ghostcorp.example> wrote:\r\n"
                              "> Hi Rivera Plumbing team,\r\n> " + OPT_OUT_LINE + "\r\n"),
               text_part("1", "<div>Yes please</div>", "text/html")],
    )


def out_of_office():
    return full_message(
        "m-ooo", "thr-oak",
        hdrs(From="Oak Dental <frontdesk@oakdental.com>", To=OWNER,
             Subject="Automatic reply: Free web-presence scan for Oak Dental",
             Auto_Submitted="auto-replied"),
        mime="text/plain",
        body="Thank you for your email. I am currently away from the office until "
             "January 5 with limited access to email.",
    )


def colleague_reply():
    return full_message(
        "m-colleague", "thr-oak",
        hdrs(From="Dr. Patel <drpatel@oakdental-group.com>", To=OWNER,
             Subject="Re: Free web-presence scan for Oak Dental"),
        mime="text/plain",
        body="Please remove us from your list.\n\nOn Mon, Dec 14 Sam wrote:\n> hi",
    )


def html_only_reply():
    html = ("<html><head><style>p{color:red}</style><script>alert(1)</script></head><body>"
            "<div dir=\"ltr\">Sounds interesting &amp; timely &mdash; can you send more info?</div>"
            "<div class=\"gmail_quote\"><div class=\"gmail_attr\">On Mon, Dec 14, 2026 at 9:00 AM "
            "Sam &lt;owner@ghostcorp.example&gt; wrote:<br></div>"
            "<blockquote class=\"gmail_quote\"><div>Reply \"stop\" and we won't email you again.</div>"
            "</blockquote></div></body></html>")
    return full_message(
        "m-html", "thr-other",
        hdrs(From="Mike <mike@contosoroofing.com>", To=OWNER,
             Subject="Re: Free web-presence scan for Contoso Roofing"),
        mime="text/html", body=html,
    )


def stranger():
    return {"id": "m-stranger", "threadId": "thr-stranger",
            "sender": "Random Vendor <deals@vendor.example>",
            "subject": "Partnership opportunity", "plaintextBody": "Want to buy leads?",
            "date": "2026-12-26T08:00:00Z", "labelIds": ["INBOX"]}


def own_sent():
    return full_message(
        "m-own", "thr-rivera",
        hdrs(From=f"Sam <{OWNER}>", To="jane@riveraplumbing.com",
             Subject="Following up: web-presence scan for Rivera Plumbing"),
        mime="text/plain", body="Quick follow-up", labels=("SENT",),
    )


# --- normalize --------------------------------------------------------------

def test_normalize_full_prefers_plain_and_lowercases_sender():
    n = normalize_gmail_message(human_reply())
    assert n["message_id"] == "m-human"
    assert n["thread_id"] == "thr-rivera"
    assert n["from_addr"] == "jane@riveraplumbing.com"
    assert n["subject"].startswith("Re: Free web-presence scan")
    assert n["body_text"].startswith("Yes please, how much")
    assert "<div>" not in n["body_text"]
    assert "\r" not in n["body_text"]
    assert n["received_at"] == "2026-12-26T12:00:00Z"  # internalDate wins
    assert n["headers"]["subject"] == n["subject"]
    assert "From" not in n["headers"]
    assert n["label_ids"] == ["INBOX", "UNREAD"]


def test_normalize_simple_shape():
    n = normalize_gmail_message(stranger())
    assert n == {
        "message_id": "m-stranger", "thread_id": "thr-stranger",
        "from_addr": "deals@vendor.example", "subject": "Partnership opportunity",
        "body_text": "Want to buy leads?", "received_at": "2026-12-26T08:00:00Z",
        "headers": {}, "label_ids": ["INBOX"], "delivery_status": "",
    }


def test_normalize_simple_shape_rfc2822_date_and_idempotent():
    msg = dict(stranger(), date="Fri, 26 Dec 2026 09:00:00 -0500")
    n = normalize_gmail_message(msg)
    assert n["received_at"] == "2026-12-26T14:00:00Z"
    assert normalize_gmail_message(n) == n


def test_normalize_html_only_drops_script_and_quotes_blockquote():
    n = normalize_gmail_message(html_only_reply())
    assert "Sounds interesting & timely \u2014 can you send more info?" in n["body_text"]
    assert "alert" not in n["body_text"] and "color" not in n["body_text"]
    assert "> Reply \"stop\"" in n["body_text"]


def test_normalize_bounce_keeps_delivery_status_and_ignores_attached_original():
    n = normalize_gmail_message(gmail_bounce())
    assert "Address not found" in n["body_text"]
    assert "jane@riveraplumbing.com" not in n["body_text"]  # inside message/rfc822
    assert "Final-Recipient: rfc822; mike@contosoroofing.com" in n["delivery_status"]
    assert n["received_at"] == "2026-12-26T12:00:00Z"


def test_normalize_tolerates_bad_base64_and_unknown_charset():
    msg = full_message("m-bad", "t", hdrs(From="a@b.com"), mime="text/plain")
    msg["payload"]["body"] = {"size": 3, "data": "!!!not base64!!!"}
    assert normalize_gmail_message(msg)["body_text"] == ""
    part = text_part("0", "hello")
    part["headers"] = [{"name": "Content-Type", "value": "text/plain; charset=x-nonsense"}]
    msg2 = full_message("m-cs", "t", hdrs(From="a@b.com"), parts=[part])
    assert normalize_gmail_message(msg2)["body_text"] == "hello"


def test_html_to_text_survives_malformed_markup():
    assert html_to_text("<p>Hi<div><b>there</p></blockquote>") == "Hi\nthere"
    assert html_to_text("") == ""


# --- matching ---------------------------------------------------------------

def test_build_sent_index_uses_sent_touches_only(index):
    assert index["threads"] == {"thr-rivera": 1, "thr-oak": 2}
    assert index["emails"] == {"jane@riveraplumbing.com": 1, "frontdesk@oakdental.com": 2,
                               "mike@contosoroofing.com": 3}


def test_match_by_thread_first(index):
    n = normalize_gmail_message(human_reply())
    assert match_reply(n, LEADS, index) == {"lead_id": 1, "method": "thread",
                                            "bounced_recipient": None}


def test_match_different_address_same_thread(index):
    n = normalize_gmail_message(colleague_reply())
    assert match_reply_to_lead(n, LEADS, index) == 2


def test_match_by_sender_when_thread_unknown(index):
    n = normalize_gmail_message(html_only_reply())
    assert match_reply(n, LEADS, index)["method"] == "sender"
    assert match_reply_to_lead(n, LEADS, index) == 3


def test_match_gmail_bounce_by_failed_recipient(index):
    n = normalize_gmail_message(gmail_bounce())
    assert bounced_recipients(n)[0] == "mike@contosoroofing.com"
    assert match_reply(n, LEADS, index) == {"lead_id": 3, "method": "bounce_recipient",
                                            "bounced_recipient": "mike@contosoroofing.com"}


def test_match_o365_bounce_by_failed_recipient(index):
    n = normalize_gmail_message(o365_bounce())
    assert bounced_recipients(n) == ["mike@contosoroofing.com"]
    assert match_reply_to_lead(n, LEADS, index) == 3


def test_x_failed_recipients_header_and_flat_index():
    msg = {"id": "m-x", "threadId": "t-x", "sender": "MAILER-DAEMON@mx.example",
           "subject": "Undelivered Mail Returned to Sender", "plaintextBody": "failed",
           "headers": {"X-Failed-Recipients": "jane@riveraplumbing.com"}, "labelIds": ["INBOX"]}
    n = normalize_gmail_message(msg)
    assert match_reply_to_lead(n, LEADS, {"jane@riveraplumbing.com": 1, "thr-zzz": 9}) == 1


def test_bounce_phrases_in_a_human_reply_do_not_count(index):
    msg = {"id": "m-q", "threadId": "t-q", "sender": "deals@vendor.example",
           "subject": "question", "labelIds": ["INBOX"],
           "plaintextBody": "My note wasn't delivered to mike@contosoroofing.com because of you?"}
    n = normalize_gmail_message(msg)
    assert bounced_recipients(n) == []
    assert match_reply_to_lead(n, LEADS, index) is None


def test_unsent_lead_and_stranger_are_unmatched(index):
    assert match_reply_to_lead(normalize_gmail_message(stranger()), LEADS, index) is None
    never = dict(stranger(), id="m-never", sender="hello@neveremailed.com")
    assert match_reply_to_lead(normalize_gmail_message(never), LEADS, index) is None
    assert match_reply_to_lead(normalize_gmail_message(stranger()), LEADS, {}) is None


# --- batch ------------------------------------------------------------------

def batch():
    return [gmail_bounce(), o365_bounce(), human_reply(), out_of_office(),
            colleague_reply(), html_only_reply(), stranger(), own_sent()]


def test_triage_inbox_batch_labels_and_skips(index):
    result = triage_inbox_batch(batch(), LEADS, index, already_processed_ids={"m-processed"},
                                owner_address=f"Sam <{OWNER}>")
    by_id = {item["message_id"]: item for item in result["items"]}
    assert set(by_id) == {"m-bounce-gmail", "m-bounce-o365", "m-human", "m-ooo",
                          "m-colleague", "m-html"}
    assert result["unmatched"] == 1
    assert result["unmatched_message_ids"] == ["m-stranger"]
    assert result["skipped_own"] == 1
    assert result["skipped_processed"] == 0
    assert result["sends_anything"] is False

    labels = {mid: item["triage"]["label"] for mid, item in by_id.items()}
    assert labels == {"m-bounce-gmail": "bounce", "m-bounce-o365": "bounce",
                      "m-human": "interested", "m-ooo": "auto_reply",
                      "m-colleague": "stop", "m-html": "interested"}

    assert by_id["m-bounce-gmail"]["apply_to_email"] == "mike@contosoroofing.com"
    assert by_id["m-bounce-gmail"]["lead_id"] == 3
    assert by_id["m-colleague"]["lead_id"] == 2
    assert by_id["m-colleague"]["from_addr"] == "drpatel@oakdental-group.com"
    assert by_id["m-colleague"]["apply_to_email"] == "frontdesk@oakdental.com"
    assert by_id["m-human"]["match_method"] == "thread"
    assert all(item["triage"]["sends_anything"] is False for item in result["items"])


def test_triage_inbox_batch_skips_processed_and_duplicates(index):
    msgs = [human_reply(), human_reply(), out_of_office()]
    result = triage_inbox_batch(msgs, LEADS, index, already_processed_ids=["m-ooo"])
    assert [i["message_id"] for i in result["items"]] == ["m-human"]
    assert result["skipped_processed"] == 2


def test_owner_address_without_sent_label_is_skipped(index):
    own = own_sent()
    own["labelIds"] = ["INBOX"]
    result = triage_inbox_batch([own], LEADS, index, [], owner_address=OWNER)
    assert result["skipped_own"] == 1 and result["items"] == []


def test_triage_accepts_leads_as_dict(index):
    result = triage_inbox_batch([human_reply()], {1: LEADS[0]}, index, ())
    assert result["items"][0]["lead_email"] == "jane@riveraplumbing.com"


# --- search query -----------------------------------------------------------

def test_gmail_search_query():
    assert gmail_search_query(date(2026, 12, 1)) == "in:inbox -from:me after:2026/12/01"
    assert gmail_search_query(datetime(2026, 1, 9, 15, 0)) == "in:inbox -from:me after:2026/01/09"
    assert gmail_search_query("2026-12-20") == "in:inbox -from:me after:2026/12/20"


@pytest.mark.parametrize("bad", ["2026-12-20 OR from:boss", "yesterday", "", None, 20261220])
def test_gmail_search_query_rejects_free_text(bad):
    with pytest.raises(ValueError):
        gmail_search_query(bad)


# --- draft payload ----------------------------------------------------------

def planned_draft():
    lead = {"id": 1, "name": "Rivera Plumbing", "email": "jane@riveraplumbing.com",
            "prospect_key": "k1", "city": "Connersville"}
    drafts = plan_due_touches([lead], [], [], {}, date(2026, 12, 28), sender=SENDER)
    assert len(drafts) == 1
    return drafts[0]


def decode(payload):
    raw = payload["message"]["raw"]
    return email.message_from_bytes(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)),
                                    policy=email.policy.default)


def test_draft_payload_refuses_unapproved_draft():
    with pytest.raises(NotSendable):
        draft_payload_for_touch(planned_draft(), OWNER)


def test_draft_payload_refuses_edit_after_approval():
    approved = record_approval(planned_draft(), "owner")
    approved["body"] = approved["body"].replace("free", "cheap", 1)
    with pytest.raises(NotSendable):
        draft_payload_for_touch(approved, OWNER)


def test_draft_payload_refuses_suppressed_recipient():
    approved = record_approval(planned_draft(), "owner")
    with pytest.raises(NotSendable):
        draft_payload_for_touch(approved, OWNER,
                                suppressions={"emails": ["jane@riveraplumbing.com"]})


@pytest.mark.parametrize("bad_from", ["not-an-address", "a@b.com\r\nBcc: x@y.com", ""])
def test_draft_payload_rejects_bad_from(bad_from):
    approved = record_approval(planned_draft(), "owner")
    with pytest.raises(ValueError):
        draft_payload_for_touch(approved, bad_from)


def test_draft_payload_for_approved_draft_decodes():
    approved = record_approval(planned_draft(), "owner")
    payload = draft_payload_for_touch(approved, OWNER)
    assert DRAFT_ENDPOINT == "users.drafts.create"
    assert set(payload) == {"message"}
    assert set(payload["message"]) == {"raw"}
    assert re.fullmatch(r"[A-Za-z0-9_\-]+=*", payload["message"]["raw"])
    msg = decode(payload)
    assert msg["To"] == "jane@riveraplumbing.com"
    assert msg["From"] == OWNER
    assert msg["Subject"] == "Free web-presence scan for Rivera Plumbing"
    assert msg["List-Unsubscribe"] == f"<mailto:{OWNER}?subject=unsubscribe>"
    assert msg.get_content_type() == "text/plain"
    body = msg.get_content()
    assert body.rstrip("\n") == approved["body"].rstrip("\n")
    assert body.rstrip().endswith(OPT_OUT_LINE)
    assert "PO Box 4821, Elkhart, IN 46515" in body
    assert "This is a business offer from GhostCorp Web Services" in body
    assert "Bcc" not in msg and "Cc" not in msg
