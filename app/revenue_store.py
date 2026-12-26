"""Persistence for the agency revenue workflow: sequences, touches, replies,
deals, invoices and daily metrics.

Two implementations share one interface (``RevenueStore``):

- ``SqliteRevenueStore`` creates local tables with the same columns and the
  same CHECK rules as ``supabase/migrations/20261226000000_revenue_workflow.sql``.
- ``SupabaseRevenueStore`` talks to those six tables (and the
  ``gc_agency_funnel`` view) through PostgREST with the backend's private
  service-role key only.

What this module does NOT do:
- It never sends email or any other message, and never contacts a lead.
  ``mark_sent`` only RECORDS that a separately reviewed sender already sent an
  approved touch; nothing here can send one.
- It never charges, collects or moves money. ``mark_invoice_paid`` only
  records a payment confirmation that a provider webhook already delivered.
- It never decides that a message is lawful to send. It enforces the same
  gates as the database: a touch cannot be approved or recorded as sent
  without the compliance footer and a named human approver.

Business-rule refusals raise ``RevenueStoreError``. Database-level CHECK
violations are not caught, so a bypass attempt fails loudly.
"""
from __future__ import annotations

import base64
import json
import re
import sqlite3
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol, runtime_checkable

import httpx

from app.outreach_sequencer import OPT_OUT_LINE, postal_address_problem, trailing_footer
from app.revenue_metrics import ROLLUP_COUNTERS
from app.supabase_store import SupabaseCoreStore, SupabaseNotConfigured

__all__ = [
    "RevenueStore", "RevenueStoreError", "SqliteRevenueStore", "SupabaseRevenueStore",
    "SupabaseNotConfigured", "SEQUENCE_STATUSES", "TOUCH_STATUSES", "DEAL_STAGES",
    "INVOICE_STATUSES", "SNIPPET_MAX", "planner_kind",
]

SEQUENCE_STATUSES = ("active", "stopped", "completed")
TOUCH_STATUSES = ("draft", "awaiting_approval", "approved", "sent", "failed", "cancelled")
DEAL_STAGES = ("new", "replied", "demo_booked", "proposal_sent", "won", "lost")
INVOICE_STATUSES = ("draft", "sent", "paid", "void")
SNIPPET_MAX = 500
MAX_TOUCH_NUMBER = 3
# Touches that may still go out; stopping a sequence cancels these.
_IN_FLIGHT_TOUCH = ("draft", "awaiting_approval", "approved")
# stop_reason prefix written by reject_touch; the planner sees those touches as "rejected".
OWNER_REJECTED_PREFIX = "owner_rejected"
_PLANNER_KIND = {"stop": "opt_out", "bounce": "bounce", "auto_reply": "auto_reply"}


class RevenueStoreError(ValueError):
    """A business rule refused the operation (nothing was changed)."""


# --------------------------------------------------------------------------
# Shared validation (pure)
# --------------------------------------------------------------------------

def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: Any, name: str = "timestamp") -> str:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat()
    if isinstance(value, str) and value.strip():
        text = value.strip()
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError as exc:
            raise RevenueStoreError(f"{name} is not an ISO timestamp: {value!r}") from exc
        return _iso(parsed, name)
    raise RevenueStoreError(f"{name} must be a datetime or ISO string")


def _day(value: Any) -> str:
    if isinstance(value, datetime):
        return _iso(value)[:10]
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str) and value.strip():
        text = value.strip()
        try:
            return date.fromisoformat(text[:10]).isoformat()
        except ValueError as exc:
            raise RevenueStoreError(f"day is not an ISO date: {value!r}") from exc
    raise RevenueStoreError("day is required")


def _id(value: Any, name: str) -> int:
    if isinstance(value, bool):
        raise RevenueStoreError(f"{name} must be a positive integer")
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise RevenueStoreError(f"{name} must be a positive integer") from exc
    if number <= 0 or (isinstance(value, float) and value != number):
        raise RevenueStoreError(f"{name} must be a positive integer")
    return number


def _nonneg(value: Any, name: str) -> int:
    if isinstance(value, bool):
        raise RevenueStoreError(f"{name} must be a non-negative integer")
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise RevenueStoreError(f"{name} must be a non-negative integer") from exc
    if number < 0 or (isinstance(value, float) and value != number):
        raise RevenueStoreError(f"{name} must be a non-negative integer")
    return number


def _text(value: Any, name: str, max_len: int, required: bool = False) -> str:
    text = "" if value is None else str(value).strip()
    if required and not text:
        raise RevenueStoreError(f"{name} is required")
    if len(text) > max_len:
        raise RevenueStoreError(f"{name} is longer than {max_len} characters")
    return text


def _stage(stage: Any) -> str:
    if stage not in DEAL_STAGES:
        raise RevenueStoreError(f"unknown deal stage {stage!r}")
    return stage


def _footer_present(draft: Mapping[str, Any]) -> bool:
    """Derived from the body itself, not from the caller's ``footer`` field:
    the body's own last block must be a footer carrying the opt-out line and
    the business-offer label, and match the footer the caller says it added."""
    footer = trailing_footer(draft.get("body") or "")
    if OPT_OUT_LINE not in footer or "business offer" not in footer:
        return False
    claimed = (draft.get("footer") or "").strip()
    return bool(claimed) and claimed == footer.strip()


def _approval_problem(touch: Mapping[str, Any], postal_address: str | None = None) -> str:
    """Re-verify a stored touch before approval. The table keeps no separate
    footer column, so the body's own trailing footer must still carry the
    opt-out line, the business-offer label and, when given, the configured
    sender postal address."""
    if not touch.get("footer_present"):
        return "no compliance footer"
    footer = trailing_footer(touch.get("body") or "")
    if OPT_OUT_LINE not in footer:
        return "body has no opt-out line in its footer"
    if "business offer" not in footer:
        return "body footer does not identify the message as a business offer"
    problem = postal_address_problem(touch.get("body") or "", postal_address)
    if problem:
        return problem
    subject = touch.get("subject") or ""
    if not subject.strip():
        return "no subject"
    if re.search(r"[\x00-\x1f\x7f\u2028\u2029\x85]", subject):
        return "subject contains a line break or control character"
    return ""


def _confidence(value: Any) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise RevenueStoreError("confidence must be a number between 0 and 1") from exc
    if not 0.0 <= number <= 1.0:
        raise RevenueStoreError("confidence must be between 0 and 1")
    return round(number, 3)


def planner_kind(label: str) -> str:
    """Map a reply_triage label to an outreach_sequencer reply kind."""
    return _PLANNER_KIND.get((label or "").strip().lower(), "reply")


def _metrics_row(row: Mapping[str, Any]) -> dict:
    if not isinstance(row, Mapping):
        raise RevenueStoreError("metrics row must be a mapping")
    unknown = set(row) - {"day", "updated_at", *ROLLUP_COUNTERS}
    if unknown:
        raise RevenueStoreError(f"unknown metrics columns: {sorted(unknown)}")
    clean = {"day": _day(row.get("day"))}
    for key in ROLLUP_COUNTERS:
        clean[key] = _nonneg(row.get(key, 0), key)
    if clean["positive_replies"] > clean["replies"]:
        raise RevenueStoreError("positive_replies cannot exceed replies")
    return clean


def _draft_fields(draft: Mapping[str, Any]) -> dict:
    if not isinstance(draft, Mapping):
        raise RevenueStoreError("draft must be a mapping")
    touch_number = draft.get("touch_number")
    if isinstance(touch_number, bool) or touch_number not in range(1, MAX_TOUCH_NUMBER + 1):
        raise RevenueStoreError("draft touch_number must be 1, 2 or 3")
    return {
        "touch_number": int(touch_number),
        "subject": _text(draft.get("subject"), "subject", 300),
        "body": "" if draft.get("body") is None else str(draft.get("body")),
        "footer_present": _footer_present(draft),
    }


def _planner_touch(touch: Mapping[str, Any], sequence: Mapping[str, Any]) -> dict:
    status = touch["status"]
    if status == "cancelled" and str(sequence.get("stop_reason") or "").startswith(OWNER_REJECTED_PREFIX):
        status = "rejected"
    return {"lead_id": sequence["lead_id"], "touch_number": int(touch["touch_number"]),
            "status": status, "sent_at": touch.get("sent_at")}


