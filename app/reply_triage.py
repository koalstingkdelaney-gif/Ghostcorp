"""Deterministic, rule-first triage of inbound replies to cold outreach.

What this module does:
- ``classify_reply`` labels one inbound reply (bounce, auto_reply, stop,
  wrong_person, not_now, interested, question, unknown) with plain regular
  expressions over the sender, subject, headers and the reply's own text.
  Quoted text (``>`` lines, everything after an ``On ... wrote:`` line or an
  Outlook ``-----Original Message-----`` / ``From: ... Sent:`` block) is
  stripped first, so words from our own pitch or footer never trigger a label.
- ``apply_triage`` records the result: it calls ``Store.suppress`` for stop
  and bounce, and ``Store.log`` for an audit trail of every intended action.

What this module does NOT do:
- It does not connect to any mailbox, fetch mail, or read anyone's inbox.
  A caller must hand it the subject, body, sender and headers.
- It never sends, schedules or queues any email, text or call. A suggested
  reply is a draft for the owner to approve and send themselves.
- It does not use a language model, the network, or any third-party package.
- The store has no outreach-sequence, nurture-date or owner-review tables.
  "Stop sequence", "pause 2 days", "nurture +90 days" and "reply draft
  needed" are therefore returned to the caller and written to the audit log
  only; nothing else in the repo acts on them yet. Opt-outs and hard bounces
  ARE enforced, because ``Store.add_lead`` refuses suppressed addresses.
- Rules are English-only and heuristic. When a reply could be an opt-out and
  something else, it is treated as an opt-out (stop wins ties).
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta

from app.proposals import PACKAGES

LABELS = ("bounce", "auto_reply", "stop", "wrong_person", "not_now",
          "interested", "question", "unknown")

AUDIT_ACTOR = "reply_triage"
NURTURE_DAYS = 90
AUTO_REPLY_PAUSE_DAYS = 2
BOOKING_LINK_PLACEHOLDER = "{BOOKING_LINK}"
CAN_SPAM_NOTE = ("CAN-SPAM allows up to 10 business days to honor an opt-out; "
                 "this module records it immediately.")

_FLAGS = re.IGNORECASE | re.MULTILINE


def _rx(*patterns: str) -> list[re.Pattern]:
    return [re.compile(p, _FLAGS) for p in patterns]


# --- quoted-text stripping -------------------------------------------------

_QUOTE_CUT = _rx(
    r"^\s*On\b[^\n]{0,300}?\bwrote:\s*$",            # Gmail / Apple Mail, one line
    r"^\s*On\b[^\n]{0,200}\n[^\n]{0,200}\bwrote:\s*$",  # wrapped onto two lines
    r"^\s*-{2,}\s*Original Message\s*-{2,}\s*$",     # Outlook classic
    r"^\s*_{5,}\s*$",                                 # Outlook web separator
    r"^\s*From:[^\n]*\n\s*(Sent|Date):",              # Outlook header block
    r"^\s*-{2,}\s*Forwarded message\s*-{2,}\s*$",
)


def strip_quoted(body: str) -> str:
    """Return only the replier's own text: no quoted lines, no quoted thread."""
    text = (body or "").replace("\r\n", "\n").replace("\r", "\n")
    cut = len(text)
    for pattern in _QUOTE_CUT:
        match = pattern.search(text)
        if match:
            cut = min(cut, match.start())
    text = text[:cut]
    kept = [line for line in text.split("\n") if not line.lstrip().startswith(">")]
    return "\n".join(kept).strip()


# --- rules -------------------------------------------------------------------

_BOUNCE_SENDER = re.compile(r"(mailer-daemon|postmaster|mail delivery (sub)?system)",
                            re.IGNORECASE)
_BOUNCE_SUBJECT = _rx(
    r"delivery status notification", r"\bundeliverable\b", r"\bundelivered mail\b",
    r"delivery (has )?failed", r"mail delivery failed", r"returned mail",
    r"failure notice", r"delivery failure", r"could not be delivered",
)
_BOUNCE_BODY = _rx(
    r"\b550[ -]5\.1\.1\b", r"\b5\.1\.1\b", r"\b550\b[^\n]{0,80}(user|recipient|mailbox|address)",
    r"address not found", r"your message wasn'?t delivered",
    r"wasn'?t delivered to", r"couldn'?t be delivered", r"could not be delivered",
    r"recipient address rejected", r"user unknown", r"no such user",
    r"mailbox (unavailable|not found|does not exist)", r"delivery has failed",
)

