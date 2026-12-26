"""One persistent revenue pipeline over ``revenue_store`` — drafts, approvals,
reply ingest, deals, invoices and the sending-health brake.

This module joins the separately tested pieces (``outreach_sequencer``,
``reply_triage``, ``gmail_bridge``, ``deal_pipeline``, ``revenue_metrics``,
``revenue_store``) so that outreach drafts live in ``gc_agency_touches`` (in
Supabase when configured, otherwise in local SQLite) instead of a parallel
queue table.

What this module does NOT do:
- It never sends email or any other message. Approving a touch records a
  decision. ``gmail_draft_payload`` returns a payload for the owner's own
  tooling to create a Gmail DRAFT; nothing here calls Gmail.
- It never charges or collects money. Invoice drafts carry no checkout.
- It never contacts a lead.

Pipeline state keeps what the original revenue tables have no columns for:
the content hash taken when a draft was queued, the approval hash pinned when
it was approved, the Gmail thread of a touch the owner recorded as sent,
processed Gmail message ids, and pause/resume events. Two stores share one
interface:

- ``PipelineState`` (default): local SQLite at ``AGENCY_DB_PATH``.
- ``pipeline_state.SupabasePipelineState``: the same facts in Supabase, used
  only when the revenue store is Supabase AND
  ``GHOSTCORP_PIPELINE_STATE_BACKEND=supabase`` (needs migration
  ``20261226200000_revenue_pipeline_state.sql``, NOT applied live yet). It
  fails closed when its tables are missing; it never falls back to SQLite.

If local state is missing (for example a host with an ephemeral disk), the
pipeline fails closed: approval needs the hash the owner reviewed, an approved
touch without a pinned approval hash is not sendable, and a pause derived from
the latest metrics row stays on until the owner resumes. Approval hashes and
Gmail thread ids are write-once in both stores.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

from . import deal_pipeline, gmail_bridge, outreach_sequencer as seq, reply_triage, revenue_metrics
from .approval_queue import (DraftConflict, DraftInvalid, DraftNotFound, STATUS_APPROVED,
                             STATUS_PENDING, STATUS_REJECTED, content_hash)
from .revenue_store import OWNER_REJECTED_PREFIX, RevenueStoreError
from .pipeline_state import PipelineStateConflict, PipelineStateUnavailable, SupabasePipelineState

__all__ = ["PipelineState", "StoreApprovalQueue", "SendingPaused", "pause_state", "health_window",
           "build_pipeline_state", "PipelineStateConflict", "PipelineStateUnavailable",
           "ingest_replies", "footer_from_body", "configured_sender", "SNIPPET_CHARS"]

SNIPPET_CHARS = 500
_FOOTER_MARK = "\n\n--\n"


class SendingPaused(RuntimeError):
    """The latest metrics rollup asked to pause sending and nobody resumed."""

    def __init__(self, state: dict):
        super().__init__("outreach is paused by sending-health flags; the owner must resume it")
        self.state = state


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def footer_from_body(body: str) -> str:
    """Recover the compliance footer that ``render_touch`` appended to a body.

    The touch tables keep no separate footer column; ``render_touch`` writes
    ``f"{text}\\n\\n{footer}"`` and every footer starts with ``--``."""
    body = body or ""
    cut = body.rfind(_FOOTER_MARK)
    return body[cut + 2:] if cut >= 0 else ""


def configured_sender(settings) -> dict | None:
    """Sender details from settings, or None when either field is unset."""
    name = (getattr(settings, "sender_business_name", "") or "").strip()
    address = (getattr(settings, "sender_postal_address", "") or "").strip()
    if not name or not address:
        return None
    return {"business_name": name, "postal_address": address}


# --------------------------------------------------------------------------
# Local pipeline state
# --------------------------------------------------------------------------

_STATE_SCHEMA = """
CREATE TABLE IF NOT EXISTS gc_pipeline_touch_meta (
    touch_id INTEGER PRIMARY KEY,
    lead_id INTEGER NOT NULL,
    email TEXT NOT NULL DEFAULT '',
    prospect_key TEXT NOT NULL DEFAULT '',
    planned_for TEXT NOT NULL DEFAULT '',
    quality_flags TEXT NOT NULL DEFAULT '[]',
    content_hash TEXT NOT NULL DEFAULT '',
    approval_hash TEXT NOT NULL DEFAULT '',
    thread_id TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS gc_pipeline_touch_meta_planned_idx
    ON gc_pipeline_touch_meta(planned_for);
CREATE TABLE IF NOT EXISTS gc_pipeline_processed_messages (
    message_id TEXT PRIMARY KEY,
    lead_id INTEGER,
    label TEXT NOT NULL DEFAULT '',
    reply_id INTEGER,
    processed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS gc_pipeline_control (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    action TEXT NOT NULL CHECK (action IN ('pause','resume')),
    actor TEXT NOT NULL DEFAULT '',
    metrics_day TEXT NOT NULL DEFAULT '',
    metrics_updated_at TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
"""


def _id_chunks(values, size: int = 500):
    unique = sorted({str(v) for v in (values or ()) if str(v or "").strip()})
    for i in range(0, len(unique), size):
        yield unique[i:i + size]


class PipelineState:
    """Small local SQLite side-store; see the module docstring for why."""

    def __init__(self, db_path: str, clock: Callable[[], str] | None = None):
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._clock = clock or _utc_now
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(db_path, check_same_thread=False, timeout=30,
                                    isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA busy_timeout=30000")
        self.conn.executescript(_STATE_SCHEMA)

    def _exec(self, sql: str, params: tuple = ()) -> None:
        with self._lock:
            self.conn.execute(sql, params)

    def _all(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        # Fetch while still holding the lock: the connection is shared across
        # request threads, so a cursor must not be read after release.
        with self._lock:
            return self.conn.execute(sql, params).fetchall()

    def _one(self, sql: str, params: tuple = ()) -> sqlite3.Row | None:
        rows = self._all(sql, params)
        return rows[0] if rows else None

    # -- touch metadata ---------------------------------------------------

    def save_touch_meta(self, touch_id: int, draft: dict) -> None:
        self._exec(
            "INSERT INTO gc_pipeline_touch_meta (touch_id, lead_id, email, prospect_key,"
            " planned_for, quality_flags, content_hash, created_at) VALUES (?,?,?,?,?,?,?,?)"
            " ON CONFLICT(touch_id) DO UPDATE SET lead_id=excluded.lead_id, email=excluded.email,"
            " prospect_key=excluded.prospect_key, planned_for=excluded.planned_for,"
            " quality_flags=excluded.quality_flags, content_hash=excluded.content_hash",
            (int(touch_id), int(draft["lead_id"]), str(draft.get("email") or ""),
             str(draft.get("prospect_key") or ""), str(draft.get("planned_for") or ""),
             json.dumps(list(draft.get("quality_flags") or [])), content_hash(draft),
             self._clock()))

    def touch_meta(self, touch_id: int) -> dict | None:
        row = self._one("SELECT * FROM gc_pipeline_touch_meta WHERE touch_id=?",
                        (int(touch_id),))
        if row is None:
            return None
        out = dict(row)
        out["quality_flags"] = json.loads(out["quality_flags"] or "[]")
        return out

    def _write_once(self, touch_id: int, column: str, value: str, what: str) -> None:
        """Set ``column`` once. No metadata row: no-op (as before). The same
        value again: no-op. A different value: ``PipelineStateConflict``."""
        if not value:
            raise ValueError(f"{what} is required")
        tid = int(touch_id)
        with self._lock:
            cur = self.conn.execute(
                f"UPDATE gc_pipeline_touch_meta SET {column}=? WHERE touch_id=? AND {column}=''",
                (value, tid))
            if cur.rowcount:
                return
            row = self.conn.execute(
                f"SELECT {column} FROM gc_pipeline_touch_meta WHERE touch_id=?", (tid,)).fetchone()
        if row is not None and row[0] != value:
            raise PipelineStateConflict(f"touch #{tid} already has a different {what} recorded")

    def pin_approval(self, touch_id: int, approval_hash: str) -> None:
        self._write_once(touch_id, "approval_hash", approval_hash, "approval hash")

    def record_thread(self, touch_id: int, thread_id: str) -> None:
        self._write_once(touch_id, "thread_id", thread_id, "Gmail thread id")

    def sent_threads(self, thread_ids=None) -> list[dict]:
        """Recorded Gmail threads; with ``thread_ids`` only those threads."""
        if thread_ids is None:
            rows = self._all("SELECT lead_id, thread_id FROM gc_pipeline_touch_meta"
                             " WHERE thread_id <> ''")
            return [dict(r) for r in rows]
        out: list[dict] = []
        for chunk in _id_chunks(thread_ids):
            marks = ",".join("?" * len(chunk))
            out.extend(dict(r) for r in self._all(
                "SELECT lead_id, thread_id FROM gc_pipeline_touch_meta"
                f" WHERE thread_id <> '' AND thread_id IN ({marks})", tuple(chunk)))
        return out

    def queued_on(self, day: str) -> int:
        row = self._one("SELECT COUNT(*) AS n FROM gc_pipeline_touch_meta WHERE planned_for=?",
                         (day,))
        return int(row["n"])

    # -- processed Gmail messages ------------------------------------------

    def processed_ids(self) -> set[str]:
        return {r["message_id"] for r in
                self._all("SELECT message_id FROM gc_pipeline_processed_messages")}

    def processed_among(self, message_ids) -> set[str]:
        """Which of these message ids were already processed."""
        found: set[str] = set()
        for chunk in _id_chunks(message_ids):
            marks = ",".join("?" * len(chunk))
            found |= {r["message_id"] for r in self._all(
                "SELECT message_id FROM gc_pipeline_processed_messages"
                f" WHERE message_id IN ({marks})", tuple(chunk))}
        return found

    def mark_processed(self, message_id: str, lead_id, label: str, reply_id) -> None:
        self._exec(
            "INSERT OR IGNORE INTO gc_pipeline_processed_messages (message_id, lead_id, label,"
            " reply_id, processed_at) VALUES (?,?,?,?,?)",
            (message_id, lead_id, label, reply_id, self._clock()))

    # -- pause / resume ------------------------------------------------------

    def record_control(self, action: str, actor: str, metrics: dict | None, detail: str = "") -> None:
        metrics = metrics or {}
        self._exec(
            "INSERT INTO gc_pipeline_control (action, actor, metrics_day, metrics_updated_at,"
            " detail, created_at) VALUES (?,?,?,?,?,?)",
            (action, actor, str(metrics.get("day") or ""), str(metrics.get("updated_at") or ""),
             detail[:2000], self._clock()))

    def last_control(self) -> dict | None:
        row = self._one("SELECT * FROM gc_pipeline_control ORDER BY id DESC LIMIT 1")
        return dict(row) if row else None

    def last_resume(self) -> dict | None:
        row = self._one("SELECT * FROM gc_pipeline_control WHERE action='resume'"
                        " ORDER BY id DESC LIMIT 1")
        return dict(row) if row else None

    def resume_acknowledges(self, metrics: dict) -> bool:
        row = self._one(
            "SELECT 1 FROM gc_pipeline_control WHERE action='resume' AND metrics_day=?"
            " AND metrics_updated_at=?",
            (str(metrics.get("day") or ""), str(metrics.get("updated_at") or "")))
        return row is not None


PIPELINE_STATE_BACKENDS = ("sqlite", "supabase")


def build_pipeline_state(cfg, revenue_store, revenue_backend: str):
    """Pick the pipeline-state store. Returns ``(state, backend_name)``.

    ``GHOSTCORP_PIPELINE_STATE_BACKEND`` (``cfg.pipeline_state_backend``):
    ``sqlite`` (default) keeps local state at ``cfg.db_path``; ``supabase``
    uses ``SupabasePipelineState`` with the revenue store's own Supabase
    credentials and requires the revenue store to be Supabase. Anything else,
    or ``supabase`` without a Supabase revenue store, refuses to start rather
    than silently keep state somewhere the owner did not choose. Constructing
    makes no request; the first use checks the schema and fails closed."""
    choice = (getattr(cfg, "pipeline_state_backend", "") or "sqlite").strip().lower()
    if choice not in PIPELINE_STATE_BACKENDS:
        raise RuntimeError("GHOSTCORP_PIPELINE_STATE_BACKEND must be sqlite or supabase")
    if choice == "sqlite":
        return PipelineState(cfg.db_path), "sqlite"
    if revenue_backend != "supabase":
        raise RuntimeError(
            "GHOSTCORP_PIPELINE_STATE_BACKEND=supabase needs the Supabase revenue store "
            "(REVENUE_STORE_BACKEND=supabase with SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY)")
    return SupabasePipelineState(url=revenue_store.url,
                                 service_role_key=revenue_store.key), "supabase"


HEALTH_WINDOW_DAYS = 7
_WINDOW_COUNTERS = ("emails_sent", "replies", "positive_replies", "bounces", "opt_outs")


def _as_date(value) -> date | None:
    text = "" if value is None else str(value).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _same_instant(a, b) -> bool:
    """True when two stored timestamps name the same instant (formats differ
    between SQLite text and PostgREST timestamptz)."""
    if str(a or "") == str(b or ""):
        return True
    try:
        da = datetime.fromisoformat(str(a).replace("Z", "+00:00"))
        db = datetime.fromisoformat(str(b).replace("Z", "+00:00"))
    except ValueError:
        return False
    if da.tzinfo is None:
        da = da.replace(tzinfo=timezone.utc)
    if db.tzinfo is None:
        db = db.replace(tzinfo=timezone.utc)
    return da == db


def _last_resume(state) -> dict | None:
    getter = getattr(state, "last_resume", None)
    if getter is not None:
        return getter()
    last = state.last_control()
    return last if last and last.get("action") == "resume" else None


def health_window(revenue_store, state, end_day=None, *, latest: dict | None = None) -> dict:
    """Sending health over the trailing ``HEALTH_WINDOW_DAYS`` local days.

    Per-day flags miss opt-outs and bounces that arrive on days with no sends
    (a weekend): a day with 0 sends never flags. Here sends and replies are
    summed over the whole window, while opt-outs and bounces count only the
    days a resume has not acknowledged yet: days after the day the latest
    resume acknowledged, plus that day itself when its row was rolled up again
    after the resume. So a reviewed-and-resumed spike does not pause again
    every day for a week, but new opt-outs on a zero-send day still pause."""
    if end_day is None:
        end_day = seq.local_today()
    end = _as_date(end_day) or seq.local_today()
    latest_day = _as_date((latest or {}).get("day"))
    if latest_day and latest_day > end:
        end = latest_day
    first = end.fromordinal(end.toordinal() - (HEALTH_WINDOW_DAYS - 1))
    reader = getattr(revenue_store, "metrics_days_between", None)
    if reader is not None:
        rows = reader(first.isoformat(), end.isoformat())
    else:  # a store without ranged reads: the latest row, if inside the window
        rows = [latest] if latest and latest_day and first <= latest_day <= end else []
    resume = _last_resume(state)
    ack_day = _as_date((resume or {}).get("metrics_day"))
    ack_updated = (resume or {}).get("metrics_updated_at") or ""
    totals = {key: 0 for key in _WINDOW_COUNTERS}
    for row in rows:
        day = _as_date(row.get("day"))
        for key in ("emails_sent", "replies", "positive_replies"):
            totals[key] += int(row.get(key) or 0)
        acknowledged = ack_day is not None and day is not None and (
            day < ack_day or (day == ack_day and _same_instant(row.get("updated_at"), ack_updated)))
        if not acknowledged:
            totals["bounces"] += int(row.get("bounces") or 0)
            totals["opt_outs"] += int(row.get("opt_outs") or 0)
    flags = revenue_metrics.health_flags(totals)
    return {
        "first_day": first.isoformat(),
        "last_day": end.isoformat(),
        "days": HEALTH_WINDOW_DAYS,
        "totals": totals,
        "flags": flags,
        "should_pause": revenue_metrics.should_pause_sending(flags),
        "acknowledged_through": ack_day.isoformat() if ack_day else None,
    }


def pause_state(revenue_store, state: PipelineState, today=None) -> dict:
    """Whether queueing is paused by sending health.

    Paused when the last pause/resume event is a pause, or when the trailing
    7-day window (``health_window``) or the latest metrics row's own flags ask
    to pause and no resume acknowledged that exact latest row (so losing local
    state never silently clears a pause). ``health_flags`` stays the latest
    row's per-day flags, for display; ``window`` holds the 7-day decision."""
    latest = revenue_store.latest_metrics_day()
    flags = revenue_metrics.health_flags(latest) if latest else []
    window = health_window(revenue_store, state, today, latest=latest)
    wants_pause = revenue_metrics.should_pause_sending(flags) or window["should_pause"]
    derived = bool(latest) and wants_pause and not state.resume_acknowledges(latest)
    last = state.last_control()
    recorded = bool(last) and last["action"] == "pause"
    return {
        "paused": derived or recorded,
        "health_flags": flags,
        "window": window,
        "window_flags": window["flags"],
        "latest_metrics_day": (latest or {}).get("day"),
        "last_event": last,
    }


# --------------------------------------------------------------------------
# Approval queue persisted through revenue_store
# --------------------------------------------------------------------------

def _store_error(exc: RevenueStoreError) -> Exception:
    text = str(exc)
    if "not found" in text:
        return DraftNotFound(text)
    if text.startswith(("only an", "sequence is", "touch changed", "a touch with")):
        return DraftConflict(text)
    return DraftInvalid(text)


class StoreApprovalQueue:
    """Same interface and route shapes as ``approval_queue.ApprovalQueue``,
    but drafts are rows in ``gc_agency_touches`` via ``revenue_store``.

    ``agency_store`` is a zero-argument callable returning the lead store, so
    the current ``main.store`` is used at call time."""

    def __init__(self, revenue_store, state: PipelineState, agency_store: Callable[[], Any],
                 postal_address: Callable[[], str] | None = None):
        self.revenue_store = revenue_store
        self.state = state
        self._agency = agency_store
        # Returns the configured sender postal address at call time. When set,
        # approval and the send-time checks require it in the draft's footer;
        # an empty value (not configured) refuses approval.
        self._postal_address = postal_address
        # Serializes check-then-act decisions on this host (status check,
        # store write, hash pin). The store itself still refuses a second
        # decision, which is what protects multi-host deployments.
        self._decide_lock = threading.RLock()

    # -- helpers ----------------------------------------------------------

    def postal_address(self) -> str | None:
        return None if self._postal_address is None else (self._postal_address() or "")

    def _lead(self, lead_id: int) -> dict:
        try:
            return self._agency().lead(int(lead_id)) or {}
        except Exception:  # noqa: BLE001 - a lead lookup failure falls back to the queued values
            return {}

    def _reconstruct(self, touch: dict) -> tuple[dict, dict, dict | None]:
        """Return (draft, sequence, meta) for a stored touch."""
        sequence = self.revenue_store.sequence(int(touch["sequence_id"])) or {}
        meta = self.state.touch_meta(int(touch["id"]))
        lead_id = int(sequence.get("lead_id") or (meta or {}).get("lead_id") or 0)
        lead = self._lead(lead_id) if lead_id else {}
        body = touch.get("body") or ""
        draft = {
            "lead_id": lead_id,
            "email": ((lead.get("email") or "").strip().lower()
                      or (meta or {}).get("email") or ""),
            "prospect_key": ((meta or {}).get("prospect_key")
                             or (lead.get("prospect_key") or "").strip()),
            "touch_number": int(touch["touch_number"]),
            "planned_for": (meta or {}).get("planned_for", ""),
            "status": STATUS_PENDING,
            "quality_flags": (meta or {}).get("quality_flags", []),
            "subject": touch.get("subject") or "",
            "body": body,
            "footer": footer_from_body(body),
        }
        return draft, sequence, meta

    @staticmethod
    def _public_status(touch: dict, sequence: dict) -> str:
        status = touch["status"]
        if status == "cancelled" and str(sequence.get("stop_reason") or "").startswith(
                OWNER_REJECTED_PREFIX):
            return STATUS_REJECTED
        return status

    def _public(self, touch: dict) -> dict:
        draft, sequence, meta = self._reconstruct(touch)
        status = self._public_status(touch, sequence)
        current = content_hash(draft)
        if meta is None or not meta.get("content_hash"):
            integrity = "unverified"
        elif meta["content_hash"] == current:
            integrity = "ok"
        else:
            integrity = "changed_since_queued"
        reason = ""
        if status == STATUS_REJECTED:
            reason = str(sequence.get("stop_reason") or "")[len(OWNER_REJECTED_PREFIX):].lstrip(": ")
        return {
            "id": int(touch["id"]),
            "status": status,
            "lead_id": draft["lead_id"],
            "email": draft["email"],
            "touch_number": draft["touch_number"],
            "planned_for": draft["planned_for"],
            "subject": draft["subject"],
            "body": draft["body"],
            "footer": draft["footer"],
            "quality_flags": list(draft["quality_flags"] or []),
            "content_hash": current,
            "integrity": integrity,
            "approved_by": touch.get("approved_by") or "",
            "approved_at": touch.get("approved_at") or "",
            "rejected_reason": reason,
            "rejected_at": touch.get("updated_at") if status == STATUS_REJECTED else "",
            "created_at": touch.get("created_at") or "",
        }

    def open_deal_problem(self, lead_id: int) -> str:
        """'' unless the lead has an open deal, in which case a cold touch must
        not be approved or sent (the lead is warm; answer it as a deal)."""
        if not lead_id:
            return ""
        open_deal = getattr(self.revenue_store, "open_deal_for_lead", None)
        deal = open_deal(int(lead_id)) if open_deal is not None else None
        if deal:
            return (f"lead #{int(lead_id)} has an open deal #{deal['id']} ({deal.get('stage')}); "
                    "cold touches are not sent to it; reject this touch")
        return ""

    def _refuse_if_open_deal(self, lead_id: int, draft_id: int) -> None:
        problem = self.open_deal_problem(lead_id)
        if problem:
            raise DraftConflict(f"draft #{int(draft_id)} cannot be approved: {problem}")

    def _touch(self, touch_id: int) -> dict:
        try:
            touch = self.revenue_store.touch(int(touch_id))
        except RevenueStoreError as exc:
            raise DraftNotFound(f"draft #{touch_id} not found") from exc
        if not touch:
            raise DraftNotFound(f"draft #{touch_id} not found")
        return touch

    # -- writes -----------------------------------------------------------

    def enqueue_drafts(self, drafts: Iterable[dict], now=None) -> dict:
        drafts = list(drafts or ())
        for d in drafts:
            if d.get("status") != STATUS_PENDING:
                raise DraftInvalid("only awaiting_approval drafts can be queued")
            if not (d.get("email") and d.get("subject") and d.get("body") and d.get("footer")):
                raise DraftInvalid("draft is missing email, subject, body or footer")
            try:
                if int(d.get("touch_number")) not in (1, 2, 3):
                    raise ValueError
                if int(d.get("lead_id")) <= 0:
                    raise ValueError
            except (TypeError, ValueError) as exc:
                raise DraftInvalid("draft has no valid lead_id or touch_number") from exc
        blocked = self.revenue_store.blocked_lead_ids()
        enqueued, skipped = [], []
        for d in drafts:
            stored = dict(d)
            stored["email"] = str(d["email"]).strip().lower()
            lead_id, touch = int(d["lead_id"]), int(d["touch_number"])
            if lead_id in blocked:
                skipped.append({"email": stored["email"], "touch_number": touch,
                                "reason": "lead's sequence is stopped or complete"})
                continue
            try:
                sequence_id = self.revenue_store.start_sequence(lead_id)
                touch_id = self.revenue_store.save_draft(sequence_id, stored)
            except RevenueStoreError as exc:
                skipped.append({"email": stored["email"], "touch_number": touch,
                                "reason": str(exc)})
                continue
            self.state.save_touch_meta(touch_id, stored)
            enqueued.append(touch_id)
        return {"enqueued": enqueued, "skipped": skipped}

    def approve(self, draft_id: int, approved_by: str, expected_hash: str | None = None,
                now=None) -> dict:
        with self._decide_lock:
            return self._approve(draft_id, approved_by, expected_hash, now)

    def reject(self, draft_id: int, reason: str, now=None) -> dict:
        with self._decide_lock:
            return self._reject(draft_id, reason, now)

    def mark_sent(self, touch_id: int, provider_message_id: str, thread_id: str = "") -> dict:
        """RECORD that the owner already sent an approved touch from Gmail."""
        with self._decide_lock:
            return self._mark_sent(touch_id, provider_message_id, thread_id)

    def _approve(self, draft_id: int, approved_by: str, expected_hash: str | None,
                 now=None) -> dict:
        """Approve a pending touch.

        The approval hash is pinned in pipeline state BEFORE the store records
        the approval, so a pipeline-state failure (``PipelineStateUnavailable``)
        leaves the touch pending rather than approved without a hash. A touch
        that is already approved but has no pinned hash (approved by an older
        host, or before pinning existed) can be repaired by approving it again
        with the content hash the owner reviewed: the hash is pinned and the
        store's approval is left as it is."""
        who = (approved_by or "").strip()
        if not who:
            raise DraftInvalid("approved_by is required")
        if not expected_hash:
            raise DraftInvalid("expected_hash (the content hash you reviewed) is required")
        touch = self._touch(draft_id)
        draft, sequence, meta = self._reconstruct(touch)
        status = self._public_status(touch, sequence)
        repin = (status == STATUS_APPROVED and touch["status"] == STATUS_APPROVED
                 and not (meta or {}).get("approval_hash"))
        if status != STATUS_PENDING and not repin:
            raise DraftConflict(f"draft #{draft_id} is already {status}")
        self._refuse_if_open_deal(draft["lead_id"], draft_id)
        current = content_hash(draft)
        if meta and meta.get("content_hash") and current != meta["content_hash"]:
            raise DraftConflict("draft content changed since it was queued; re-plan it")
        if expected_hash != current:
            raise DraftConflict("draft differs from the version you reviewed; reload and review again")
        address = self.postal_address()
        try:
            approved = seq.record_approval(
                draft, (touch.get("approved_by") or who) if repin else who, now,
                postal_address=address)
        except seq.ApprovalError as exc:
            raise DraftInvalid(str(exc)) from exc
        if meta is None:
            self.state.save_touch_meta(int(draft_id), draft)
        # Pin first: if this raises, nothing was approved.
        self.state.pin_approval(int(draft_id), approved["approval_hash"])
        if repin:
            approved["approved_by"] = touch.get("approved_by") or ""
            approved["approved_at"] = touch.get("approved_at") or ""
            approved["queue_id"] = int(draft_id)
            approved["repinned"] = True
            return approved
        try:
            row = self.revenue_store.approve_touch(int(draft_id), who, postal_address=address)
        except RevenueStoreError as exc:
            # The touch stays pending. Its pinned hash is the hash of this
            # exact content, so a later approval pins the same value (no-op).
            raise _store_error(exc) from exc
        approved["approved_at"] = row.get("approved_at") or approved.get("approved_at")
        approved["queue_id"] = int(draft_id)
        return approved

    def _reject(self, draft_id: int, reason: str, now=None) -> dict:
        why = (reason or "").strip()
        if not why:
            raise DraftInvalid("a rejection reason is required")
        touch = self._touch(draft_id)
        sequence = self.revenue_store.sequence(int(touch["sequence_id"])) or {}
        status = self._public_status(touch, sequence)
        if status != STATUS_PENDING:
            raise DraftConflict(f"draft #{draft_id} is already {status}")
        try:
            self.revenue_store.reject_touch(int(draft_id), why)
        except RevenueStoreError as exc:
            raise _store_error(exc) from exc
        return self.get(draft_id)

    def _mark_sent(self, touch_id: int, provider_message_id: str, thread_id: str = "") -> dict:
        self._touch(touch_id)
        try:
            row = self.revenue_store.mark_sent(int(touch_id), provider_message_id)
        except RevenueStoreError as exc:
            raise _store_error(exc) from exc
        if thread_id:
            if self.state.touch_meta(int(touch_id)) is None:
                draft, _, _ = self._reconstruct(row)
                self.state.save_touch_meta(int(touch_id), draft)
            self.state.record_thread(int(touch_id), thread_id)
        return self.get(touch_id)

    # -- reads ------------------------------------------------------------

    def get(self, draft_id: int) -> dict:
        return self._public(self._touch(draft_id))

    def list_pending(self, limit: int = 500) -> list[dict]:
        rows = self.revenue_store.list_touches(STATUS_PENDING, limit=min(int(limit), 1000))
        return [self._public(t) for t in rows]

    def approved_draft(self, touch_id: int) -> dict:
        """The approved draft with its pinned approval hash, for assert_sendable."""
        touch = self._touch(touch_id)
        if touch["status"] != STATUS_APPROVED:
            raise DraftConflict(f"draft #{touch_id} is {touch['status']}, not approved")
        draft, _, meta = self._reconstruct(touch)
        draft.update({
            "status": STATUS_APPROVED,
            "approved_by": touch.get("approved_by") or "",
            "approved_at": touch.get("approved_at") or "",
            # Empty when this host never pinned it: assert_sendable then refuses.
            "approval_hash": (meta or {}).get("approval_hash") or "",
            "queue_id": int(touch["id"]),
        })
        return draft

    def approved_export(self, suppressions=None, known_bounces: Iterable[str] = (),
                        checks_for: Callable[[list[dict]], tuple[Any, Iterable[str]]] | None = None
                        ) -> list[dict]:
        """Approved drafts with a send-time verdict for each.

        ``checks_for``, when given, receives the approved drafts and returns
        ``(suppressions, known_bounces)`` built for exactly those recipients;
        it replaces the two plain arguments."""
        drafts = [self.approved_draft(int(t["id"]))
                  for t in self.revenue_store.list_touches(STATUS_APPROVED, limit=1000)]
        if checks_for is not None:
            suppressions, known_bounces = checks_for(drafts)
        bounces = list(known_bounces)
        out = []
        for draft in drafts:
            try:
                if not draft["approval_hash"]:
                    raise seq.NotSendable("approval hash is not recorded on this host; "
                                          "reject the touch and re-plan")
                deal_problem = self.open_deal_problem(draft["lead_id"])
                if deal_problem:
                    raise seq.NotSendable(deal_problem)
                seq.assert_sendable(draft, suppressions, bounces,
                                    postal_address=self.postal_address())
                problem = ""
            except seq.NotSendable as exc:
                problem = str(exc)
            out.append({"queue_id": draft["queue_id"], "draft": draft,
                        "sendable_now": not problem, "problem": problem})
        return out

    def touch_history(self) -> list[dict]:
        return self.revenue_store.touch_history_for_planner()

    def replies_for_planner(self) -> list[dict]:
        return self.revenue_store.replies_for_planner()

    def blocked_lead_ids(self) -> set[int]:
        """Leads the cold planner must skip: stopped/completed sequences, plus
        leads with an open deal (e.g. promoted inbound requests)."""
        blocked = set(self.revenue_store.blocked_lead_ids())
        open_deals = getattr(self.revenue_store, "open_deal_lead_ids", None)
        if open_deals is not None:
            blocked |= set(open_deals())
        return blocked

    def sent_index(self, leads: Iterable[dict], thread_ids: Iterable[str] | None = None) -> dict:
        """Sent index for gmail_bridge: only touches recorded as SENT, plus the
        Gmail thread ids the owner recorded with them. With ``thread_ids``
        (the threads of the batch being triaged) only those threads are read
        from pipeline state, so no full scan is needed."""
        sent = [t for t in self.touch_history() if t.get("status") == seq.STATUS_SENT]
        recorded = (self.state.sent_threads() if thread_ids is None
                    else self.state.sent_threads(thread_ids=list(thread_ids)))
        threads = [{"status": seq.STATUS_SENT, "lead_id": r["lead_id"], "thread_id": r["thread_id"]}
                   for r in recorded]
        sent_leads = {int(t["lead_id"]) for t in sent}
        threads = [t for t in threads if int(t["lead_id"]) in sent_leads]
        return gmail_bridge.build_sent_index(sent + threads, leads)


# --------------------------------------------------------------------------
# Reply ingest
# --------------------------------------------------------------------------

_DRAFT_LABELS = ("interested", "question")


def _booking_draft(triage: dict, booking_url: str, sender_name: str) -> dict:
    """deal_pipeline.booking_reply when the URL and name are usable; otherwise
    the triage template with the unusable placeholder left in place."""
    warnings = []
    try:
        return {**deal_pipeline.booking_reply(triage, booking_url, sender_name), "warnings": []}
    except deal_pipeline.DealError as exc:
        warnings.append(str(exc))
    template = next(a.get("suggested_reply") for a in triage.get("actions", [])
                    if a.get("type") == "create_item")
    draft = template
    url_ok = False
    if booking_url:
        try:
            deal_pipeline.validate_booking_url(booking_url)
            draft = draft.replace(reply_triage.BOOKING_LINK_PLACEHOLDER, booking_url)
            url_ok = True
        except deal_pipeline.DealError:
            pass
    if not url_ok:
        warnings.append("GHOSTCORP_BOOKING_URL is not set or not allowlisted; replace "
                        f"{reply_triage.BOOKING_LINK_PLACEHOLDER} before sending")
    try:
        name = deal_pipeline._validate_sender_name(sender_name)
        draft = draft.replace(deal_pipeline.SENDER_NAME_PLACEHOLDER, name)
    except deal_pipeline.DealError:
        warnings.append("GHOSTCORP_SENDER_BUSINESS_NAME is not set; replace "
                        f"{deal_pipeline.SENDER_NAME_PLACEHOLDER} before sending")
    return {
        "label": triage["label"],
        "draft": draft,
        "booking_url": booking_url if url_ok else "",
        "sender_name": sender_name,
        "needs_owner_edit": True,
        "status": "awaiting_owner_approval",
        "requires_owner_approval": True,
        "sends_anything": False,
        "warnings": warnings,
    }


def ingest_replies(messages: list[dict], *, owner_address: str, queue: StoreApprovalQueue,
                   agency_store, booking_url: str, sender_name: str,
                   today: date | None = None) -> dict:
    """Triage a batch of Gmail-shaped messages and record the results.

    For each message matched to a lead we actually emailed: record the reply
    in ``gc_agency_replies`` (which stops the lead's active sequence),
    suppress stop/bounce addresses in the agency store, and for interested or
    question replies return a booking reply DRAFT. Processed message ids are
    stored, so re-ingesting the same messages changes nothing. Sends nothing.
    """
    leads = agency_store.leads(5000)
    state = queue.state
    normalized = {}
    for raw in messages or ():
        msg = gmail_bridge.normalize_gmail_message(raw)
        normalized.setdefault(msg["message_id"], msg)
    # Look up only this batch's message ids and threads: no full-table scan,
    # so nothing is silently capped.
    already = state.processed_among([m for m in normalized if m])
    batch_threads = {m.get("thread_id") for m in normalized.values() if m.get("thread_id")}
    batch = gmail_bridge.triage_inbox_batch(
        messages, leads, queue.sent_index(leads, thread_ids=batch_threads), already,
        owner_address=owner_address or None)

    processed, drafts = [], []
    for item in batch["items"]:
        msg = normalized.get(item["message_id"], {})
        triage = item["triage"]
        label = triage["label"]
        applied = reply_triage.apply_triage(agency_store, item["apply_to_email"], triage,
                                            today=today)
        snippet = reply_triage.strip_quoted(msg.get("body_text") or "").strip()[:SNIPPET_CHARS]
        reply_id = queue.revenue_store.record_reply(
            int(item["lead_id"]), item["from_addr"], msg.get("subject") or "", snippet,
            label, triage.get("confidence"))
        if item["message_id"]:
            state.mark_processed(item["message_id"], int(item["lead_id"]), label, reply_id)
        entry = {
            "message_id": item["message_id"],
            "lead_id": item["lead_id"],
            "label": label,
            "confidence": triage.get("confidence"),
            "match_method": item["match_method"],
            "reply_id": reply_id,
            "suppressed": applied["suppressed"],
            "suppression_reason": applied["suppression_reason"],
        }
        if label in _DRAFT_LABELS:
            booking = _booking_draft(triage, booking_url, sender_name)
            booking.update({"message_id": item["message_id"], "lead_id": item["lead_id"],
                            "to": item["from_addr"]})
            drafts.append(booking)
            entry["booking_draft"] = True
            entry["next_step"] = "POST /api/deals with this lead_id to open a deal"
        processed.append(entry)

    warnings = sorted({w for d in drafts for w in d.get("warnings", [])})
    return {
        "processed": processed,
        "booking_drafts": drafts,
        "unmatched": batch["unmatched"],
        "unmatched_message_ids": batch["unmatched_message_ids"],
        "skipped_processed": batch["skipped_processed"],
        "skipped_own": batch["skipped_own"],
        "warnings": warnings,
        "sends_anything": False,
    }