def _planner_reply(reply: Mapping[str, Any]) -> dict:
    kind = planner_kind(reply.get("label") or "")
    out = {"lead_id": reply["lead_id"], "kind": kind}
    sender = (reply.get("from_addr") or "").strip().lower()
    # A bounce comes from a mailer daemon, not from the lead, so its address
    # would never match a lead; match bounces on lead_id only.
    if sender and kind != "bounce":
        out["email"] = sender
    return out



# --------------------------------------------------------------------------
# Date-ranged reads for reporting (shared, pure)
# --------------------------------------------------------------------------

def _parse_utc(value: Any) -> datetime | None:
    """Parse a stored timestamp into an aware UTC datetime (naive = UTC).
    Returns None for empty or unparseable values instead of raising, so one
    odd row cannot stop a report."""
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str) and value.strip():
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _window(start: Any, end: Any) -> tuple[datetime, datetime]:
    lo, hi = _parse_utc(start), _parse_utc(end)
    if lo is None or hi is None:
        raise RevenueStoreError("start and end must be datetimes or ISO timestamps")
    if hi <= lo:
        raise RevenueStoreError("end must be after start")
    return lo, hi


def _within(value: Any, lo: datetime, hi: datetime) -> bool:
    when = _parse_utc(value)
    return when is not None and lo <= when < hi


def _coarse_bounds(lo: datetime, hi: datetime) -> tuple[str, str]:
    """Day-prefix bounds one day wider than the window. Stored timestamps
    start with an ISO date whatever their suffix (Z, +00:00, microseconds),
    so a lexicographic prefilter on these is safe; the exact half-open
    window is applied in Python afterwards."""
    return ((lo - timedelta(days=1)).date().isoformat(),
            (hi + timedelta(days=2)).date().isoformat())


def _first_last_day(first_day: Any, last_day: Any) -> tuple[str, str]:
    first, last = _day(first_day), _day(last_day)
    if last < first:
        raise RevenueStoreError("last_day must not be before first_day")
    return first, last