_AUTO_SUBJECT = _rx(
    r"^\s*automatic reply\b", r"^\s*auto(matic)?[- ]?(reply|response)\b",
    r"\bout of (the )?office\b", r"^\s*autoreply\b", r"\bOOO\b", r"\bon vacation\b",
    r"\baway from (my|the) (desk|office)\b",
)
_AUTO_BODY = _rx(
    r"\bout of (the )?office\b", r"\bi am currently away\b", r"\bi'?m currently away\b",
    r"\bon (annual |parental |maternity )?leave\b", r"\blimited access to (my )?e-?mail\b",
    r"\bthis is an automated (reply|response|message)\b",
    r"\bwe have received your (message|email|enquiry|inquiry)\b",
    r"\bwill (respond|reply|get back to you) (as soon as|when|upon)\b",
)

_STOP = _rx(
    r"\A\W*stop\W*\Z",                 # the whole reply is just STOP
    r"\A\W*stop\b",                    # reply starts with "stop"
    r"\A\W*no\W*\Z",                   # the whole reply is just "No" / "No." (as the sequencer)
    r"\bplease stop\b",
    r"\bstop (e-?mailing|contacting|sending|messaging|spamming|writing|this)\b",
    r"\bun-?subscribe\b", r"\bopt(ing)?[- ]?out\b",
    r"\bremove (me|us|my|our|this)\b", r"\btake (me|us) off\b",
    r"\b(do not|don'?t|dont|never) (contact|e-?mail|message|write|reach out|call)\b",
    r"\bnot interested\b", r"\bno,? thank(s| you)\b", r"\bno interest\b",
    r"\bleave (me|us) alone\b", r"\bspam(ming|mer)?\b", r"\bharass",
    r"\breport(ing)? (you|this)\b", r"\b(f+u*c*k|piss|bugger) off\b", r"\bget lost\b",
    r"\bcease\b", r"\bdelete my (e-?mail|address|details|info)\b",
    r"\b(off|from) your (mailing )?list\b",
)

_WRONG_PERSON = _rx(
    r"\bwrong (person|e-?mail|address|contact|guy|gal|business|company)\b",
    r"\bnot the (right|correct|best) (person|contact|one)\b",
    r"\b(no longer|doesn'?t|does not|don'?t) work(s)? (here|there|with us|for)\b",
    r"\bno longer with\b", r"\bleft the (company|business|firm)\b",
    r"\b(i'?m|i am) not the (owner|manager|decision maker|person)\b",
    r"\b(i|we) don'?t (handle|deal with|make decisions)\b", r"\bnot my (department|area|call)\b",
    r"\btry (our|my|the) (office manager|owner|manager|boss|front desk|marketing)\b",
    r"\b(contact|reach|email|talk to|speak (to|with)) (our|my|the) "
    r"(office manager|owner|manager|boss|marketing)\b",
    r"\byou(?:'?ll)? (want|need) to (contact|talk to|reach|email)\b",
)

_NOT_NOW = _rx(
    r"\bmaybe later\b", r"\bnot (right )?now\b", r"\bnot at (this|the moment|the present)\b",
    r"\bnot (a good|the right) time\b", r"\bnext (quarter|year|month|season|spring|summer|fall|autumn|winter)\b",
    r"\bbusy season\b", r"\bafter the (holidays?|new year|season|summer|busy season)\b",
    r"\bcircle back\b", r"\b(check|reach out|follow up|touch base) (back )?(again )?(in|after|next|later)\b",
    r"\bin a (few|couple( of)?) (weeks|months)\b", r"\btoo busy\b", r"\bswamped\b",
    r"\brevisit\b", r"\bdown the (road|line)\b", r"\bsome other time\b",
)

