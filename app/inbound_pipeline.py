"""Inbound (warm, opted-in) website-audit leads: speed-to-lead drafts and deals.

People who fill in the public website-audit form asked to be contacted, so they
are the warmest leads the business has. This module helps the owner answer
them fast without ever sending anything itself.

What this module does:
- ``speed_to_lead`` builds a same-day reply DRAFT for one audit request: thanks
  them, quotes up to three audit findings (or says the audit is in progress),
  offers a 15-minute walkthrough via an allowlisted booking link, quotes the
  rate card for the package they picked, and signs as the sender. It always
  ends with the business name, postal address and an opt-out line, even though
  a reply to their own request is transactional. Status is
  ``awaiting_owner_approval``; nothing is sent.
- ``promote_to_deal`` finds or creates the lead in the agency store (marked
  ``source=inbound_audit_request``) and opens a deal at stage ``replied``. It
  never starts a cold outreach sequence, and it stops any cold sequence the
  lead already had (reason ``inbound_promoted``), cancelling its unsent
  touches. The cold planner skips inbound leads
  (``outreach_sequencer.INBOUND_LEAD_SOURCES``) and any lead with an open deal
  (``StoreApprovalQueue.blocked_lead_ids``).
- Both promotion and the reply-draft route refuse an address that is
  suppressed (address or prospect suppression, or a lead marked opted_out),
  whether or not the lead already exists.
- ``business_seconds_between`` / ``inbound_queue`` compute request age in
  business hours (Mon-Fri 09:00-17:00 America/Indiana/Indianapolis, US federal
  holidays excluded) and flag requests older than one business hour.
- ``InboundLedger`` records, in local SQLite next to the service workflow,
  which requests were promoted (for idempotency) and the latest reply draft.

What this module does NOT do:
- No email, no Gmail draft, no network, no payment, no sequence start.
- It invents no price: the only price it can quote is
  ``app.proposals.PACKAGES`` for the package the requester picked.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from app import deal_pipeline
from app import outreach_sequencer as seq
from app.proposals import PACKAGES

INBOUND_SOURCE = "inbound_audit_request"  # listed in seq.INBOUND_LEAD_SOURCES
PROMOTED_STOP_REASON = "inbound_promoted"  # stop_reason of a cold sequence ended by promotion

BUSINESS_TZ = seq.BUSINESS_TZ
BUSINESS_OPEN_HOUR = 9
BUSINESS_CLOSE_HOUR = 17
OVERDUE_BUSINESS_SECONDS = 3600  # one business hour

TERMINAL_REQUEST_STATUSES = frozenset({"CUSTOMER_DECLINED", "DELIVERED"})
MAX_FINDINGS = 3
MAX_FROM_NAME = 80

# Package rules (documented in docs/INBOUND-PIPELINE.md):
# findings about the site's foundations point to a rebuild (AI Website);
# a site whose only gap is "no call to action" points to AI Front Desk.
_FOUNDATION_MARKERS = (
    "not on https", "returns http", "viewport", "<title>", "meta description",
    "<h1>", "very heavy", "slow homepage",
)
_ENQUIRY_MARKERS = ("call to action",)
_DEAL_PACKAGES = (deal_pipeline.WEBSITE, deal_pipeline.FRONT_DESK)

_HEADER_UNSAFE = re.compile(r"[\x00-\x1f\x7f\u2028\u2029\x85]")
_DECEPTIVE_PREFIX = re.compile(r"^\s*(re|fw|fwd)\s*:", re.IGNORECASE)
_EMAIL_RE = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
_FOOTER_SEPARATOR = "\n\n--\n"


# Serializes "find or open the lead's deal" on this host (promotion and
# POST /api/deals), so two requests cannot both see no open deal and both
# create one. Across hosts, migration 20261226220000's partial unique index
# (and the same index in SQLite) is what holds.
OPEN_DEAL_LOCK = threading.Lock()


class InboundError(ValueError):
    """A request, sender, booking link or header this module refuses."""


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def _clean_header(value, what: str, max_len: int = 300) -> str:
    text = "" if value is None else str(value)
    if _HEADER_UNSAFE.search(text):
        raise InboundError(f"{what} contains a line break or control character")
    text = text.strip()
    if not text:
        raise InboundError(f"{what} is required")
    if len(text) > max_len:
        raise InboundError(f"{what} is longer than {max_len} characters")
    return text


def usable_findings(audit, limit: int = MAX_FINDINGS) -> list[str]:
    """Up to ``limit`` findings about the requester's site. Findings that
    describe our crawler's own trouble (refused, robots.txt, unreachable)
    are never quoted."""
    if isinstance(audit, str):
        try:
            audit = json.loads(audit) if audit.strip() else {}
        except ValueError:
            audit = {}
    if not isinstance(audit, dict):
        return []
    out = []
    for item in audit.get("findings") or []:
        text = " ".join(str(item).split())
        if not text or any(m in text.lower() for m in seq._UNPITCHABLE_FINDING_MARKERS):
            continue
        out.append(text[:300])
        if len(out) >= limit:
            break
    return out


def rate_card_line(package: str) -> str:
    """The published price for ``package``, or '' when it is not on the card."""
    pkg = PACKAGES.get(package)
    if not pkg:
        return ""
    line = f"${pkg['upfront_usd']} one-time"
    if pkg["monthly_usd"]:
        line += f" + ${pkg['monthly_usd']}/month"
    if pkg["optional_care_monthly_usd"]:
        line += f" (optional care plan ${pkg['optional_care_monthly_usd']}/month)"
    return f"For reference, the {package} package is {line}. No other charges."


def inbound_footer(sender: dict) -> str:
    """Footer for a reply to someone's own request: who we are, where we are,
    why they got it, and how to stop further email."""
    s = seq.validate_sender(sender)
    return "\n".join([
        "--",
        s["business_name"],
        s["postal_address"],
        f"You're receiving this because you requested a website audit from {s['business_name']}.",
        seq.OPT_OUT_LINE,
    ])


def _content_hash(to: str, subject: str, body: str) -> str:
    return hashlib.sha256("\x1f".join([to, subject, body]).encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------
# Speed-to-lead draft
# --------------------------------------------------------------------------

def speed_to_lead(request_row: dict, audit: dict | None, sender: dict,
                  booking_url: str) -> dict:
    """Same-day reply DRAFT for one inbound audit request (never sent here)."""
    if not isinstance(request_row, dict):
        raise InboundError("request_row must be a dict")
    try:
        s = seq.validate_sender(sender)
    except seq.ComplianceError as exc:
        raise InboundError(str(exc)) from exc
    sender_business = _clean_header(s["business_name"], "sender business_name", 200)
    from_name = _clean_header(s["from_name"], "sender from_name", MAX_FROM_NAME)
    if "{" in from_name or "}" in from_name:
        raise InboundError("sender from_name must not contain braces")
    to = _clean_header(request_row.get("contact_email"), "contact_email", 254).lower()
    if not _EMAIL_RE.fullmatch(to):
        raise InboundError("contact_email is not a valid address")
    business = _clean_header(request_row.get("business_name"), "business_name", 100)
    website = _clean_header(request_row.get("website_url"), "website_url", 2048)
    try:
        url = deal_pipeline.validate_booking_url(booking_url)
    except deal_pipeline.DealError as exc:
        raise InboundError(str(exc)) from exc

    subject = f"Your website audit request for {business}"
    if _DECEPTIVE_PREFIX.match(subject):
        raise InboundError("subject must not imply a prior thread (Re:/Fwd:)")
    subject = _clean_header(subject, "subject")

    if audit is None:
        audit = request_row.get("audit")
    findings = usable_findings(audit)
    package = (request_row.get("package") or "").strip()
    price = rate_card_line(package)

    lines = [f"Hi {business} team,", "",
             f"Thanks for requesting a website audit for {business} ({website}). "
             "I wanted to get back to you the same day."]
    if findings:
        lines += ["", f"Here are the first {len(findings)} things the audit found:"]
        lines += [f"- {f}" for f in findings]
    else:
        lines += ["", "Your audit is in progress, and I'll send the findings as soon as it's done."]
    lines += ["", "If it helps, I can walk you through the results in a 15-minute call. "
              f"Pick any time that suits you here: {url}"]
    if price:
        lines += ["", price + " We confirm scope with you before any work or payment, "
                  "and please never send card details by email."]
    lines += ["", "Thanks,", from_name]
    footer = inbound_footer(s)
    body = "\n".join(lines) + "\n\n" + footer
    if seq.trailing_footer(body).strip() != footer.strip():
        raise InboundError("footer is not the last block of the draft")

    return {
        "request_id": request_row.get("id"),
        "to": to,
        "from_name": from_name,
        "sender_business_name": sender_business,
        "subject": subject,
        "body": body,
        "footer": footer,
        "booking_url": url,
        "findings": findings,
        "audit_status": "findings_included" if findings else "in_progress",
        "rate_card_quoted": package if price else "",
        "message_class": "transactional_reply_to_request",
        "content_hash": _content_hash(to, subject, body),
        "status": "awaiting_owner_approval",
        "requires_owner_approval": True,
        "sends_anything": False,
    }


# --------------------------------------------------------------------------
# Promotion to a deal
# --------------------------------------------------------------------------

def choose_package(audit, requested: str = "") -> tuple[str, str]:
    """(package, reason) for an inbound deal; see the module-level rules."""
    findings = [f.lower() for f in usable_findings(audit, limit=50)]
    foundation = [f for f in findings if any(m in f for m in _FOUNDATION_MARKERS)]
    enquiry = [f for f in findings if any(m in f for m in _ENQUIRY_MARKERS)]
    if len(foundation) >= 2:
        return deal_pipeline.WEBSITE, f"{len(foundation)} site-foundation findings"
    if enquiry:
        return deal_pipeline.FRONT_DESK, "site has no visible call to action"
    if foundation:
        return deal_pipeline.WEBSITE, "1 site-foundation finding"
    if requested in _DEAL_PACKAGES:
        return requested, "no usable findings; kept the package the requester picked"
    return deal_pipeline.WEBSITE, "no usable findings; default package"


def consent_recorded(request_row: dict) -> bool:
    """True only when the service workflow recorded the form's consent box."""
    if request_row.get("consent_recorded") in (1, True):
        return True
    return request_row.get("contact_permission") == "recorded"