def _utc_z(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------------------------
# Interface
# --------------------------------------------------------------------------

@runtime_checkable
class RevenueStore(Protocol):
    def start_sequence(self, lead_id: int) -> int: ...
    def stop_sequence(self, sequence_id: int, reason: str) -> bool: ...
    def stop_active_sequence_for_lead(self, lead_id: int, reason: str) -> int | None: ...
    def save_draft(self, sequence_id: int, draft: Mapping[str, Any]) -> int: ...
    def approve_touch(self, touch_id: int, approved_by: str,
                      postal_address: str | None = None) -> dict: ...
    def reject_touch(self, touch_id: int, reason: str) -> dict: ...
    def mark_sent(self, touch_id: int, provider_message_id: str) -> dict: ...
    def list_touches(self, status: str | None = None, limit: int = 100) -> list[dict]: ...
    def touch_history_for_planner(self) -> list[dict]: ...
    def blocked_lead_ids(self) -> set[int]: ...
    def record_reply(self, lead_id: int, from_addr: str, subject: str, snippet: str,
                     label: str, confidence: float | None) -> int: ...
    def replies_for_planner(self) -> list[dict]: ...
    def upsert_deal(self, lead_id: int, stage: str, package: str, upfront: int,
                    monthly: int) -> int: ...
    def set_deal_stage(self, deal_id: int, stage: str, lost_reason: str = "") -> dict: ...
    def create_invoice_draft(self, deal_id: int, amount_usd: int) -> int: ...
    def mark_invoice_paid(self, invoice_id: int, provider: str, provider_ref: str,
                          paid_at: Any) -> dict: ...
    def upsert_metrics_day(self, row: Mapping[str, Any]) -> dict: ...
    def funnel(self) -> list[dict]: ...
    def touch(self, touch_id: int) -> dict | None: ...
    def sequence(self, sequence_id: int) -> dict | None: ...
    def deal(self, deal_id: int) -> dict | None: ...
    def open_deal_for_lead(self, lead_id: int) -> dict | None: ...
    def open_deal_lead_ids(self) -> set[int]: ...
    def invoices_for_deal(self, deal_id: int) -> list[dict]: ...
    def latest_metrics_day(self) -> dict | None: ...


# --------------------------------------------------------------------------
# SQLite
# --------------------------------------------------------------------------

SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS gc_agency_sequences (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lead_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active','stopped','completed')),
    stop_reason TEXT NOT NULL DEFAULT '',
    started_at TEXT NOT NULL,
    next_touch_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (status <> 'stopped' OR stop_reason <> '')
);
CREATE INDEX IF NOT EXISTS gc_agency_sequences_lead_idx ON gc_agency_sequences(lead_id);
CREATE INDEX IF NOT EXISTS gc_agency_sequences_status_next_idx
    ON gc_agency_sequences(status, next_touch_at);
CREATE UNIQUE INDEX IF NOT EXISTS gc_agency_sequences_one_active_per_lead
    ON gc_agency_sequences(lead_id) WHERE status = 'active';

CREATE TABLE IF NOT EXISTS gc_agency_touches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sequence_id INTEGER NOT NULL REFERENCES gc_agency_sequences(id) ON DELETE RESTRICT,
    touch_number INTEGER NOT NULL CHECK (touch_number BETWEEN 1 AND 3),
    subject TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft','awaiting_approval','approved','sent','failed','cancelled')),
    approved_by TEXT,
    approved_at TEXT,
    sent_at TEXT,
    provider_message_id TEXT,
    footer_present INTEGER NOT NULL DEFAULT 0 CHECK (footer_present IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (sequence_id, touch_number),
    CONSTRAINT gc_agency_touches_footer_required
        CHECK (status NOT IN ('approved','sent') OR footer_present = 1),
    CONSTRAINT gc_agency_touches_approval_recorded
        CHECK (status NOT IN ('approved','sent')
               OR (approved_by IS NOT NULL AND approved_by <> '' AND approved_at IS NOT NULL)),
    CONSTRAINT gc_agency_touches_sent_at_recorded
        CHECK (status <> 'sent' OR sent_at IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS gc_agency_touches_sequence_idx ON gc_agency_touches(sequence_id);
CREATE INDEX IF NOT EXISTS gc_agency_touches_status_idx ON gc_agency_touches(status, id);
CREATE UNIQUE INDEX IF NOT EXISTS gc_agency_touches_provider_message_unique
    ON gc_agency_touches(provider_message_id)
    WHERE provider_message_id IS NOT NULL AND provider_message_id <> '';
-- Mirrors 20261226180000_revenue_touch_content_lock.sql: once approved or
-- sent, the content and the approval record are fixed and the touch cannot
-- go back to draft/awaiting_approval.
CREATE TRIGGER IF NOT EXISTS gc_agency_touches_lock_content
BEFORE UPDATE ON gc_agency_touches
FOR EACH ROW
WHEN OLD.status IN ('approved','sent') AND (
    NEW.subject IS NOT OLD.subject OR NEW.body IS NOT OLD.body
    OR NEW.footer_present IS NOT OLD.footer_present
    OR NEW.touch_number IS NOT OLD.touch_number OR NEW.sequence_id IS NOT OLD.sequence_id
    OR NEW.approved_by IS NOT OLD.approved_by OR NEW.approved_at IS NOT OLD.approved_at
    OR NEW.status IN ('draft','awaiting_approval'))
BEGIN
    SELECT RAISE(ABORT, 'gc_agency_touches: content and approval are locked once a touch is approved or sent');
END;

CREATE TABLE IF NOT EXISTS gc_agency_replies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lead_id INTEGER NOT NULL,
    received_at TEXT NOT NULL,
    from_addr TEXT NOT NULL DEFAULT '',
    subject TEXT NOT NULL DEFAULT '',
    snippet TEXT NOT NULL DEFAULT '' CHECK (length(snippet) <= 500),
    label TEXT NOT NULL DEFAULT 'unlabeled',
    confidence REAL CHECK (confidence IS NULL OR (confidence >= 0 AND confidence <= 1)),
    handled INTEGER NOT NULL DEFAULT 0 CHECK (handled IN (0, 1)),
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS gc_agency_replies_lead_idx
    ON gc_agency_replies(lead_id, received_at DESC);
CREATE INDEX IF NOT EXISTS gc_agency_replies_handled_label_idx
    ON gc_agency_replies(handled, label);

CREATE TABLE IF NOT EXISTS gc_agency_deals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lead_id INTEGER NOT NULL,
    stage TEXT NOT NULL DEFAULT 'new'
        CHECK (stage IN ('new','replied','demo_booked','proposal_sent','won','lost')),
    package TEXT NOT NULL DEFAULT '',
    upfront_usd INTEGER NOT NULL DEFAULT 0 CHECK (upfront_usd >= 0),
    monthly_usd INTEGER NOT NULL DEFAULT 0 CHECK (monthly_usd >= 0),
    booked_at TEXT,
    won_at TEXT,
    lost_reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (stage <> 'won' OR won_at IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS gc_agency_deals_lead_idx ON gc_agency_deals(lead_id);
CREATE INDEX IF NOT EXISTS gc_agency_deals_stage_idx ON gc_agency_deals(stage, id);

CREATE TABLE IF NOT EXISTS gc_agency_invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    deal_id INTEGER NOT NULL REFERENCES gc_agency_deals(id) ON DELETE RESTRICT,
    amount_usd INTEGER NOT NULL CHECK (amount_usd >= 0),
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft','sent','paid','void')),
    checkout_url TEXT NOT NULL DEFAULT '',
    paid_at TEXT,
    provider TEXT NOT NULL DEFAULT '',
    provider_ref TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (status <> 'paid' OR paid_at IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS gc_agency_invoices_deal_idx ON gc_agency_invoices(deal_id);
CREATE INDEX IF NOT EXISTS gc_agency_invoices_status_idx ON gc_agency_invoices(status, id);
CREATE UNIQUE INDEX IF NOT EXISTS gc_agency_invoices_provider_ref_unique
    ON gc_agency_invoices(provider, provider_ref) WHERE provider_ref <> '';

CREATE TABLE IF NOT EXISTS gc_agency_metrics_daily (
    day TEXT PRIMARY KEY,
    leads_found INTEGER NOT NULL DEFAULT 0 CHECK (leads_found >= 0),
    emails_sent INTEGER NOT NULL DEFAULT 0 CHECK (emails_sent >= 0),
    replies INTEGER NOT NULL DEFAULT 0 CHECK (replies >= 0),
    positive_replies INTEGER NOT NULL DEFAULT 0 CHECK (positive_replies >= 0),
    bounces INTEGER NOT NULL DEFAULT 0 CHECK (bounces >= 0),
    opt_outs INTEGER NOT NULL DEFAULT 0 CHECK (opt_outs >= 0),
    demos_booked INTEGER NOT NULL DEFAULT 0 CHECK (demos_booked >= 0),
    proposals_sent INTEGER NOT NULL DEFAULT 0 CHECK (proposals_sent >= 0),
    deals_won INTEGER NOT NULL DEFAULT 0 CHECK (deals_won >= 0),
    revenue_usd INTEGER NOT NULL DEFAULT 0 CHECK (revenue_usd >= 0),
    updated_at TEXT NOT NULL,
    CHECK (positive_replies <= replies)
);

CREATE VIEW IF NOT EXISTS gc_agency_funnel AS
WITH s(stage, stage_order) AS (
    VALUES ('new', 1), ('replied', 2), ('demo_booked', 3),
           ('proposal_sent', 4), ('won', 5), ('lost', 6)
)
SELECT s.stage AS stage, s.stage_order AS stage_order, COUNT(d.id) AS deal_count
FROM s LEFT JOIN gc_agency_deals d ON d.stage = s.stage
GROUP BY s.stage, s.stage_order
ORDER BY s.stage_order;
"""


def _touch_dict(row: sqlite3.Row | None) -> dict | None:
    if row is None:
        return None
    out = dict(row)
    out["footer_present"] = bool(out["footer_present"])
    return out


SQLITE_ONE_OPEN_DEAL_INDEX = (
    "CREATE UNIQUE INDEX IF NOT EXISTS gc_agency_deals_one_open_per_lead"
    " ON gc_agency_deals(lead_id) WHERE stage NOT IN ('won','lost')")

OPEN_DEAL_EXISTS = "this lead already has another open deal; close it (won or lost) first"


class SqliteRevenueStore:
    """Local SQLite implementation. Can share a file with ``app.store.Store``;
    lead ids are not foreign-keyed here because leads may live elsewhere."""

    def __init__(self, db_path: str, clock: Callable[[], datetime] | None = None):
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._clock = clock or _utc_now
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(db_path, check_same_thread=False, timeout=30,
                                    isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA busy_timeout=30000")
        if db_path != ":memory:":
            self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SQLITE_SCHEMA)
        # Mirrors 20261226220000_revenue_one_open_deal.sql. Created on its own
        # so an older file that already holds two open deals for one lead
        # still opens (upsert_deal runs in BEGIN IMMEDIATE, so this host cannot
        # add another); ``one_open_deal_enforced`` says whether it exists.
        try:
            self.conn.execute(SQLITE_ONE_OPEN_DEAL_INDEX)
            self.one_open_deal_enforced = True
        except sqlite3.IntegrityError:
            self.one_open_deal_enforced = False

    def _now(self) -> str:
        return _iso(self._clock())

    def _read(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self.conn.execute(sql, params).fetchall()

    def _read_one(self, sql: str, params: tuple = ()) -> sqlite3.Row | None:
        rows = self._read(sql, params)
        return rows[0] if rows else None

    def _tx(self):
        store = self

        class _Tx:
            def __enter__(self):
                store._lock.acquire()
                store.conn.execute("BEGIN IMMEDIATE")
                return store.conn

            def __exit__(self, exc_type, exc, tb):
                try:
                    store.conn.execute("ROLLBACK" if exc_type else "COMMIT")
                finally:
                    store._lock.release()
                return False

        return _Tx()

    def close(self) -> None:
        self.conn.close()

    # -- sequences ----------------------------------------------------------

    def start_sequence(self, lead_id: int) -> int:
        lead = _id(lead_id, "lead_id")
        with self._tx() as db:
            row = db.execute(
                "SELECT id FROM gc_agency_sequences WHERE lead_id=? AND status='active'",
                (lead,)).fetchone()
            if row:
                return int(row["id"])
            now = self._now()
            cur = db.execute(
                "INSERT INTO gc_agency_sequences (lead_id, status, started_at, created_at, updated_at)"
                " VALUES (?, 'active', ?, ?, ?)", (lead, now, now, now))
            return int(cur.lastrowid)

    def _stop(self, db, sequence_id: int, reason: str) -> bool:
        now = self._now()
        cur = db.execute(
            "UPDATE gc_agency_sequences SET status='stopped', stop_reason=?, updated_at=?"
            " WHERE id=? AND status='active'", (reason, now, sequence_id))
        if cur.rowcount != 1:
            return False
        db.execute(
            "UPDATE gc_agency_touches SET status='cancelled', updated_at=?"
            " WHERE sequence_id=? AND status IN ('draft','awaiting_approval','approved')",
            (now, sequence_id))
        return True

    def stop_sequence(self, sequence_id: int, reason: str) -> bool:
        seq = _id(sequence_id, "sequence_id")
        why = _text(reason, "reason", 500, required=True)
        with self._tx() as db:
            return self._stop(db, seq, why)

    def stop_active_sequence_for_lead(self, lead_id: int, reason: str) -> int | None:
        """Stop the lead's active sequence (cancelling its unsent touches) and
        return its id, or None when the lead has no active sequence."""
        lead = _id(lead_id, "lead_id")
        why = _text(reason, "reason", 500, required=True)
        with self._tx() as db:
            row = db.execute(
                "SELECT id FROM gc_agency_sequences WHERE lead_id=? AND status='active'",
                (lead,)).fetchone()
            if row is None or not self._stop(db, int(row["id"]), why):
                return None
            return int(row["id"])

    def sequence(self, sequence_id: int) -> dict | None:
        row = self._read_one("SELECT * FROM gc_agency_sequences WHERE id=?",
                             (_id(sequence_id, "sequence_id"),))
        return dict(row) if row else None

    # -- touches ------------------------------------------------------------

    def save_draft(self, sequence_id: int, draft: Mapping[str, Any]) -> int:
        seq_id = _id(sequence_id, "sequence_id")
        fields = _draft_fields(draft)
        with self._tx() as db:
            seq = db.execute("SELECT * FROM gc_agency_sequences WHERE id=?", (seq_id,)).fetchone()
            if seq is None:
                raise RevenueStoreError("sequence not found")
            if seq["status"] != "active":
                raise RevenueStoreError(f"sequence is {seq['status']}, not active")
            if draft.get("lead_id") is not None and _id(draft["lead_id"], "lead_id") != seq["lead_id"]:
                raise RevenueStoreError("draft lead_id does not match the sequence")
            if db.execute("SELECT 1 FROM gc_agency_touches WHERE sequence_id=? AND touch_number=?",
                          (seq_id, fields["touch_number"])).fetchone():
                raise RevenueStoreError("a touch with this number already exists in the sequence")
            now = self._now()
            cur = db.execute(
                "INSERT INTO gc_agency_touches (sequence_id, touch_number, subject, body, status,"
                " footer_present, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, 'awaiting_approval', ?, ?, ?)",
                (seq_id, fields["touch_number"], fields["subject"], fields["body"],
                 1 if fields["footer_present"] else 0, now, now))
            return int(cur.lastrowid)

    def touch(self, touch_id: int) -> dict | None:
        return _touch_dict(self._read_one(
            "SELECT * FROM gc_agency_touches WHERE id=?", (_id(touch_id, "touch_id"),)))

    def approve_touch(self, touch_id: int, approved_by: str,
                      postal_address: str | None = None) -> dict:
        """Approve an awaiting touch. With ``postal_address`` the stored body's
        footer must carry it (``""`` = not configured, which refuses)."""
        tid = _id(touch_id, "touch_id")
        who = _text(approved_by, "approved_by", 200, required=True)
        with self._tx() as db:
            touch = _touch_dict(db.execute("SELECT * FROM gc_agency_touches WHERE id=?",
                                           (tid,)).fetchone())
            if touch is None:
                raise RevenueStoreError("touch not found")
            if touch["status"] != "awaiting_approval":
                raise RevenueStoreError(
                    f"only an awaiting_approval touch can be approved (status={touch['status']!r})")
            problem = _approval_problem(touch, postal_address)
            if problem:
                raise RevenueStoreError(f"touch is not compliant: {problem}")
            seq = db.execute("SELECT status FROM gc_agency_sequences WHERE id=?",
                             (touch["sequence_id"],)).fetchone()
            if seq["status"] != "active":
                raise RevenueStoreError(f"sequence is {seq['status']}, not active")
            now = self._now()
            db.execute(
                "UPDATE gc_agency_touches SET status='approved', approved_by=?, approved_at=?,"
                " updated_at=? WHERE id=? AND status='awaiting_approval'", (who, now, now, tid))
            return _touch_dict(db.execute("SELECT * FROM gc_agency_touches WHERE id=?",
                                          (tid,)).fetchone())

    def reject_touch(self, touch_id: int, reason: str) -> dict:
        tid = _id(touch_id, "touch_id")
        why = _text(reason, "reason", 400, required=True)
        with self._tx() as db:
            touch = db.execute("SELECT * FROM gc_agency_touches WHERE id=?", (tid,)).fetchone()
            if touch is None:
                raise RevenueStoreError("touch not found")
            if touch["status"] not in ("awaiting_approval", "approved"):
                raise RevenueStoreError(
                    f"only an unsent draft can be rejected (status={touch['status']!r})")
            now = self._now()
            db.execute("UPDATE gc_agency_touches SET status='cancelled', updated_at=? WHERE id=?",
                       (now, tid))
            # The sequencer stops a lead permanently on an owner-rejected draft.
            self._stop(db, int(touch["sequence_id"]), f"{OWNER_REJECTED_PREFIX}: {why}")
            return _touch_dict(db.execute("SELECT * FROM gc_agency_touches WHERE id=?",
                                          (tid,)).fetchone())

    def mark_sent(self, touch_id: int, provider_message_id: str) -> dict:
        """Record that an external sender sent an APPROVED touch. Sends nothing."""
        tid = _id(touch_id, "touch_id")
        pmid = _text(provider_message_id, "provider_message_id", 300, required=True)
        with self._tx() as db:
            touch = _touch_dict(db.execute("SELECT * FROM gc_agency_touches WHERE id=?",
                                           (tid,)).fetchone())
            if touch is None:
                raise RevenueStoreError("touch not found")
            if touch["status"] == "sent" and touch["provider_message_id"] == pmid:
                return touch  # idempotent replay of the same provider event
            if touch["status"] != "approved":
                raise RevenueStoreError(
                    f"only an approved touch can be marked sent (status={touch['status']!r})")
            clash = db.execute(
                "SELECT id FROM gc_agency_touches WHERE provider_message_id=? AND id<>?",
                (pmid, tid)).fetchone()
            if clash:
                raise RevenueStoreError("provider_message_id is already recorded on another touch")
            now = self._now()
            db.execute(
                "UPDATE gc_agency_touches SET status='sent', sent_at=?, provider_message_id=?,"
                " updated_at=? WHERE id=? AND status='approved'", (now, pmid, now, tid))
            if touch["touch_number"] >= MAX_TOUCH_NUMBER:
                db.execute(
                    "UPDATE gc_agency_sequences SET status='completed', updated_at=?"
                    " WHERE id=? AND status='active'", (now, touch["sequence_id"]))
            return _touch_dict(db.execute("SELECT * FROM gc_agency_touches WHERE id=?",
                                          (tid,)).fetchone())

    def list_touches(self, status: str | None = None, limit: int = 100) -> list[dict]:
        cap = max(1, min(int(limit), 1000))
        if status is None:
            rows = self._read(
                "SELECT * FROM gc_agency_touches ORDER BY id LIMIT ?", (cap,))
        else:
            if status not in TOUCH_STATUSES:
                raise RevenueStoreError(f"unknown touch status {status!r}")
            rows = self._read(
                "SELECT * FROM gc_agency_touches WHERE status=? ORDER BY id LIMIT ?",
                (status, cap))
        return [_touch_dict(row) for row in rows]

    def touch_history_for_planner(self) -> list[dict]:
        rows = self._read(
            "SELECT t.touch_number, t.status, t.sent_at, s.lead_id, s.stop_reason"
            " FROM gc_agency_touches t JOIN gc_agency_sequences s ON s.id = t.sequence_id"
            " ORDER BY t.id")
        return [_planner_touch(dict(row), dict(row)) for row in rows]

    def blocked_lead_ids(self) -> set[int]:
        rows = self._read(
            "SELECT DISTINCT lead_id FROM gc_agency_sequences WHERE status IN ('stopped','completed')"
            " AND lead_id NOT IN (SELECT lead_id FROM gc_agency_sequences WHERE status='active')"
        )
        return {int(row["lead_id"]) for row in rows}

    # -- replies ------------------------------------------------------------

    def record_reply(self, lead_id: int, from_addr: str, subject: str, snippet: str,
                     label: str, confidence: float | None) -> int:
        lead = _id(lead_id, "lead_id")
        conf = _confidence(confidence)
        clean_label = _text(label, "label", 40) or "unlabeled"
        with self._tx() as db:
            now = self._now()
            cur = db.execute(
                "INSERT INTO gc_agency_replies (lead_id, received_at, from_addr, subject, snippet,"
                " label, confidence, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (lead, now, _text(from_addr, "from_addr", 320).lower(),
                 (subject or "")[:300], (snippet or "")[:SNIPPET_MAX], clean_label, conf, now))
            active = db.execute(
                "SELECT id FROM gc_agency_sequences WHERE lead_id=? AND status='active'",
                (lead,)).fetchone()
            if active:
                # The sequencer stops on every reply kind, auto-replies included.
                self._stop(db, int(active["id"]), "reply:" + planner_kind(clean_label))
            return int(cur.lastrowid)

    def replies_for_planner(self) -> list[dict]:
        rows = self._read(
            "SELECT lead_id, from_addr, label FROM gc_agency_replies ORDER BY id")
        return [_planner_reply(dict(row)) for row in rows]

    # -- deals and invoices -------------------------------------------------

    def upsert_deal(self, lead_id: int, stage: str, package: str, upfront: int,
                    monthly: int) -> int:
        lead = _id(lead_id, "lead_id")
        stg = _stage(stage)
        pkg = _text(package, "package", 120)
        up, mo = _nonneg(upfront, "upfront"), _nonneg(monthly, "monthly")
        with self._tx() as db:
            now = self._now()
            row = db.execute(
                "SELECT * FROM gc_agency_deals WHERE lead_id=? AND stage NOT IN ('won','lost')"
                " ORDER BY id DESC LIMIT 1", (lead,)).fetchone()
            booked = now if stg == "demo_booked" else None
            won = now if stg == "won" else None
            if row:
                db.execute(
                    "UPDATE gc_agency_deals SET stage=?, package=?, upfront_usd=?, monthly_usd=?,"
                    " booked_at=COALESCE(booked_at, ?), won_at=COALESCE(won_at, ?), updated_at=?"
                    " WHERE id=?", (stg, pkg, up, mo, booked, won, now, row["id"]))
                return int(row["id"])
            cur = db.execute(
                "INSERT INTO gc_agency_deals (lead_id, stage, package, upfront_usd, monthly_usd,"
                " booked_at, won_at, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (lead, stg, pkg, up, mo, booked, won, now, now))
            return int(cur.lastrowid)

    def deal(self, deal_id: int) -> dict | None:
        row = self._read_one("SELECT * FROM gc_agency_deals WHERE id=?",
                             (_id(deal_id, "deal_id"),))
        return dict(row) if row else None

    def open_deal_for_lead(self, lead_id: int) -> dict | None:
        """The lead's newest deal that is neither won nor lost, if any."""
        row = self._read_one(
            "SELECT * FROM gc_agency_deals WHERE lead_id=? AND stage NOT IN ('won','lost')"
            " ORDER BY id DESC LIMIT 1", (_id(lead_id, "lead_id"),))
        return dict(row) if row else None

    def open_deal_lead_ids(self) -> set[int]:
        """Leads with a deal that is neither won nor lost (never cold-planned)."""
        rows = self._read("SELECT DISTINCT lead_id FROM gc_agency_deals"
                          " WHERE stage NOT IN ('won','lost')")
        return {int(row["lead_id"]) for row in rows}

    def set_deal_stage(self, deal_id: int, stage: str, lost_reason: str = "") -> dict:
        did = _id(deal_id, "deal_id")
        stg = _stage(stage)
        reason = _text(lost_reason, "lost_reason", 500)
        with self._tx() as db:
            if db.execute("SELECT 1 FROM gc_agency_deals WHERE id=?", (did,)).fetchone() is None:
                raise RevenueStoreError("deal not found")
            now = self._now()
            try:
                db.execute(
                    "UPDATE gc_agency_deals SET stage=?, lost_reason=?,"
                    " booked_at=CASE WHEN ?='demo_booked' THEN COALESCE(booked_at, ?) ELSE booked_at END,"
                    " won_at=CASE WHEN ?='won' THEN COALESCE(won_at, ?) ELSE won_at END, updated_at=?"
                    " WHERE id=?",
                    (stg, reason if stg == "lost" else "", stg, now, stg, now, now, did))
            except sqlite3.IntegrityError as exc:
                if "gc_agency_deals.lead_id" in str(exc) or "UNIQUE" in str(exc):
                    raise RevenueStoreError(OPEN_DEAL_EXISTS) from exc
                raise
            return dict(db.execute("SELECT * FROM gc_agency_deals WHERE id=?", (did,)).fetchone())

    def create_invoice_draft(self, deal_id: int, amount_usd: int) -> int:
        did = _id(deal_id, "deal_id")
        amount = _nonneg(amount_usd, "amount_usd")
        with self._tx() as db:
            if db.execute("SELECT 1 FROM gc_agency_deals WHERE id=?", (did,)).fetchone() is None:
                raise RevenueStoreError("deal not found")
            now = self._now()
            cur = db.execute(
                "INSERT INTO gc_agency_invoices (deal_id, amount_usd, status, created_at, updated_at)"
                " VALUES (?, ?, 'draft', ?, ?)", (did, amount, now, now))
            return int(cur.lastrowid)

    def invoice(self, invoice_id: int) -> dict | None:
        row = self._read_one("SELECT * FROM gc_agency_invoices WHERE id=?",
                             (_id(invoice_id, "invoice_id"),))
        return dict(row) if row else None

    def invoices_for_deal(self, deal_id: int) -> list[dict]:
        rows = self._read("SELECT * FROM gc_agency_invoices WHERE deal_id=? ORDER BY id",
                          (_id(deal_id, "deal_id"),))
        return [dict(r) for r in rows]

    def mark_invoice_paid(self, invoice_id: int, provider: str, provider_ref: str,
                          paid_at: Any) -> dict:
        """Record a provider's payment confirmation. Charges nothing.
        Idempotent on (provider, provider_ref)."""
        iid = _id(invoice_id, "invoice_id")
        prov = _text(provider, "provider", 40, required=True).lower()
        ref = _text(provider_ref, "provider_ref", 300, required=True)
        when = _iso(paid_at, "paid_at")
        with self._tx() as db:
            existing = db.execute(
                "SELECT * FROM gc_agency_invoices WHERE provider=? AND provider_ref=?",
                (prov, ref)).fetchone()
            if existing is not None:
                if int(existing["id"]) != iid:
                    raise RevenueStoreError("this provider reference is already recorded on another invoice")
                if existing["status"] == "paid":
                    return {"invoice": dict(existing), "already_paid": True}
            inv = db.execute("SELECT * FROM gc_agency_invoices WHERE id=?", (iid,)).fetchone()
            if inv is None:
                raise RevenueStoreError("invoice not found")
            if inv["status"] == "paid":
                raise RevenueStoreError("invoice is already paid under a different provider reference")
            if inv["status"] == "void":
                raise RevenueStoreError("a void invoice cannot be marked paid")
            db.execute(
                "UPDATE gc_agency_invoices SET status='paid', paid_at=?, provider=?, provider_ref=?,"
                " updated_at=? WHERE id=? AND status IN ('draft','sent')",
                (when, prov, ref, self._now(), iid))
            row = db.execute("SELECT * FROM gc_agency_invoices WHERE id=?", (iid,)).fetchone()
            return {"invoice": dict(row), "already_paid": False}

    # -- metrics ------------------------------------------------------------

    def upsert_metrics_day(self, row: Mapping[str, Any]) -> dict:
        clean = _metrics_row(row)
        clean["updated_at"] = self._now()
        cols = list(clean)
        updates = ", ".join(f"{c}=excluded.{c}" for c in cols if c != "day")
        with self._tx() as db:
            db.execute(
                f"INSERT INTO gc_agency_metrics_daily ({', '.join(cols)})"
                f" VALUES ({', '.join('?' for _ in cols)})"
                f" ON CONFLICT(day) DO UPDATE SET {updates}",
                [clean[c] for c in cols])
            return dict(db.execute("SELECT * FROM gc_agency_metrics_daily WHERE day=?",
                                   (clean["day"],)).fetchone())

    def latest_metrics_day(self) -> dict | None:
        """The most recently written daily metrics row (by updated_at)."""
        row = self._read_one(
            "SELECT * FROM gc_agency_metrics_daily ORDER BY updated_at DESC, day DESC LIMIT 1")
        return dict(row) if row else None

    def funnel(self) -> list[dict]:
        rows = self._read(
            "SELECT stage, stage_order, deal_count FROM gc_agency_funnel ORDER BY stage_order"
        )
        return [{"stage": r["stage"], "stage_order": int(r["stage_order"]),
                 "deal_count": int(r["deal_count"])} for r in rows]

    # -- reporting reads (date-ranged, read-only) ---------------------------

    def sent_touches_between(self, start: Any, end: Any) -> list[dict]:
        """Touches with status 'sent' whose sent_at is in [start, end), with
        the sequence's lead_id. Read-only."""
        lo, hi = _window(start, end)
        a, b = _coarse_bounds(lo, hi)
        rows = self._read(
            "SELECT t.id, t.sequence_id, t.touch_number, t.status, t.sent_at, s.lead_id"
            " FROM gc_agency_touches t JOIN gc_agency_sequences s ON s.id = t.sequence_id"
            " WHERE t.status='sent' AND t.sent_at >= ? AND t.sent_at < ? ORDER BY t.id", (a, b))
        return [dict(r) for r in rows if _within(r["sent_at"], lo, hi)]

    def replies_received_between(self, start: Any, end: Any) -> list[dict]:
        """Replies whose received_at is in [start, end). Read-only; returns
        no snippet or subject, only what a report needs."""
        lo, hi = _window(start, end)
        a, b = _coarse_bounds(lo, hi)
        rows = self._read(
            "SELECT id, lead_id, received_at, label FROM gc_agency_replies"
            " WHERE received_at >= ? AND received_at < ? ORDER BY id", (a, b))
        return [dict(r) for r in rows if _within(r["received_at"], lo, hi)]

    def list_deals(self, limit: int = 50000) -> list[dict]:
        """Every deal (oldest first), capped. Read-only."""
        cap = max(1, min(int(limit), 50000))
        return [dict(r) for r in self._read("SELECT * FROM gc_agency_deals ORDER BY id LIMIT ?",
                                            (cap,))]

    def metrics_days_between(self, first_day: Any, last_day: Any) -> list[dict]:
        """Stored daily metrics rows with first_day <= day <= last_day."""
        first, last = _first_last_day(first_day, last_day)
        rows = self._read("SELECT * FROM gc_agency_metrics_daily WHERE day >= ? AND day <= ?"
                          " ORDER BY day", (first, last))
        return [dict(r) for r in rows]


# --------------------------------------------------------------------------
# Supabase (PostgREST)
# --------------------------------------------------------------------------

_JSON = {"Content-Type": "application/json"}
_REPR = {"Content-Type": "application/json", "Prefer": "return=representation"}
_MINIMAL = {"Content-Type": "application/json", "Prefer": "return=minimal"}
_PAGE = 1000
_MAX_ROWS = 50000


def _refuse_browser_key(key: str) -> None:
    """Refuse keys meant for browsers. Only the service role may use this store."""
    if not key:
        return
    if key.startswith("sb_publishable_"):
        raise SupabaseNotConfigured("a publishable (browser) key cannot be used; use the service-role key")
    parts = key.split(".")
    if len(parts) != 3:
        return
    try:
        payload = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
    except (ValueError, TypeError):
        return
    if isinstance(payload, dict) and payload.get("role") in ("anon", "authenticated"):
        raise SupabaseNotConfigured("an anon/authenticated key cannot be used; use the service-role key")


def _in(values) -> str:
    return "in.(" + ",".join(values) + ")"


class SupabaseRevenueStore(SupabaseCoreStore):
    """PostgREST adapter for the six revenue tables and the funnel view.

    Service role only, HTTPS only, no fallback to browser credentials. Uses
    the same request path and error discipline as ``SupabaseAgencyStore``:
    HTTP errors raise ``httpx.HTTPStatusError`` (409 conflicts are translated
    where they carry business meaning), unexpected payloads raise RuntimeError.
    """

    def __init__(self, url: str | None = None, service_role_key: str | None = None,
                 client: Any | None = None, timeout_seconds: float = 5.0,
                 clock: Callable[[], datetime] | None = None):
        super().__init__(url=url, service_role_key=service_role_key,
                         timeout_seconds=timeout_seconds, client=client)
        _refuse_browser_key(self.key)
        self._clock = clock or _utc_now

    def _now(self) -> str:
        return _iso(self._clock())

    @staticmethod
    def _rows(response) -> list[dict]:
        rows = response.json()
        if not isinstance(rows, list):
            raise RuntimeError("Supabase returned an unexpected table response")
        return rows

    def _get(self, table: str, params: dict) -> list[dict]:
        return self._rows(self._request("GET", table, params=params))

    def _one(self, table: str, row_id: int) -> dict | None:
        rows = self._get(table, {"select": "*", "id": "eq." + str(row_id), "limit": "1"})
        return rows[0] if rows else None

    def _insert(self, table: str, payload: dict) -> dict:
        rows = self._rows(self._request("POST", table, headers=dict(_REPR), json=payload))
        if len(rows) != 1:
            raise RuntimeError(f"Supabase did not return the created {table} row")
        return rows[0]

    def _patch(self, table: str, filters: dict, payload: dict) -> list[dict]:
        return self._rows(self._request("PATCH", table, params=filters,
                                        headers=dict(_REPR), json=payload))

    def _select_all(self, table: str, params: dict) -> list[dict]:
        """Every matching row, 1,000 a page. Raises instead of silently
        returning a list truncated at ``_MAX_ROWS``."""
        out: list[dict] = []
        offset = 0
        while True:
            page = self._get(table, {**params, "limit": str(_PAGE), "offset": str(offset)})
            out.extend(page)
            if len(page) < _PAGE:
                return out
            offset += _PAGE
            if offset >= _MAX_ROWS:
                probe = self._get(table, {**params, "limit": "1", "offset": str(offset)})
                if probe:
                    raise RuntimeError(f"{table}: more than {_MAX_ROWS} rows match; refusing "
                                       "to work from a truncated list")
                return out

    def health(self) -> dict:
        self._request("GET", "gc_agency_sequences?select=id&limit=1")
        return {"configured": True, "reachable": True, "schema": "ghostcorp_revenue_v1"}

    # -- sequences ----------------------------------------------------------

    def _active_sequence(self, lead: int) -> dict | None:
        rows = self._get("gc_agency_sequences", {
            "select": "*", "lead_id": "eq." + str(lead), "status": "eq.active", "limit": "1"})
        return rows[0] if rows else None

    def start_sequence(self, lead_id: int) -> int:
        lead = _id(lead_id, "lead_id")
        existing = self._active_sequence(lead)
        if existing:
            return int(existing["id"])
        try:
            row = self._insert("gc_agency_sequences", {"lead_id": lead, "status": "active"})
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code != 409:
                raise
            existing = self._active_sequence(lead)  # lost a race to the unique index
            if not existing:
                raise
            return int(existing["id"])
        return int(row["id"])

    def stop_sequence(self, sequence_id: int, reason: str) -> bool:
        seq = _id(sequence_id, "sequence_id")
        why = _text(reason, "reason", 500, required=True)
        now = self._now()
        rows = self._patch("gc_agency_sequences",
                           {"id": "eq." + str(seq), "status": "eq.active"},
                           {"status": "stopped", "stop_reason": why, "updated_at": now})
        if not rows:
            return False
        self._request("PATCH", "gc_agency_touches",
                      params={"sequence_id": "eq." + str(seq), "status": _in(_IN_FLIGHT_TOUCH)},
                      headers=dict(_MINIMAL), json={"status": "cancelled", "updated_at": now})
        return True

    def stop_active_sequence_for_lead(self, lead_id: int, reason: str) -> int | None:
        """Stop the lead's active sequence (cancelling its unsent touches) and
        return its id, or None when the lead has no active sequence."""
        lead = _id(lead_id, "lead_id")
        why = _text(reason, "reason", 500, required=True)
        active = self._active_sequence(lead)
        if active is None or not self.stop_sequence(int(active["id"]), why):
            return None
        return int(active["id"])

    def sequence(self, sequence_id: int) -> dict | None:
        return self._one("gc_agency_sequences", _id(sequence_id, "sequence_id"))

    # -- touches ------------------------------------------------------------

    def save_draft(self, sequence_id: int, draft: Mapping[str, Any]) -> int:
        seq_id = _id(sequence_id, "sequence_id")
        fields = _draft_fields(draft)
        seq = self._one("gc_agency_sequences", seq_id)
        if seq is None:
            raise RevenueStoreError("sequence not found")
        if seq["status"] != "active":
            raise RevenueStoreError(f"sequence is {seq['status']}, not active")
        if draft.get("lead_id") is not None and _id(draft["lead_id"], "lead_id") != int(seq["lead_id"]):
            raise RevenueStoreError("draft lead_id does not match the sequence")
        try:
            row = self._insert("gc_agency_touches", {
                "sequence_id": seq_id, "status": "awaiting_approval", **fields})
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 409:
                raise RevenueStoreError(
                    "a touch with this number already exists in the sequence") from exc
            raise
        return int(row["id"])

    def touch(self, touch_id: int) -> dict | None:
        return self._one("gc_agency_touches", _id(touch_id, "touch_id"))

    def approve_touch(self, touch_id: int, approved_by: str,
                      postal_address: str | None = None) -> dict:
        """Approve an awaiting touch. With ``postal_address`` the stored body's
        footer must carry it (``""`` = not configured, which refuses)."""
        tid = _id(touch_id, "touch_id")
        who = _text(approved_by, "approved_by", 200, required=True)
        touch = self._one("gc_agency_touches", tid)
        if touch is None:
            raise RevenueStoreError("touch not found")
        if touch["status"] != "awaiting_approval":
            raise RevenueStoreError(
                f"only an awaiting_approval touch can be approved (status={touch['status']!r})")
        problem = _approval_problem(touch, postal_address)
        if problem:
            raise RevenueStoreError(f"touch is not compliant: {problem}")
        seq = self._one("gc_agency_sequences", int(touch["sequence_id"]))
        if seq is None or seq["status"] != "active":
            raise RevenueStoreError("sequence is not active")
        now = self._now()
        rows = self._patch(
            "gc_agency_touches",
            {"id": "eq." + str(tid), "status": "eq.awaiting_approval", "footer_present": "is.true"},
            {"status": "approved", "approved_by": who, "approved_at": now, "updated_at": now})
        if len(rows) != 1:
            raise RevenueStoreError("touch changed before it could be approved; reload and retry")
        return rows[0]

    def reject_touch(self, touch_id: int, reason: str) -> dict:
        tid = _id(touch_id, "touch_id")
        why = _text(reason, "reason", 400, required=True)
        touch = self._one("gc_agency_touches", tid)
        if touch is None:
            raise RevenueStoreError("touch not found")
        if touch["status"] not in ("awaiting_approval", "approved"):
            raise RevenueStoreError(
                f"only an unsent draft can be rejected (status={touch['status']!r})")
        # Two requests cannot be one transaction, so order them to fail
        # closed: stop the sequence FIRST (which also cancels its in-flight
        # touches, this one included). If a later request fails, the lead is
        # already stopped and nothing in the sequence can be approved or
        # planned again.
        self.stop_sequence(int(touch["sequence_id"]), f"{OWNER_REJECTED_PREFIX}: {why}")
        rows = self._patch(
            "gc_agency_touches",
            {"id": "eq." + str(tid), "status": _in(("awaiting_approval", "approved"))},
            {"status": "cancelled", "updated_at": self._now()})
        if rows:
            return rows[0]
        current = self._one("gc_agency_touches", tid)
        if current is not None and current["status"] == "cancelled":
            return current  # cancelled by stop_sequence above
        raise RevenueStoreError("touch changed before it could be rejected; reload and retry")

    def mark_sent(self, touch_id: int, provider_message_id: str) -> dict:
        """Record that an external sender sent an APPROVED touch. Sends nothing."""
        tid = _id(touch_id, "touch_id")
        pmid = _text(provider_message_id, "provider_message_id", 300, required=True)
        touch = self._one("gc_agency_touches", tid)
        if touch is None:
            raise RevenueStoreError("touch not found")
        if touch["status"] == "sent" and touch.get("provider_message_id") == pmid:
            return touch
        if touch["status"] != "approved":
            raise RevenueStoreError(
                f"only an approved touch can be marked sent (status={touch['status']!r})")
        now = self._now()
        try:
            rows = self._patch("gc_agency_touches",
                               {"id": "eq." + str(tid), "status": "eq.approved"},
                               {"status": "sent", "sent_at": now,
                                "provider_message_id": pmid, "updated_at": now})
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 409:
                raise RevenueStoreError(
                    "provider_message_id is already recorded on another touch") from exc
            raise
        if len(rows) != 1:
            raise RevenueStoreError("touch changed before it could be marked sent; reload and retry")
        if int(touch["touch_number"]) >= MAX_TOUCH_NUMBER:
            self._request("PATCH", "gc_agency_sequences",
                          params={"id": "eq." + str(touch["sequence_id"]), "status": "eq.active"},
                          headers=dict(_MINIMAL), json={"status": "completed", "updated_at": now})
        return rows[0]

    def list_touches(self, status: str | None = None, limit: int = 100) -> list[dict]:
        params = {"select": "*", "order": "id.asc", "limit": str(max(1, min(int(limit), 1000)))}
        if status is not None:
            if status not in TOUCH_STATUSES:
                raise RevenueStoreError(f"unknown touch status {status!r}")
            params["status"] = "eq." + status
        return self._get("gc_agency_touches", params)

    def touch_history_for_planner(self) -> list[dict]:
        sequences = {int(s["id"]): s for s in self._select_all(
            "gc_agency_sequences", {"select": "id,lead_id,status,stop_reason", "order": "id.asc"})}
        touches = self._select_all("gc_agency_touches", {
            "select": "id,sequence_id,touch_number,status,sent_at", "order": "id.asc"})
        out = []
        for t in touches:
            seq = sequences.get(int(t["sequence_id"]))
            if seq is not None:
                out.append(_planner_touch(t, seq))
        return out

    def blocked_lead_ids(self) -> set[int]:
        rows = self._select_all("gc_agency_sequences",
                                {"select": "lead_id,status", "order": "id.asc"})
        active = {int(r["lead_id"]) for r in rows if r["status"] == "active"}
        return {int(r["lead_id"]) for r in rows
                if r["status"] in ("stopped", "completed")} - active

    # -- replies ------------------------------------------------------------

    def record_reply(self, lead_id: int, from_addr: str, subject: str, snippet: str,
                     label: str, confidence: float | None) -> int:
        lead = _id(lead_id, "lead_id")
        conf = _confidence(confidence)
        clean_label = _text(label, "label", 40) or "unlabeled"
        row = self._insert("gc_agency_replies", {
            "lead_id": lead, "from_addr": _text(from_addr, "from_addr", 320).lower(),
            "subject": (subject or "")[:300], "snippet": (snippet or "")[:SNIPPET_MAX],
            "label": clean_label, "confidence": conf,
        })
        active = self._active_sequence(lead)
        if active:
            self.stop_sequence(int(active["id"]), "reply:" + planner_kind(clean_label))
        return int(row["id"])

    def replies_for_planner(self) -> list[dict]:
        rows = self._select_all("gc_agency_replies",
                                {"select": "lead_id,from_addr,label", "order": "id.asc"})
        return [_planner_reply(r) for r in rows]

    # -- deals and invoices -------------------------------------------------

    def upsert_deal(self, lead_id: int, stage: str, package: str, upfront: int,
                    monthly: int) -> int:
        lead = _id(lead_id, "lead_id")
        stg = _stage(stage)
        payload = {"stage": stg, "package": _text(package, "package", 120),
                   "upfront_usd": _nonneg(upfront, "upfront"),
                   "monthly_usd": _nonneg(monthly, "monthly")}
        now = self._now()
        open_rows = self._get("gc_agency_deals", {
            "select": "*", "lead_id": "eq." + str(lead), "stage": "not." + _in(("won", "lost")),
            "order": "id.desc", "limit": "1"})
        if open_rows:
            current = open_rows[0]
            if stg == "demo_booked" and not current.get("booked_at"):
                payload["booked_at"] = now
            if stg == "won" and not current.get("won_at"):
                payload["won_at"] = now
            rows = self._patch("gc_agency_deals", {"id": "eq." + str(current["id"])},
                               {**payload, "updated_at": now})
            if len(rows) != 1:
                raise RuntimeError("Supabase did not return the updated deal")
            return int(current["id"])
        if stg == "demo_booked":
            payload["booked_at"] = now
        if stg == "won":
            payload["won_at"] = now
        try:
            return int(self._insert("gc_agency_deals", {"lead_id": lead, **payload})["id"])
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code != 409:
                raise
            # Lost a race to gc_agency_deals_one_open_per_lead (migration
            # 20261226220000): another request opened the lead's deal first.
            # Return that deal unchanged rather than overwrite it.
            winner = self.open_deal_for_lead(lead)
            if not winner:
                raise
            return int(winner["id"])

    def deal(self, deal_id: int) -> dict | None:
        return self._one("gc_agency_deals", _id(deal_id, "deal_id"))

    def open_deal_for_lead(self, lead_id: int) -> dict | None:
        rows = self._get("gc_agency_deals", {
            "select": "*", "lead_id": "eq." + str(_id(lead_id, "lead_id")),
            "stage": "not." + _in(("won", "lost")), "order": "id.desc", "limit": "1"})
        return rows[0] if rows else None

    def open_deal_lead_ids(self) -> set[int]:
        rows = self._select_all("gc_agency_deals", {
            "select": "lead_id", "stage": "not." + _in(("won", "lost")), "order": "id.asc"})
        return {int(r["lead_id"]) for r in rows}

    def set_deal_stage(self, deal_id: int, stage: str, lost_reason: str = "") -> dict:
        did = _id(deal_id, "deal_id")
        stg = _stage(stage)
        reason = _text(lost_reason, "lost_reason", 500)
        current = self._one("gc_agency_deals", did)
        if current is None:
            raise RevenueStoreError("deal not found")
        now = self._now()
        payload = {"stage": stg, "lost_reason": reason if stg == "lost" else "", "updated_at": now}
        if stg == "demo_booked" and not current.get("booked_at"):
            payload["booked_at"] = now
        if stg == "won" and not current.get("won_at"):
            payload["won_at"] = now
        try:
            rows = self._patch("gc_agency_deals", {"id": "eq." + str(did)}, payload)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 409:  # the one-open-deal index
                raise RevenueStoreError(OPEN_DEAL_EXISTS) from exc
            raise
        if len(rows) != 1:
            raise RevenueStoreError("deal not found")
        return rows[0]

    def create_invoice_draft(self, deal_id: int, amount_usd: int) -> int:
        did = _id(deal_id, "deal_id")
        amount = _nonneg(amount_usd, "amount_usd")
        if self._one("gc_agency_deals", did) is None:
            raise RevenueStoreError("deal not found")
        return int(self._insert("gc_agency_invoices",
                                {"deal_id": did, "amount_usd": amount, "status": "draft"})["id"])

    def invoice(self, invoice_id: int) -> dict | None:
        return self._one("gc_agency_invoices", _id(invoice_id, "invoice_id"))

    def invoices_for_deal(self, deal_id: int) -> list[dict]:
        return self._get("gc_agency_invoices", {
            "select": "*", "deal_id": "eq." + str(_id(deal_id, "deal_id")),
            "order": "id.asc", "limit": "1000"})

    def mark_invoice_paid(self, invoice_id: int, provider: str, provider_ref: str,
                          paid_at: Any) -> dict:
        """Record a provider's payment confirmation. Charges nothing.
        Idempotent on (provider, provider_ref)."""
        iid = _id(invoice_id, "invoice_id")
        prov = _text(provider, "provider", 40, required=True).lower()
        ref = _text(provider_ref, "provider_ref", 300, required=True)
        when = _iso(paid_at, "paid_at")

        def by_ref() -> dict | None:
            rows = self._get("gc_agency_invoices", {
                "select": "*", "provider": "eq." + prov, "provider_ref": "eq." + ref, "limit": "1"})
            return rows[0] if rows else None

        def replay(existing: dict) -> dict | None:
            if int(existing["id"]) != iid:
                raise RevenueStoreError("this provider reference is already recorded on another invoice")
            if existing["status"] == "paid":
                return {"invoice": existing, "already_paid": True}
            return None

        existing = by_ref()
        if existing is not None:
            result = replay(existing)
            if result:
                return result
        inv = self._one("gc_agency_invoices", iid)
        if inv is None:
            raise RevenueStoreError("invoice not found")
        if inv["status"] == "paid":
            raise RevenueStoreError("invoice is already paid under a different provider reference")
        if inv["status"] == "void":
            raise RevenueStoreError("a void invoice cannot be marked paid")
        try:
            rows = self._patch("gc_agency_invoices",
                               {"id": "eq." + str(iid), "status": _in(("draft", "sent"))},
                               {"status": "paid", "paid_at": when, "provider": prov,
                                "provider_ref": ref, "updated_at": self._now()})
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code != 409:
                raise
            existing = by_ref()  # a concurrent webhook won the unique index
            result = replay(existing) if existing else None
            if result:
                return result
            raise
        if len(rows) != 1:
            raise RevenueStoreError("invoice changed before it could be marked paid; reload and retry")
        return {"invoice": rows[0], "already_paid": False}

    # -- metrics ------------------------------------------------------------

    def upsert_metrics_day(self, row: Mapping[str, Any]) -> dict:
        clean = _metrics_row(row)
        clean["updated_at"] = self._now()
        rows = self._rows(self._request(
            "POST", "gc_agency_metrics_daily", params={"on_conflict": "day"},
            headers={**_JSON, "Prefer": "resolution=merge-duplicates,return=representation"},
            json=clean))
        if len(rows) != 1:
            raise RuntimeError("Supabase did not return the metrics row")
        return rows[0]

    def latest_metrics_day(self) -> dict | None:
        rows = self._get("gc_agency_metrics_daily", {
            "select": "*", "order": "updated_at.desc,day.desc", "limit": "1"})
        return rows[0] if rows else None

    def funnel(self) -> list[dict]:
        rows = self._get("gc_agency_funnel", {"select": "stage,stage_order,deal_count",
                                              "order": "stage_order.asc"})
        return [{"stage": r["stage"], "stage_order": int(r["stage_order"]),
                 "deal_count": int(r["deal_count"])} for r in rows]

    # -- reporting reads (date-ranged, read-only) ---------------------------
    # The lower bound is filtered by PostgREST (gte on a timestamptz); the
    # upper bound and the exact half-open window are applied in Python, which
    # keeps the query syntax to single-column filters.

    def sent_touches_between(self, start: Any, end: Any) -> list[dict]:
        lo, hi = _window(start, end)
        touches = self._select_all("gc_agency_touches", {
            "select": "id,sequence_id,touch_number,status,sent_at", "status": "eq.sent",
            "sent_at": "gte." + _utc_z(lo), "order": "id.asc"})
        touches = [t for t in touches if _within(t.get("sent_at"), lo, hi)]
        if not touches:
            return []
        seq_ids = sorted({int(t["sequence_id"]) for t in touches})
        leads: dict[int, int] = {}
        for i in range(0, len(seq_ids), 200):
            chunk = [str(x) for x in seq_ids[i:i + 200]]
            for row in self._get("gc_agency_sequences", {
                    "select": "id,lead_id", "id": _in(chunk), "limit": str(len(chunk))}):
                leads[int(row["id"])] = int(row["lead_id"])
        return [{**t, "lead_id": leads.get(int(t["sequence_id"]))} for t in touches]

    def replies_received_between(self, start: Any, end: Any) -> list[dict]:
        lo, hi = _window(start, end)
        rows = self._select_all("gc_agency_replies", {
            "select": "id,lead_id,received_at,label",
            "received_at": "gte." + _utc_z(lo), "order": "id.asc"})
        return [r for r in rows if _within(r.get("received_at"), lo, hi)]

    def list_deals(self, limit: int = 50000) -> list[dict]:
        cap = max(1, min(int(limit), 50000))
        return self._select_all("gc_agency_deals", {"select": "*", "order": "id.asc"})[:cap]

    def metrics_days_between(self, first_day: Any, last_day: Any) -> list[dict]:
        first, last = _first_last_day(first_day, last_day)
        rows = self._select_all("gc_agency_metrics_daily", {
            "select": "*", "day": "gte." + first, "order": "day.asc"})
        return [r for r in rows if first <= str(r.get("day", ""))[:10] <= last]