_INTERESTED = _rx(
    r"\A\W*(yes|yeah|yep|sure)\b", r"\bsounds (good|great|interesting)\b",
    r"\bhow much\b", r"\bpric(e|es|ing)\b", r"\bcost(s)?\b", r"\brates?\b",
    r"\btell me more\b", r"\bmore (info|information|details)\b",
    r"\bsend (me |us |over )?(the |some )?(details|info|information|more)\b",
    r"\bcan you show\b", r"\bshow me\b", r"\bcall me\b", r"\bgive (me|us) a (call|ring)\b",
    r"\bdemo\b", r"\b(i'?m|i am|we'?re|we are) interested\b", r"\binterested in\b",
    r"\blet'?s (talk|chat|set|book|do)\b",
    r"\b(set up|schedule|book) (a )?(call|time|meeting|chat)\b",
    r"\bwhat (does|would) (it|this|that) (cost|include|look like)\b",
    r"\b(free )?scan\b",
)

_PRICE_ASK = _rx(r"\bhow much\b", r"\bpric(e|es|ing)\b", r"\bcost(s)?\b", r"\brates?\b",
                 r"\bwhat (does|would) (it|this|that) cost\b")


def _hits(patterns: list[re.Pattern], text: str) -> list[str]:
    return [p.pattern for p in patterns if p.search(text)]


def _header(headers: dict | None, name: str) -> str:
    for key, value in (headers or {}).items():
        if str(key).lower() == name.lower():
            return str(value or "")
    return ""


def _confidence(base: float, extra_reasons: int) -> float:
    return round(min(0.99, base + 0.03 * max(0, extra_reasons)), 2)


# --- actions -----------------------------------------------------------------

def _rate_card_line() -> str:
    pkg = PACKAGES["AI Front Desk"]
    return (f"The AI Front Desk is ${pkg['upfront_usd']} one-time setup + "
            f"${pkg['monthly_usd']}/month — web chat and email only, not phone calls.")


def suggested_reply(label: str, own_text: str) -> str:
    """Draft a short reply for owner approval. Never sent by this module.

    The only price it can contain is the AI Front Desk rate card from
    app.proposals.PACKAGES, and only when the reply asked about price.
    """
    lines = ["Hi,", "", "Thanks for getting back to me."]
    if _hits(_PRICE_ASK, own_text):
        lines.append(_rate_card_line())
    if label == "question":
        lines.append("[Owner: answer their question here before sending.]")
    lines += [
        "The easiest way to see if it fits is a 15-minute demo — pick any time "
        f"that suits you here: {BOOKING_LINK_PLACEHOLDER}",
        "",
        "Thanks,",
        "{SENDER_NAME}",
    ]
    return "\n".join(lines)


def _actions(label: str, own_text: str) -> list[dict]:
    if label == "bounce":
        return [{"type": "suppress_email", "reason": "hard_bounce"},
                {"type": "stop_sequence"}]
    if label == "stop":
        return [{"type": "suppress_email", "reason": "opt_out", "must_honor": True,
                 "note": CAN_SPAM_NOTE},
                {"type": "stop_sequence"}]
    if label == "auto_reply":
        return [{"type": "no_change"},
                {"type": "pause_sequence", "days": AUTO_REPLY_PAUSE_DAYS}]
    if label == "wrong_person":
        return [{"type": "stop_sequence"},
                {"type": "flag_for_owner", "reason": "wrong_person"}]
    if label == "not_now":
        return [{"type": "stop_sequence"},
                {"type": "set_nurture_date", "days": NURTURE_DAYS}]
    if label in ("interested", "question"):
        return [{"type": "stop_sequence"},
                {"type": "create_item", "kind": "reply_draft_needed",
                 "requires_owner_approval": True,
                 "suggested_reply": suggested_reply(label, own_text)}]
    return [{"type": "flag_for_owner", "reason": "unclassified_reply"}]


# --- public API --------------------------------------------------------------