def suppression_problem(agency_store, email: str, lead: dict | None = None) -> str:
    """Why this address must not be contacted, or '' when nothing suppresses it.

    Checks the address suppression list, the existing lead's prospect-key
    suppression and a lead marked ``contact_permission=opted_out``. ``lead``
    defaults to the agency store's lead with this email."""
    address = (email or "").strip().lower()
    if address and agency_store.is_suppressed(address):
        return "this address is suppressed (opt-out or bounce)"
    if lead is None and address:
        lead = agency_store.lead_by_email(address)
    lead = lead or {}
    key = (lead.get("prospect_key") or "").strip()
    if key and agency_store.is_prospect_suppressed(key):
        return "this lead's prospect is suppressed (opt-out or bounce)"
    if (lead.get("contact_permission") or "") == "opted_out":
        return "this lead opted out"
    return ""


def assert_not_suppressed(agency_store, email: str, lead: dict | None = None) -> None:
    """Raise ``InboundError`` when ``suppression_problem`` finds anything."""
    problem = suppression_problem(agency_store, email, lead)
    if problem:
        raise InboundError(f"{problem}; review manually before any contact")


def promote_to_deal(revenue_store, agency_store, request_row: dict, *,
                    ledger: "InboundLedger | None" = None) -> dict:
    """Find/create the inbound lead and open a deal at ``replied``.

    Idempotent: a request already promoted (ledger) or a lead that already has
    an open deal returns that deal with ``created=False``. Never starts a
    sequence, so no cold touch is ever planned for this lead.
    """
    if not isinstance(request_row, dict) or not request_row.get("id"):
        raise InboundError("request_row with an id is required")
    request_id = int(request_row["id"])
    email = _clean_header(request_row.get("contact_email"), "contact_email", 254).lower()
    business = _clean_header(request_row.get("business_name"), "business_name", 100)
    notes: list[str] = []
    # Checked first, for new AND existing leads (and already-promoted
    # requests): an opt-out or bounce recorded at any time wins.
    lead = agency_store.lead_by_email(email)
    assert_not_suppressed(agency_store, email, lead)

    if ledger is not None:
        done = ledger.promotion(request_id)
        if done:
            deal = revenue_store.deal(done["deal_id"])
            stopped = revenue_store.stop_active_sequence_for_lead(int(done["lead_id"]),
                                                                  PROMOTED_STOP_REASON)
            return {"request_id": request_id, "lead_id": done["lead_id"], "deal": deal,
                    "created": False, "lead_created": False,
                    "contact_permission": done["contact_permission"],
                    "package_reason": done["package_reason"],
                    "notes": ["request was already promoted"], "sequence_started": False,
                    "sequence_stopped": stopped}

    permission = "explicit_opt_in" if consent_recorded(request_row) else "not_recorded"
    if permission == "not_recorded":
        notes.append("the form's consent was not recorded for this request; "
                     "lead kept contact_permission=not_recorded")

    lead_created = False
    if lead is None:
        outcome = agency_store.add_lead({
            "name": business, "email": email,
            "source": INBOUND_SOURCE, "source_url": request_row.get("website_url") or "",
            "contact_url": request_row.get("website_url") or "",
            "service": request_row.get("package") or "",
            "prospect_key": f"inbound:{request_id}",
            "contact_permission": permission, "status": "inbound",
        })
        if outcome == "suppressed":
            raise InboundError("this address or prospect is suppressed (opt-out or bounce); "
                               "review manually before any contact")
        if outcome not in ("added", "duplicate"):
            raise InboundError(f"could not create the lead ({outcome})")
        lead = agency_store.lead_by_email(email)
        if lead is None:
            raise InboundError("lead could not be found after creating it")
        lead_created = outcome == "added"
    else:
        notes.append("an existing lead has this email; its source and contact_permission "
                     f"were left as they are ({lead.get('source') or 'unknown'}, "
                     f"{lead.get('contact_permission') or 'not_recorded'})")
        permission = lead.get("contact_permission") or "not_recorded"
    lead_id = int(lead["id"])

    package, reason = choose_package(request_row.get("audit"), request_row.get("package") or "")
    existing = revenue_store.open_deal_for_lead(lead_id)
    if existing:
        deal, created = existing, False
        notes.append("lead already had an open deal; it was not changed")
    else:
        pkg = PACKAGES[package]
        deal_id = revenue_store.upsert_deal(lead_id, "replied", package,
                                            pkg["upfront_usd"], pkg["monthly_usd"])
        deal, created = revenue_store.deal(deal_id), True
    # The lead is warm now: stop any cold sequence still running for it, which
    # cancels its unsent (draft / awaiting / approved) cold touches.
    stopped = revenue_store.stop_active_sequence_for_lead(lead_id, PROMOTED_STOP_REASON)
    if stopped is not None:
        notes.append(f"stopped the lead's active cold sequence #{stopped}; "
                     "its unsent cold touches were cancelled")
    if ledger is not None:
        ledger.record_promotion(request_id, lead_id, int(deal["id"]), permission, reason)
    try:
        agency_store.log("inbound_pipeline", "inbound_promoted",
                         f"request_id={request_id}; lead_id={lead_id}; deal_id={deal['id']}")
    except Exception:  # an audit-log failure must not undo the promotion
        notes.append("audit log write failed")
    return {"request_id": request_id, "lead_id": lead_id, "deal": deal, "created": created,
            "lead_created": lead_created, "contact_permission": permission,
            "package_reason": reason, "notes": notes, "sequence_started": False,
            "sequence_stopped": stopped}


