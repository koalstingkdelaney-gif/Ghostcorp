"""Cold-email outreach sequencer — a PLANNER, not a sender.

Plans a 3-touch email sequence for leads and renders each touch as a DRAFT
with status "awaiting_approval". It is pure, deterministic, and network-free:
every input (leads, touch history, replies, suppressions, the clock) is passed
in, and nothing is read from or written to the network, a mailbox, or the
database by this module.

What this module does NOT do:
- It does not send email, connect to any email provider, or open sockets.
- It does not mark anything "sent". Only a future, separately reviewed sender
  may do that, and only after `assert_sendable()` passes.
- It does not verify that an address exists (no SMTP probing). Email quality
  checks are syntax/heuristics only.
- It does not decide that it is lawful to email a given person. It enforces a
  CAN-SPAM-style footer (sender identity, physical postal address, opt-out,
  honest "business offer" label) and stop/suppression rules; the owner is
  still responsible for the law in their jurisdiction and for honoring
  opt-outs promptly in the real mailbox.
- It does not write suppressions. `suppressions_from_replies()` returns the
  addresses that SHOULD be suppressed; the caller records them in the store.

Sequence (business days, Saturday/Sunday never used as send dates):
  touch 1 — day 0   — the free web-presence scan email
  touch 2 — day +3  — short bump
  touch 3 — day +8  — break-up / closing the loop
Each later touch is spaced from the PREVIOUS touch's actual send date (3, then
5 business days), so a late touch 2 never squeezes touch 3.

A sequence stops permanently on any reply (including auto-replies — we are
conservative), bounce, opt-out/"stop", an owner-rejected draft, a lead marked
opted_out, or a suppression matching the lead's email, prospect_key, or whole
email domain.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, timedelta
from typing import Iterable
from zoneinfo import ZoneInfo

# --------------------------------------------------------------------------
# Sequence definition
# --------------------------------------------------------------------------

SEQUENCE = (
    {"touch_number": 1, "day_offset": 0, "kind": "scan"},
    {"touch_number": 2, "day_offset": 3, "kind": "bump"},
    {"touch_number": 3, "day_offset": 8, "kind": "breakup"},
)
MAX_TOUCH = SEQUENCE[-1]["touch_number"]

STATUS_AWAITING = "awaiting_approval"
STATUS_APPROVED = "approved"
STATUS_REJECTED = "rejected"
STATUS_SENT = "sent"  # only ever written by a future sender, never here

# Statuses in touch history meaning "a draft for this touch is still in flight".
_IN_FLIGHT = {STATUS_AWAITING, STATUS_APPROVED}

# Reply kinds. Every kind stops the sequence; these two also mean "suppress".
REPLY_KINDS = {"reply", "auto_reply", "bounce", "opt_out"}
_SUPPRESS_KINDS = {"bounce", "opt_out"}

OPT_OUT_LINE = "Reply \"stop\" and we won't email you again."

# Leads that came to us (e.g. the public website-audit form) are handled by
# app.inbound_pipeline and are never planned for a cold sequence.
INBOUND_LEAD_SOURCES = frozenset({"inbound_audit_request"})

ROLE_LOCAL_PARTS = frozenset({
    "info", "office", "admin", "contact", "hello", "sales", "support", "team",
    "frontdesk", "reception", "service", "help", "inquiries", "enquiries",
    "mail", "billing", "marketing", "webmaster", "careers", "jobs", "hr",
})
FREE_WEBMAIL_DOMAINS = frozenset({
    "gmail.com", "googlemail.com", "yahoo.com", "ymail.com", "aol.com",
    "hotmail.com", "outlook.com", "live.com", "msn.com", "icloud.com",
    "me.com", "mac.com", "comcast.net", "att.net", "sbcglobal.net",
    "verizon.net", "protonmail.com", "proton.me", "gmx.com", "mail.com",
})

_EMAIL_RE = re.compile(
    r"^[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*"
    r"@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}$"
)

# Audit findings that describe OUR crawler's problem, not the prospect's site.
# These are never quoted to a prospect.
_UNPITCHABLE_FINDING_MARKERS = (
    "refused by safety", "robots.txt", "audit skipped", "unreachable",
)

_PLACEHOLDER_MARKERS = (
    "tbd", "todo", "placeholder", "123 main st", "123 main street", "lorem",
    "example", "address here", "your address", "xxx", "n/a", "fixme",
    "changeme", "insert ",
)


class ComplianceError(ValueError):
    """Raised when a message cannot carry a compliant footer or subject."""


class NotSendable(Exception):
    """Raised by assert_sendable() when a draft must not be sent."""


class ApprovalError(ValueError):
    """Raised by record_approval() when a draft cannot be approved."""


# --------------------------------------------------------------------------
# Dates
# --------------------------------------------------------------------------

def _as_date(value) -> date:
    """Business-local date of a date/datetime/ISO string (see ``local_today``);
    ``None`` is refused here so a missing timestamp is never "today"."""
    if value is None or value == "":
        raise ValueError(f"not a date: {value!r}")
    return local_today(value)


# The owner works in Indiana (Eastern time); "today" for planning and the
# daily cap is that local calendar day, not the UTC day.
BUSINESS_TZ = "America/Indiana/Indianapolis"


def local_today(now=None, tz: str = BUSINESS_TZ) -> date:
    """The business-local calendar date for ``now``.

    - None: the current date in ``tz``;
    - an aware datetime or an ISO datetime string with an offset/Z: converted
      to ``tz`` first (03:00Z on the 29th is still the 28th in Indiana);
    - a naive datetime or a date-only string: taken as already local.
    Raises ValueError for anything else (callers turn that into a 422)."""
    zone = ZoneInfo(tz)
    if now is None:
        return datetime.now(zone).date()
    if isinstance(now, datetime):
        return now.astimezone(zone).date() if now.tzinfo else now.date()
    if isinstance(now, date):
        return now
    if isinstance(now, str) and now.strip():
        text = now.strip()
        if len(text) == 10:
            return date.fromisoformat(text)
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00").replace("z", "+00:00"))
        return local_today(parsed, tz)
    raise ValueError(f"not a date or datetime: {now!r}")


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    first = date(year, month, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))


def _last_weekday(year: int, month: int, weekday: int) -> date:
    nxt = date(year + (month == 12), month % 12 + 1, 1)
    last = nxt - timedelta(days=1)
    return last - timedelta(days=(last.weekday() - weekday) % 7)


def _observed(day: date) -> date:
    if day.weekday() == 5:
        return day - timedelta(days=1)
    if day.weekday() == 6:
        return day + timedelta(days=1)
    return day


def us_federal_holidays(year: int) -> set[date]:
    """US federal holidays (5 U.S.C. 6103) as OBSERVED, that fall in ``year``.

    A Saturday holiday is observed the Friday before and a Sunday holiday the
    Monday after, so 31 December is included when the next New Year's Day is
    a Saturday. Fixed rules only; a one-off closure must be passed separately."""
    mon, thu = 0, 3
    days = {
        _observed(date(year, 1, 1)),
        _nth_weekday(year, 1, mon, 3),     # Birthday of Martin Luther King, Jr.
        _nth_weekday(year, 2, mon, 3),     # Washington's Birthday
        _last_weekday(year, 5, mon),       # Memorial Day
        _observed(date(year, 6, 19)),      # Juneteenth
        _observed(date(year, 7, 4)),       # Independence Day
        _nth_weekday(year, 9, mon, 1),     # Labor Day
        _nth_weekday(year, 10, mon, 2),    # Columbus Day
        _observed(date(year, 11, 11)),     # Veterans Day
        _nth_weekday(year, 11, thu, 4),    # Thanksgiving Day
        _observed(date(year, 12, 25)),     # Christmas Day
        _observed(date(year + 1, 1, 1)),   # next New Year's, if observed on Dec 31
    }
    return {d for d in days if d.year == year}


def planning_holidays(today: date) -> set[date]:
    """Federal holidays for this year and next (follow-ups can cross a year)."""
    return us_federal_holidays(today.year) | us_federal_holidays(today.year + 1)


def is_business_day(day: date, holidays: Iterable[date] = ()) -> bool:
    return day.weekday() < 5 and day not in set(holidays)


def add_business_days(start: date, days: int, holidays: Iterable[date] = ()) -> date:
    """Return the date `days` business days after `start` (Sat/Sun skipped)."""
    hol = set(holidays)
    current = start
    remaining = days
    while remaining > 0:
        current += timedelta(days=1)
        if is_business_day(current, hol):
            remaining -= 1
    return current


# --------------------------------------------------------------------------
# Email quality
# --------------------------------------------------------------------------

def _domain_of(email: str) -> str:
    return email.rsplit("@", 1)[-1].lower() if "@" in email else ""


def email_quality(email: str, known_bounces: Iterable[str] = ()) -> dict:
    """Heuristic checks only — this does NOT verify the mailbox exists.

    Returns {"email", "blocked": bool, "flags": [...]}. Flags:
      malformed     — blocked
      known_bounce  — blocked (address is in the provided known-bounce set)
      role_inbox    — allowed, flagged (info@, office@ ...)
      free_webmail  — allowed, flagged (gmail/yahoo/aol ...)
    """
    normalized = (email or "").strip().lower()
    flags: list[str] = []
    if not normalized or not _EMAIL_RE.match(normalized) or ".." in normalized:
        return {"email": normalized, "blocked": True, "flags": ["malformed"]}
    bounces = {(b or "").strip().lower() for b in known_bounces}
    if normalized in bounces:
        flags.append("known_bounce")
    local, domain = normalized.rsplit("@", 1)
    if local.split("+", 1)[0] in ROLE_LOCAL_PARTS:
        flags.append("role_inbox")
    if domain in FREE_WEBMAIL_DOMAINS:
        flags.append("free_webmail")
    return {"email": normalized, "blocked": "known_bounce" in flags, "flags": flags}


# --------------------------------------------------------------------------
# Compliance footer
# --------------------------------------------------------------------------

def _looks_placeholder(text: str) -> bool:
    lowered = re.sub(r"\s+", " ", (text or "").strip().lower())
    if not lowered:
        return True
    return any(marker in lowered for marker in _PLACEHOLDER_MARKERS)


def validate_sender(sender: dict | None) -> dict:
    """Return a normalized sender or raise ComplianceError.

    Requires business_name and a physical postal_address (street address or
    PO box/private mailbox). The address check is a sanity check, not a
    verification that the address is real or registered.
    """
    if not isinstance(sender, dict):
        raise ComplianceError("sender details are required (business_name, postal_address)")
    name = (sender.get("business_name") or "").strip()
    address = (sender.get("postal_address") or "").strip()
    if not name or _looks_placeholder(name):
        raise ComplianceError("sender business_name is missing or a placeholder")
    for label, value in (("business_name", name), ("from_name", sender.get("from_name") or "")):
        if _header_problem(str(value), label):
            raise ComplianceError(f"sender {label} contains a line break or control character")
    if not address or _looks_placeholder(address):
        raise ComplianceError("sender postal_address is missing or a placeholder")
    if len(address) < 12 or not re.search(r"\d", address) or not re.search(r"[A-Za-z]{2,}", address):
        raise ComplianceError(
            "sender postal_address does not look like a physical postal address "
            "(needs a street number or PO box and a city/state)"
        )
    return {
        "business_name": name,
        "postal_address": address,
        "from_name": (sender.get("from_name") or "").strip() or name,
        "website": (sender.get("website") or "").strip(),
    }


def compliance_footer(sender: dict) -> str:
    """Footer appended to every touch. Raises ComplianceError if incomplete."""
    s = validate_sender(sender)
    lines = [
        "--",
        s["business_name"],
        s["postal_address"],
        f"This is a business offer from {s['business_name']}. "
        "You're receiving it because your business contact details are publicly listed.",
        OPT_OUT_LINE,
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------

def _lead_findings(lead: dict, limit: int = 3) -> list[str]:
    audit = lead.get("audit")
    if isinstance(audit, str):
        try:
            audit = json.loads(audit) if audit.strip() else {}
        except ValueError:
            audit = {}
    if not isinstance(audit, dict):
        return []
    out = []
    for item in audit.get("findings") or []:
        text = str(item).strip()
        if not text or any(m in text.lower() for m in _UNPITCHABLE_FINDING_MARKERS):
            continue
        out.append(text)
        if len(out) >= limit:
            break
    return out


_DECEPTIVE_PREFIX = re.compile(r"^\s*(re|fw|fwd)\s*:", re.IGNORECASE)
# CR/LF (header injection) and other control characters never belong in a
# subject line; a lead name carrying them is refused rather than cleaned.
_HEADER_UNSAFE = re.compile(r"[\x00-\x1f\x7f\u2028\u2029\x85]")


def _header_problem(value: str, what: str) -> str:
    return f"{what} contains a line break or control character" if _HEADER_UNSAFE.search(value or "") else ""


def render_touch(lead: dict, touch_number: int, sender: dict) -> dict:
    """Build {"subject", "body", "footer"} for one touch. Always appends the
    compliance footer; raises ComplianceError if the sender is incomplete.
    Findings are quoted only if the lead has a real audit; otherwise the copy
    offers a scan rather than claiming one was done."""
    if touch_number not in {t["touch_number"] for t in SEQUENCE}:
        raise ValueError(f"unknown touch_number {touch_number}")
    s = validate_sender(sender)
    footer = compliance_footer(s)
    name = (lead.get("name") or "").strip() or "your business"
    city = (lead.get("city") or "").strip()
    where = f" in {city}" if city else ""
    findings = _lead_findings(lead)
    sign = s["from_name"]

    if touch_number == 1:
        subject = f"Free web-presence scan for {name}"
        if findings:
            bullet_list = "\n".join(f"- {f}" for f in findings)
            body = (
                f"Hi {name} team,\n\n"
                f"I ran a free automated check of {name}'s public website and noticed:\n\n"
                f"{bullet_list}\n\n"
                "Each of these can cost you enquiries from people searching on their phones. "
                "If it's useful, I can send the full scan with plain-English fixes — "
                "no cost, no obligation. Just reply \"yes\".\n\n"
                f"{sign}"
            )
        else:
            body = (
                f"Hi {name} team,\n\n"
                f"I put together free web-presence scans for local businesses{where} — "
                "a short report on how your site and listings look to someone searching "
                "on their phone, with plain-English fixes.\n\n"
                f"Would you like one for {name}? No cost, no obligation. Just reply \"yes\".\n\n"
                f"{sign}"
            )
    elif touch_number == 2:
        subject = f"Following up: web-presence scan for {name}"
        body = (
            f"Hi {name} team,\n\n"
            "Quick follow-up on my note about a free web-presence scan. "
            "Happy to send it over if you'd like it — just reply \"yes\".\n\n"
            f"{sign}"
        )
    else:
        subject = f"Closing the loop on {name}'s scan"
        body = (
            f"Hi {name} team,\n\n"
            "I haven't heard back, so I'll assume now isn't the right time and "
            "this is my last email about it. If you ever want the free scan, "
            "just reply and I'll send it.\n\n"
            f"{sign}"
        )

    if _DECEPTIVE_PREFIX.match(subject):
        raise ComplianceError("subject must not imply a prior thread (Re:/Fwd:)")
    problem = _header_problem(subject, "subject")
    if problem:
        raise ComplianceError(problem)
    return {"subject": subject, "body": f"{body}\n\n{footer}", "footer": footer}


# --------------------------------------------------------------------------
# Suppressions and stop rules
# --------------------------------------------------------------------------

def _normalize_suppressions(suppressions) -> dict:
    """Accept either a dict {"emails", "prospect_keys", "domains"} of iterables
    or a list of {"kind": "email"|"prospect"|"domain", "value": ...}."""
    out = {"emails": set(), "prospect_keys": set(), "domains": set()}
    if not suppressions:
        return out
    if isinstance(suppressions, dict):
        out["emails"] = {(e or "").strip().lower() for e in suppressions.get("emails", ()) if e}
        out["prospect_keys"] = {(k or "").strip() for k in suppressions.get("prospect_keys", ()) if k}
        out["domains"] = {(d or "").strip().lower().lstrip("@") for d in suppressions.get("domains", ()) if d}
        return out
    for row in suppressions:
        kind = (row.get("kind") or "").strip().lower()
        value = (row.get("value") or "").strip()
        if not value:
            continue
        if kind == "email":
            out["emails"].add(value.lower())
        elif kind in {"prospect", "prospect_key"}:
            out["prospect_keys"].add(value)
        elif kind == "domain":
            out["domains"].add(value.lower().lstrip("@"))
        else:
            raise ValueError(f"unknown suppression kind {kind!r}")
    return out


def suppressions_from_store(store, leads: Iterable[dict]) -> dict:
    """Build a suppressions dict for these leads (or drafts) from the store.
    Read-only. Uses the store's bulk ``suppressed_emails`` /
    ``suppressed_prospect_keys`` when it has them (one query per chunk, not
    two per lead), else ``is_suppressed`` / ``is_prospect_suppressed``. The
    store has no domain suppression table yet, so domain suppressions must be
    passed separately."""
    leads = list(leads or ())
    if hasattr(store, "suppressed_emails") and hasattr(store, "suppressed_prospect_keys"):
        emails = store.suppressed_emails((ld.get("email") or "").strip().lower() for ld in leads)
        keys = store.suppressed_prospect_keys((ld.get("prospect_key") or "").strip() for ld in leads)
        return {"emails": set(emails), "prospect_keys": set(keys), "domains": set()}
    emails, keys = set(), set()
    for lead in leads:
        email = (lead.get("email") or "").strip().lower()
        key = (lead.get("prospect_key") or "").strip()
        if email and store.is_suppressed(email):
            emails.add(email)
        if key and store.is_prospect_suppressed(key):
            keys.add(key)
    return {"emails": emails, "prospect_keys": keys, "domains": set()}


def suppressions_from_replies(replies: Iterable[dict]) -> list[dict]:
    """Return [{"email", "reason"}] that the caller SHOULD add to the store's
    suppression list (bounces and opt-outs). This function writes nothing."""
    out, seen = [], set()
    for r in replies or ():
        kind = (r.get("kind") or "").lower()
        email = (r.get("email") or "").strip().lower()
        if kind in _SUPPRESS_KINDS and email and email not in seen:
            seen.add(email)
            out.append({"email": email, "reason": "bounce" if kind == "bounce" else "explicit opt-out"})
    return out


def classify_reply_text(text: str) -> str:
    """Rough classifier for an inbound reply body: 'opt_out' if it asks to stop,
    else 'reply'. Conservative: anything stop-like counts as an opt-out."""
    lowered = (text or "").strip().lower()
    first = lowered.splitlines()[0] if lowered else ""
    bare = re.sub(r"^\W+|\W+$", "", lowered)  # "No.", "no!", " STOP " -> "no", "stop"
    if re.search(r"\b(stop|unsubscribe|remove me|remove us|do not (email|contact)|"
                 r"don't (email|contact)|take me off|opt out|opt-out)\b", first) \
            or bare in {"stop", "no", "no thanks", "no thank you"}:
        return "opt_out"
    return "reply"


def _key_for(lead: dict) -> str:
    return str(lead.get("id", lead.get("lead_id", "")))


def sequence_state(lead: dict, touches: Iterable[dict], replies: Iterable[dict],
                   suppressions, known_bounces: Iterable[str] = ()) -> dict:
    """Explain where one lead stands: {"stopped": bool, "reason": str,
    "last_sent": {...}|None, "in_flight": {...}|None}."""
    sup = _normalize_suppressions(suppressions)
    lead_id = _key_for(lead)
    email = (lead.get("email") or "").strip().lower()
    key = (lead.get("prospect_key") or "").strip()

    def stopped(reason):
        return {"stopped": True, "reason": reason, "last_sent": None, "in_flight": None}

    if (lead.get("contact_permission") or "") == "opted_out":
        return stopped("lead opted out")
    if not email:
        return stopped("no email address")
    quality = email_quality(email, known_bounces)
    if quality["blocked"]:
        return stopped("email blocked: " + ",".join(quality["flags"]))
    if email in sup["emails"]:
        return stopped("email suppressed")
    if key and key in sup["prospect_keys"]:
        return stopped("prospect suppressed")
    if _domain_of(email) in sup["domains"]:
        return stopped("domain suppressed")
    for r in replies or ():
        r_lead = str(r.get("lead_id", ""))
        r_email = (r.get("email") or "").strip().lower()
        if (r_lead and r_lead == lead_id) or (r_email and r_email == email):
            kind = (r.get("kind") or "reply").lower()
            return stopped(f"stopped on {kind}")

    mine = [t for t in touches or () if str(t.get("lead_id", "")) == lead_id]
    if any(t.get("status") == STATUS_REJECTED for t in mine):
        return stopped("owner rejected a draft")
    sent = sorted((t for t in mine if t.get("status") == STATUS_SENT),
                  key=lambda t: int(t["touch_number"]))
    in_flight = next((t for t in mine if t.get("status") in _IN_FLIGHT), None)
    last = sent[-1] if sent else None
    if last and int(last["touch_number"]) >= MAX_TOUCH:
        return {"stopped": True, "reason": "sequence complete", "last_sent": last, "in_flight": None}
    return {"stopped": False, "reason": "", "last_sent": last, "in_flight": in_flight}


# --------------------------------------------------------------------------
# Planner
# --------------------------------------------------------------------------

def _offset(touch_number: int) -> int:
    return next(t["day_offset"] for t in SEQUENCE if t["touch_number"] == touch_number)


def _domain_cap_key(email: str) -> str:
    """Per-domain cap key. Free webmail is keyed per address, otherwise one
    gmail.com lead per day would block every other gmail.com business."""
    domain = _domain_of(email)
    return email if domain in FREE_WEBMAIL_DOMAINS else domain


def plan_due_touches(leads, touches, replies, suppressions, now, daily_cap: int = 25, *,
                     sender: dict | None = None, known_bounces: Iterable[str] = (),
                     holidays: Iterable[date] = ()) -> list[dict]:
    """Return today's due touches as DRAFTS (status "awaiting_approval").

    - leads: dicts with id, email, name, prospect_key, optional city/score/audit
    - touches: history dicts {lead_id, touch_number, status, sent_at}
    - replies: {lead_id and/or email, kind in reply|auto_reply|bounce|opt_out}
    - suppressions: dict or list form (see _normalize_suppressions)
    - now: date/datetime/ISO string, read as the business-local (Indiana)
      date; nothing is due on a Sat/Sun or a date in ``holidays``
    - daily_cap: max drafts in this batch; at most 1 per domain per day,
      counting touches already sent today and drafts already in flight
    - sender: if given, each draft is rendered with the compliance footer
      (ComplianceError raised before planning anything if it is incomplete);
      if None, drafts carry no subject/body and cannot pass assert_sendable.
    Follow-ups (touch 3, then 2) are prioritized over new touch 1s, then by
    score (desc) and lead id. Nothing is sent and nothing is persisted.
    """
    today = _as_date(now)
    hol = set(holidays)
    if sender is not None:
        validate_sender(sender)  # fail closed for the whole batch
    if daily_cap <= 0 or not is_business_day(today, hol):
        return []
    sup = _normalize_suppressions(suppressions)
    touches = list(touches or ())
    replies = list(replies or ())
    bounces = set(known_bounces)

    # Domains already used today (sent today, or a draft already in flight).
    leads = list(leads or ())
    lead_email = {_key_for(ld): (ld.get("email") or "").strip().lower() for ld in leads}
    used_domains: set[str] = set()
    for t in touches:
        email = lead_email.get(str(t.get("lead_id", "")), "")
        if not email:
            continue
        if t.get("status") in _IN_FLIGHT or (
            t.get("status") == STATUS_SENT and t.get("sent_at") and _as_date(t["sent_at"]) == today
        ):
            used_domains.add(_domain_cap_key(email))

    candidates = []
    for lead in leads:
        if (lead.get("source") or "").strip() in INBOUND_LEAD_SOURCES:
            continue  # warm inbound lead: never cold-sequenced
        state = sequence_state(lead, touches, replies, sup, bounces)
        if state["stopped"] or state["in_flight"]:
            continue
        last = state["last_sent"]
        if last is None:
            next_touch = 1
        else:
            next_touch = int(last["touch_number"]) + 1
            if not last.get("sent_at"):
                continue  # history is incomplete; do not guess
            gap = _offset(next_touch) - _offset(int(last["touch_number"]))
            due_on = add_business_days(_as_date(last["sent_at"]), gap, hol)
            if today < due_on:
                continue
        candidates.append((lead, next_touch))

    candidates.sort(key=lambda c: (-c[1], -int(c[0].get("score") or 0), _key_for(c[0])))

    drafts = []
    for lead, touch_number in candidates:
        if len(drafts) >= daily_cap:
            break
        email = lead["email"].strip().lower()
        cap_key = _domain_cap_key(email)
        if cap_key in used_domains:
            continue
        rendered = None
        if sender is not None:
            try:
                rendered = render_touch(lead, touch_number, sender)
            except ComplianceError:
                continue  # e.g. a line break in the lead's name; never drafted
        used_domains.add(cap_key)
        draft = {
            "lead_id": lead.get("id", lead.get("lead_id")),
            "email": email,
            "prospect_key": (lead.get("prospect_key") or "").strip(),
            "touch_number": touch_number,
            "planned_for": today.isoformat(),
            "status": STATUS_AWAITING,
            "quality_flags": email_quality(email, bounces)["flags"],
            "subject": None,
            "body": None,
            "footer": None,
        }
        if rendered is not None:
            draft.update(rendered)
        drafts.append(draft)
    return drafts


# --------------------------------------------------------------------------
# Approval and the send guard
# --------------------------------------------------------------------------

def _content_hash(draft: dict) -> str:
    raw = "\x1f".join([str(draft.get("email") or ""), str(draft.get("subject") or ""),
                       str(draft.get("body") or "")])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _footer_problem(draft: dict) -> str:
    footer = draft.get("footer") or ""
    body = draft.get("body") or ""
    if not footer:
        return "no compliance footer"
    if trailing_footer(body).strip() != footer.strip():
        return "compliance footer is not the last block of the body"
    if OPT_OUT_LINE not in footer:
        return "footer has no opt-out line"
    if "business offer" not in footer:
        return "footer does not identify the message as a business offer"
    return ""


_FOOTER_SEPARATOR = "\n\n--\n"


def trailing_footer(body: str) -> str:
    """The footer block ``render_touch`` appends: everything after the last
    blank line followed by ``--``. Empty if the body has none."""
    body = body or ""
    cut = body.rfind(_FOOTER_SEPARATOR)
    return body[cut + 2:] if cut >= 0 else ""


def postal_address_problem(body: str, postal_address: str | None) -> str:
    """With a configured sender postal address, the body's own trailing footer
    must carry it as a line. ``None`` means "no address to check against";
    an empty string means the address is not configured, which fails closed."""
    if postal_address is None:
        return ""
    wanted = (postal_address or "").strip()
    if not wanted:
        return "sender postal address is not configured (GHOSTCORP_SENDER_POSTAL_ADDRESS)"
    lines = {line.strip() for line in trailing_footer(body).splitlines()}
    if wanted not in lines:
        return "footer does not carry the configured sender postal address"
    return ""


def record_approval(draft: dict, approved_by: str, now=None, *,
                    postal_address: str | None = None) -> dict:
    """Return a NEW draft dict marked approved by a named person. The content
    hash is pinned so any later edit to email/subject/body voids the approval.
    With ``postal_address``, the body's footer must carry that address."""
    who = (approved_by or "").strip()
    if not who:
        raise ApprovalError("approved_by is required")
    if draft.get("status") != STATUS_AWAITING:
        raise ApprovalError(f"only an awaiting_approval draft can be approved (status={draft.get('status')!r})")
    problem = _footer_problem(draft) or ("" if draft.get("subject") else "no subject") \
        or _header_problem(str(draft.get("subject")), "subject") \
        or postal_address_problem(draft.get("body") or "", postal_address)
    if problem:
        raise ApprovalError(f"draft is not compliant: {problem}")
    approved = dict(draft)
    approved["status"] = STATUS_APPROVED
    approved["approved_by"] = who
    approved["approved_at"] = None if now is None else (
        now if isinstance(now, str) else now.isoformat())
    approved["approval_hash"] = _content_hash(draft)
    return approved