def classify_reply(subject: str, body: str, from_addr: str,
                   headers: dict | None = None) -> dict:
    """Label one inbound reply. Pure function: no I/O, no network, no sending.

    Returns ``{label, confidence, reasons, actions}``. ``reasons`` names the
    rules that fired; ``actions`` are intentions for the caller, never performed.
    """
    subject = subject or ""
    sender = from_addr or ""
    own = strip_quoted(body or "")

    def done(label: str, base: float, reasons: list[str]) -> dict:
        return {"label": label,
                "confidence": _confidence(base, len(reasons) - 1) if reasons else base,
                "reasons": reasons,
                "actions": _actions(label, own),
                "sends_anything": False}

    # 1. Bounces: system senders, delivery-report headers, SMTP failure codes.
    bounce = []
    if _BOUNCE_SENDER.search(sender):
        bounce.append("sender:mailer_daemon_or_postmaster")
    if "delivery-status" in _header(headers, "Content-Type").lower():
        bounce.append("header:delivery_status_report")
    if _header(headers, "X-Failed-Recipients"):
        bounce.append("header:x_failed_recipients")
    bounce += [f"subject:{p}" for p in _hits(_BOUNCE_SUBJECT, subject)]
    body_bounce = _hits(_BOUNCE_BODY, body or "")
    if bounce or len(body_bounce) >= 2:
        return done("bounce", 0.9, bounce + [f"body:{p}" for p in body_bounce])

    # 2. Opt-outs win every tie among human replies.
    stop = sorted(set(_hits(_STOP, own)) | set(_hits(_STOP, subject)))
    if stop:
        return done("stop", 0.9, [f"stop:{p}" for p in stop])

    # 3. Machine auto-replies.
    auto = []
    submitted = _header(headers, "Auto-Submitted").strip().lower()
    if submitted and submitted != "no":
        auto.append(f"header:auto_submitted={submitted}")
    for name in ("X-Autoreply", "X-Autorespond", "X-Auto-Response-Suppress"):
        if _header(headers, name):
            auto.append(f"header:{name.lower()}")
    if _header(headers, "Precedence").strip().lower() == "auto_reply":
        auto.append("header:precedence=auto_reply")
    auto += [f"subject:{p}" for p in _hits(_AUTO_SUBJECT, subject)]
    auto += [f"body:{p}" for p in _hits(_AUTO_BODY, own)]
    if auto:
        return done("auto_reply", 0.85, auto)

    for label, patterns, base in (("wrong_person", _WRONG_PERSON, 0.8),
                                  ("not_now", _NOT_NOW, 0.75),
                                  ("interested", _INTERESTED, 0.75)):
        hits = _hits(patterns, own)  # subject is usually our own pitch line
        if hits:
            return done(label, base, [f"{label}:{p}" for p in hits])

    if "?" in own:
        return done("question", 0.6, ["question:contains_question_mark"])
    return done("unknown", 0.2, [])


def apply_triage(store, lead_email: str, result: dict, *,
                 today: date | None = None) -> dict:
    """Record a triage result with existing Store methods only.

    Calls ``store.suppress`` for stop (reason ``opt_out``) and bounce (reason
    ``hard_bounce``), and ``store.log`` once for the classification and once
    per intended action. The audit detail holds the label, rules and actions,
    never the reply body. Nothing is sent and no job is queued.
    """
    label = result.get("label")
    if label not in LABELS:
        raise ValueError(f"unknown triage label: {label!r}")
    email = (lead_email or "").strip().lower()
    today = today or date.today()
    summary = {"lead_email": email, "label": label,
               "confidence": result.get("confidence"),
               "suppressed": False, "suppression_reason": None,
               "already_suppressed": bool(email) and store.is_suppressed(email),
               "recorded_actions": [], "owner_items": [], "audit_events": 0,
               "sent": False}

    def log(action: str, detail: dict) -> None:
        store.log(AUDIT_ACTOR, action, json.dumps({"lead_email": email, **detail},
                                                  sort_keys=True))
        summary["audit_events"] += 1

    log(f"reply_triage.classified.{label}",
        {"confidence": result.get("confidence"), "reasons": result.get("reasons", [])})

    for action in result.get("actions", []):
        kind = action.get("type")
        if kind == "suppress_email":
            if email:
                store.suppress(email, action["reason"])
                summary["suppressed"] = True
                summary["suppression_reason"] = action["reason"]
                log("reply_triage.suppressed", {"reason": action["reason"]})
            else:
                log("reply_triage.suppression_skipped_no_email", {"reason": action["reason"]})
            continue
        record = {"type": kind}
        if kind == "pause_sequence":
            record["until"] = (today + timedelta(days=action["days"])).isoformat()
        elif kind == "set_nurture_date":
            record["nurture_on"] = (today + timedelta(days=action["days"])).isoformat()
        elif kind in ("flag_for_owner", "create_item"):
            item = {k: v for k, v in action.items() if k != "type"}
            summary["owner_items"].append(item)
            record.update({k: v for k, v in item.items() if k != "suggested_reply"})
        log(f"reply_triage.{kind}", record)
        summary["recorded_actions"].append(record)
    return summary