# --------------------------------------------------------------------------
# Business-hour age
# --------------------------------------------------------------------------

def _aware(moment, zone: ZoneInfo) -> datetime:
    if isinstance(moment, (int, float)):
        return datetime.fromtimestamp(moment, zone)
    if isinstance(moment, datetime):
        if moment.tzinfo is None:
            return moment.replace(tzinfo=zone)
        return moment.astimezone(zone)
    raise InboundError("timestamp must be epoch seconds or a datetime")


def business_seconds_between(start, end, *, tz: str = BUSINESS_TZ,
                             holidays=None) -> int:
    """Seconds of business time (Mon-Fri 09:00-17:00 local, holidays skipped)
    between ``start`` and ``end``. Epoch seconds or datetimes; naive is local."""
    zone = ZoneInfo(tz)
    a, b = _aware(start, zone), _aware(end, zone)
    if b <= a:
        return 0
    day: date = a.date()
    last: date = b.date()
    if (last - day).days > 3700:
        day = last - timedelta(days=3700)  # cap work; such a request is overdue anyway
    hol: set[date] = set(holidays) if holidays is not None else set()
    years_done: set[int] = set()
    total = 0.0
    while day <= last:
        if holidays is None and day.year not in years_done:
            hol |= seq.us_federal_holidays(day.year)
            years_done.add(day.year)
        if seq.is_business_day(day, hol):
            opens = datetime(day.year, day.month, day.day, BUSINESS_OPEN_HOUR, tzinfo=zone)
            closes = datetime(day.year, day.month, day.day, BUSINESS_CLOSE_HOUR, tzinfo=zone)
            lo, hi = max(opens, a), min(closes, b)
            if hi > lo:
                total += (hi - lo).total_seconds()
        day += timedelta(days=1)
    return int(total)