def assert_sendable(draft: dict, suppressions=None, known_bounces: Iterable[str] = (), *,
                    postal_address: str | None = None) -> None:
    """Raise NotSendable unless the draft is approved, unchanged since
    approval, carries the compliance footer (with ``postal_address`` in it,
    when given), has a non-deceptive subject, and (if suppressions are given)
    is not suppressed at send time."""
    if draft.get("status") != STATUS_APPROVED:
        raise NotSendable(f"draft is not approved (status={draft.get('status')!r})")
    if not (draft.get("approved_by") or "").strip():
        raise NotSendable("draft has no approver")
    if draft.get("approval_hash") != _content_hash(draft):
        raise NotSendable("draft changed after approval; it must be re-approved")
    problem = _footer_problem(draft) or postal_address_problem(draft.get("body") or "",
                                                               postal_address)
    if problem:
        raise NotSendable(problem)
    subject = draft.get("subject") or ""
    if not subject.strip():
        raise NotSendable("draft has no subject")
    problem = _header_problem(subject, "subject") or _header_problem(
        str(draft.get("email") or ""), "recipient")
    if problem:
        raise NotSendable(problem)
    if int(draft.get("touch_number") or 0) == 1 and _DECEPTIVE_PREFIX.match(subject):
        raise NotSendable("first touch subject must not start with Re:/Fwd:")
    quality = email_quality(draft.get("email") or "", known_bounces)
    if quality["blocked"]:
        raise NotSendable("recipient blocked: " + ",".join(quality["flags"]))
    if suppressions is not None:
        sup = _normalize_suppressions(suppressions)
        email = quality["email"]
        if email in sup["emails"] or _domain_of(email) in sup["domains"] or \
                (draft.get("prospect_key") or "") in sup["prospect_keys"]:
            raise NotSendable("recipient is suppressed")