def is_overdue(created_at, now=None, *, tz: str = BUSINESS_TZ, holidays=None) -> bool:
    """True when more than one business hour has passed since ``created_at``."""
    current = time.time() if now is None else now
    return business_seconds_between(created_at, current, tz=tz,
                                    holidays=holidays) > OVERDUE_BUSINESS_SECONDS


def inbound_queue(workflow, ledger: "InboundLedger | None" = None, *, now=None,
                  limit: int = 300) -> dict:
    """Open inbound requests, oldest first, with next step and age flags."""
    current = time.time() if now is None else now
    current_epoch = _aware(current, ZoneInfo(BUSINESS_TZ)).timestamp()
    items = []
    for row in workflow.list(limit):
        if row["status"] in TERMINAL_REQUEST_STATUSES:
            continue
        step = workflow.next_step(row["id"], now=int(current_epoch))
        business_age = business_seconds_between(row["created_at"], current)
        promo = ledger.promotion(row["id"]) if ledger is not None else None
        draft = ledger.latest_draft(row["id"]) if ledger is not None else None
        items.append({
            "request_id": row["id"], "business_name": row["business_name"],
            "website_url": row["website_url"], "contact_email": row["contact_email"],
            "package": row["package"], "status": row["status"],
            "created_at": row["created_at"],
            "age_seconds": max(0, int(current_epoch - row["created_at"])),
            "age_business_seconds": business_age,
            "older_than_1_business_hour": business_age > OVERDUE_BUSINESS_SECONDS,
            "contact_permission": step["contact_permission"],
            "next_step": {"action": step["next_action"], "guidance": step["guidance"]},
            "audit_findings": len(usable_findings(row.get("audit"))),
            "reply_draft_ready": draft is not None,
            "promoted": promo is not None,
            "deal_id": promo["deal_id"] if promo else None,
        })
    items.sort(key=lambda i: (i["created_at"], i["request_id"]))
    return {"items": items, "count": len(items),
            "overdue": sum(1 for i in items if i["older_than_1_business_hour"]),
            "business_hours": {"tz": BUSINESS_TZ, "open": f"{BUSINESS_OPEN_HOUR:02d}:00",
                               "close": f"{BUSINESS_CLOSE_HOUR:02d}:00",
                               "days": "Mon-Fri, US federal holidays excluded"},
            "outbound_contact": "disabled", "automatic_send_enabled": False}


# --------------------------------------------------------------------------
# Local ledger
# --------------------------------------------------------------------------

class InboundLedger:
    """Which requests were promoted, and the latest reply draft per request."""

    def __init__(self, db_path: str):
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(db_path, check_same_thread=False, timeout=30)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA busy_timeout=30000")
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS gc_inbound_promotions (
          request_id INTEGER PRIMARY KEY,
          lead_id INTEGER NOT NULL,
          deal_id INTEGER NOT NULL,
          contact_permission TEXT NOT NULL,
          package_reason TEXT NOT NULL DEFAULT '',
          promoted_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS gc_inbound_reply_drafts (
          request_id INTEGER PRIMARY KEY,
          draft_json TEXT NOT NULL,
          content_hash TEXT NOT NULL,
          created_at INTEGER NOT NULL
        );
        """)
        self.conn.commit()

    def promotion(self, request_id: int) -> dict | None:
        with self._lock:
            row = self.conn.execute("SELECT * FROM gc_inbound_promotions WHERE request_id=?",
                                    (int(request_id),)).fetchone()
        return dict(row) if row else None

    def record_promotion(self, request_id: int, lead_id: int, deal_id: int,
                         contact_permission: str, package_reason: str) -> None:
        with self._lock:
            self.conn.execute(
                "INSERT OR IGNORE INTO gc_inbound_promotions (request_id, lead_id, deal_id,"
                " contact_permission, package_reason, promoted_at) VALUES (?, ?, ?, ?, ?, ?)",
                (int(request_id), int(lead_id), int(deal_id), contact_permission,
                 package_reason[:300], int(time.time())))
            self.conn.commit()

    def save_draft(self, request_id: int, draft: dict) -> None:
        with self._lock:
            self.conn.execute(
                "INSERT INTO gc_inbound_reply_drafts (request_id, draft_json, content_hash,"
                " created_at) VALUES (?, ?, ?, ?) ON CONFLICT(request_id) DO UPDATE SET"
                " draft_json=excluded.draft_json, content_hash=excluded.content_hash,"
                " created_at=excluded.created_at",
                (int(request_id), json.dumps(draft, separators=(",", ":")),
                 draft["content_hash"], int(time.time())))
            self.conn.commit()

    def latest_draft(self, request_id: int) -> dict | None:
        with self._lock:
            row = self.conn.execute("SELECT draft_json FROM gc_inbound_reply_drafts"
                                    " WHERE request_id=?", (int(request_id),)).fetchone()
        return json.loads(row["draft_json"]) if row else None


# --------------------------------------------------------------------------
# Routes
# --------------------------------------------------------------------------

class InboundSenderIn(BaseModel):
    business_name: str = Field(min_length=1, max_length=200)
    postal_address: str = Field(min_length=1, max_length=300)
    from_name: str = Field(default="", max_length=MAX_FROM_NAME)


class DraftReplyIn(BaseModel):
    booking_url: str = Field(default="", max_length=2048)
    sender: InboundSenderIn | None = None


def build_inbound_router(*, get_workflow, get_agency_store, get_revenue_store,
                         get_ledger, get_settings, owner_gate, guard_mutation):
    """Owner-only routes. Getters are called per request so tests and
    reconfiguration see the current objects."""
    from fastapi import APIRouter, Depends, HTTPException

    from app.ai_intelligence import PrivateValidationRoute

    router = APIRouter(prefix="/api/inbound", tags=["Inbound leads"],
                       dependencies=[Depends(owner_gate)], route_class=PrivateValidationRoute)

    def _row(request_id: int) -> dict:
        workflow = get_workflow()
        row = workflow.get(request_id)
        if not row:
            raise HTTPException(404, "service request not found")
        step = workflow.next_step(request_id)
        return {**row, "contact_permission": step["contact_permission"]}

    @router.get("/requests")
    def list_requests(limit: int = 300):
        return inbound_queue(get_workflow(), get_ledger(), limit=max(1, min(int(limit), 300)))

    @router.post("/requests/{request_id}/draft-reply")
    def draft_reply(request_id: int, payload: DraftReplyIn | None = None):
        guard_mutation()
        payload = payload or DraftReplyIn()
        settings = get_settings()
        row = _row(request_id)
        if row["status"] in TERMINAL_REQUEST_STATUSES:
            raise HTTPException(409, f"request is {row['status']}; no reply draft")
        if payload.sender is not None:
            sender = payload.sender.model_dump()
        else:
            name = (getattr(settings, "sender_business_name", "") or "").strip()
            address = (getattr(settings, "sender_postal_address", "") or "").strip()
            if not name or not address:
                raise HTTPException(422, "sender is required: set GHOSTCORP_SENDER_BUSINESS_NAME "
                                         "and GHOSTCORP_SENDER_POSTAL_ADDRESS or pass sender")
            sender = {"business_name": name, "postal_address": address}
        booking = payload.booking_url or (getattr(settings, "booking_url", "") or "").strip()
        if not booking:
            raise HTTPException(422, "booking_url is required: set GHOSTCORP_BOOKING_URL or pass it")
        try:
            assert_not_suppressed(get_agency_store(), row.get("contact_email") or "")
            draft = speed_to_lead(row, row.get("audit"), sender, booking)
        except InboundError as exc:
            raise HTTPException(422, str(exc)) from exc
        get_ledger().save_draft(request_id, draft)
        get_agency_store().log("federation_admin", "inbound_reply_drafted",
                               f"request_id={request_id}")
        return {"draft": draft, "contact_permission": row["contact_permission"],
                "status": "awaiting_owner_approval", "outbound_contact": "disabled"}

    @router.post("/requests/{request_id}/promote")
    def promote(request_id: int):
        guard_mutation()
        row = _row(request_id)
        if row["status"] in TERMINAL_REQUEST_STATUSES:
            raise HTTPException(409, f"request is {row['status']}; not promoted")
        try:
            with OPEN_DEAL_LOCK:
                result = promote_to_deal(get_revenue_store(), get_agency_store(), row,
                                         ledger=get_ledger())
        except InboundError as exc:
            raise HTTPException(422, str(exc)) from exc
        except ValueError as exc:  # RevenueStoreError subclasses
            raise HTTPException(422, str(exc)) from exc
        return {**result, "outbound_contact": "disabled"}

    return router
