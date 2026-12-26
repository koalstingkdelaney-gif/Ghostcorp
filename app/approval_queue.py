"""Owner approval queue for planned outreach drafts — a QUEUE, not a sender.

Planned drafts from `outreach_sequencer.plan_due_touches()` are stored here
with a content hash taken at enqueue time. The owner reviews each one and
either approves it (by name) or rejects it (with a reason).

What this module does NOT do:
- It never sends email, opens sockets, or talks to any mail provider.
- It never sends anything. `approved_export()` hands approved drafts to a
  separate, owner-run sending step; that step must still call
  `outreach_sequencer.assert_sendable()` immediately before sending.
  `mark_sent()` only RECORDS that the owner already sent an approved draft,
  so the planner can space the next touch from the real send date.

The live API uses `revenue_pipeline.StoreApprovalQueue` (rows in
gc_agency_touches); this SQLite queue remains for local tools and tests.

Safety rules enforced here:
- Approval needs the content hash the approver reviewed, and is refused if
  the stored draft no longer matches the hash taken when it was queued
  (tampering or an edit voids it) or differs from the reviewed hash.
- Approval goes through `outreach_sequencer.record_approval()`, so the
  compliance footer and subject checks apply, and the approved copy carries
  the sequencer's own approval hash.
- A draft can be decided once. Approved or rejected rows are never reopened.
- The same lead/touch is not queued twice while one is pending or approved.
"""
from __future__ import annotations

import functools
import hashlib
import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from . import outreach_sequencer as seq

STATUS_PENDING = seq.STATUS_AWAITING
STATUS_APPROVED = seq.STATUS_APPROVED
STATUS_REJECTED = seq.STATUS_REJECTED

_HASHED_FIELDS = ("email", "subject", "body", "footer")


class QueueError(ValueError):
    """Base error for approval-queue problems."""


class DraftNotFound(QueueError):
    pass


class DraftConflict(QueueError):
    """The draft was already decided or its content changed."""


class DraftInvalid(QueueError):
    """The draft cannot be queued or approved as given."""


def default_db_path() -> str:
    return (os.environ.get("GHOSTCORP_DB_PATH")
            or os.environ.get("AGENCY_DB_PATH")
            or "data/agency.db")


def content_hash(draft: dict) -> str:
    """SHA-256 over the reviewable content (recipient, subject, body, footer)."""
    canonical = json.dumps({k: str(draft.get(k) or "") for k in _HASHED_FIELDS},
                           sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _now_iso(now=None) -> str:
    if now is None:
        return datetime.now(timezone.utc).isoformat()
    return now if isinstance(now, str) else now.isoformat()


def _locked(method):
    """Hold the queue's lock for the whole call. The connection is shared
    across FastAPI worker threads (check_same_thread=False); without this, a
    BEGIN IMMEDIATE on one thread swallows another thread's statements and
    decisions land on the wrong row or fail with "transaction within a
    transaction"."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapper


class ApprovalQueue:
    def __init__(self, db_path: str | None = None, postal_address: str | None = None):
        self._lock = threading.RLock()
        # When given, approval and the export require this sender postal
        # address in each draft's footer ("" = not configured: refuse).
        self.postal_address = postal_address
        db_path = db_path or default_db_path()
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False, timeout=30,
                                    isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA busy_timeout=30000")
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS outreach_approval_queue (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          lead_id TEXT NOT NULL DEFAULT '',
          email TEXT NOT NULL,
          touch_number INTEGER NOT NULL,
          planned_for TEXT NOT NULL DEFAULT '',
          status TEXT NOT NULL CHECK (status IN ('awaiting_approval','approved','rejected')),
          draft_json TEXT NOT NULL,
          content_hash TEXT NOT NULL,
          approved_json TEXT,
          approved_by TEXT NOT NULL DEFAULT '',
          approved_at TEXT NOT NULL DEFAULT '',
          rejected_reason TEXT NOT NULL DEFAULT '',
          rejected_at TEXT NOT NULL DEFAULT '',
          created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_outreach_approval_status
          ON outreach_approval_queue(status, id);
        CREATE INDEX IF NOT EXISTS idx_outreach_approval_recipient
          ON outreach_approval_queue(email, touch_number);
        """)
        # Additive columns for recording an owner-run send (older files lack them).
        cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(outreach_approval_queue)")}
        for name in ("sent_at", "provider_message_id"):
            if name not in cols:
                self.conn.execute(
                    f"ALTER TABLE outreach_approval_queue ADD COLUMN {name} TEXT NOT NULL DEFAULT ''")

    # ------------------------------------------------------------------
    # Writes
    # ------------------------------------------------------------------

    @_locked
    def enqueue_drafts(self, drafts: Iterable[dict], now=None) -> dict:
        """Store planned drafts awaiting approval. Returns
        {"enqueued": [ids], "skipped": [{"email", "touch_number", "reason"}]}.
        Raises DraftInvalid (and stores nothing) if any draft is malformed."""
        drafts = list(drafts or ())
        for d in drafts:
            if d.get("status") != STATUS_PENDING:
                raise DraftInvalid("only awaiting_approval drafts can be queued")
            if not (d.get("email") and d.get("subject") and d.get("body") and d.get("footer")):
                raise DraftInvalid("draft is missing email, subject, body or footer")
            try:
                int(d.get("touch_number"))
            except (TypeError, ValueError) as exc:
                raise DraftInvalid("draft has no valid touch_number") from exc
        created = _now_iso(now)
        enqueued, skipped = [], []
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            for d in drafts:
                email = str(d["email"]).strip().lower()
                touch = int(d["touch_number"])
                dup = self.conn.execute(
                    "SELECT id FROM outreach_approval_queue WHERE email=? AND touch_number=? "
                    "AND status IN (?,?)", (email, touch, STATUS_PENDING, STATUS_APPROVED)).fetchone()
                if dup:
                    skipped.append({"email": email, "touch_number": touch,
                                    "reason": f"already queued as #{dup['id']}"})
                    continue
                stored = dict(d)
                stored["email"] = email
                cur = self.conn.execute(
                    "INSERT INTO outreach_approval_queue(lead_id,email,touch_number,planned_for,"
                    "status,draft_json,content_hash,created_at) VALUES (?,?,?,?,?,?,?,?)",
                    (str(d.get("lead_id", "") or ""), email, touch, str(d.get("planned_for") or ""),
                     STATUS_PENDING, json.dumps(stored, ensure_ascii=False),
                     content_hash(stored), created))
                enqueued.append(cur.lastrowid)
            self.conn.execute("COMMIT")
        except Exception:
            self.conn.execute("ROLLBACK")
            raise
        return {"enqueued": enqueued, "skipped": skipped}

    @_locked
    def approve(self, draft_id: int, approved_by: str, expected_hash: str | None = None,
                now=None) -> dict:
        """Approve one pending draft by a named person. Never sends."""
        who = (approved_by or "").strip()
        if not who:
            raise DraftInvalid("approved_by is required")
        if not expected_hash:
            raise DraftInvalid("expected_hash (the content hash you reviewed) is required")
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            row = self._pending_row(draft_id)
            draft = json.loads(row["draft_json"])
            current = content_hash(draft)
            if current != row["content_hash"]:
                raise DraftConflict("draft content changed since it was queued; re-plan it")
            if expected_hash != row["content_hash"]:
                raise DraftConflict("draft differs from the version you reviewed; reload and review again")
            when = _now_iso(now)
            try:
                approved = seq.record_approval(draft, who, when,
                                               postal_address=self.postal_address)
            except seq.ApprovalError as exc:
                raise DraftInvalid(str(exc)) from exc
            approved["queue_id"] = int(draft_id)
            self.conn.execute(
                "UPDATE outreach_approval_queue SET status=?, approved_json=?, approved_by=?, "
                "approved_at=? WHERE id=? AND status=?",
                (STATUS_APPROVED, json.dumps(approved, ensure_ascii=False), who, when,
                 int(draft_id), STATUS_PENDING))
            self.conn.execute("COMMIT")
        except Exception:
            self.conn.execute("ROLLBACK")
            raise
        return approved

    @_locked
    def reject(self, draft_id: int, reason: str, now=None) -> dict:
        why = (reason or "").strip()
        if not why:
            raise DraftInvalid("a rejection reason is required")
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            self._pending_row(draft_id)
            when = _now_iso(now)
            self.conn.execute(
                "UPDATE outreach_approval_queue SET status=?, rejected_reason=?, rejected_at=? "
                "WHERE id=? AND status=?",
                (STATUS_REJECTED, why, when, int(draft_id), STATUS_PENDING))
            self.conn.execute("COMMIT")
        except Exception:
            self.conn.execute("ROLLBACK")
            raise
        return self.get(draft_id)

    # ------------------------------------------------------------------
    # Reads
    # ------------------------------------------------------------------

    @_locked
    def get(self, draft_id: int) -> dict:
        row = self.conn.execute("SELECT * FROM outreach_approval_queue WHERE id=?",
                                (int(draft_id),)).fetchone()
        if not row:
            raise DraftNotFound(f"draft #{draft_id} not found")
        return self._public(row)

    @_locked
    def list_pending(self, limit: int = 500) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM outreach_approval_queue WHERE status=? ORDER BY id LIMIT ?",
            (STATUS_PENDING, int(limit))).fetchall()
        return [self._public(r) for r in rows]

    @_locked
    def approved_export(self, suppressions=None, known_bounces: Iterable[str] = ()) -> list[dict]:
        """Approved drafts for a separate, owner-run sending step. Each item
        reports whether it passes `assert_sendable` right now (suppressions
        recorded after approval make it unsendable). Nothing is sent."""
        rows = self.conn.execute(
            "SELECT * FROM outreach_approval_queue WHERE status=? AND sent_at='' ORDER BY id",
            (STATUS_APPROVED,)).fetchall()
        bounces = list(known_bounces)
        out = []
        for r in rows:
            approved = json.loads(r["approved_json"])
            try:
                seq.assert_sendable(approved, suppressions, bounces,
                                    postal_address=self.postal_address)
                problem = ""
            except seq.NotSendable as exc:
                problem = str(exc)
            out.append({"queue_id": r["id"], "draft": approved,
                        "sendable_now": not problem, "problem": problem})
        return out

    @_locked
    def mark_sent(self, draft_id: int, provider_message_id: str, now=None) -> dict:
        """RECORD that the owner already sent an approved draft. Sends nothing.

        After this the row leaves "in flight" in ``touch_history`` (it reads as
        sent on ``sent_at``), so the planner can plan the next touch."""
        pmid = (provider_message_id or "").strip()
        if not pmid:
            raise DraftInvalid("provider_message_id is required")
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            row = self.conn.execute("SELECT * FROM outreach_approval_queue WHERE id=?",
                                    (int(draft_id),)).fetchone()
            if not row:
                raise DraftNotFound(f"draft #{draft_id} not found")
            if row["status"] == STATUS_APPROVED and row["sent_at"] and \
                    row["provider_message_id"] == pmid:
                self.conn.execute("COMMIT")
                return self._public(row)  # idempotent replay
            if row["status"] != STATUS_APPROVED or row["sent_at"]:
                raise DraftConflict(f"draft #{draft_id} is not an approved, unsent draft")
            clash = self.conn.execute(
                "SELECT id FROM outreach_approval_queue WHERE provider_message_id=? AND id<>?",
                (pmid, int(draft_id))).fetchone()
            if clash:
                raise DraftConflict("provider_message_id is already recorded on another draft")
            self.conn.execute(
                "UPDATE outreach_approval_queue SET sent_at=?, provider_message_id=? "
                "WHERE id=? AND status=? AND sent_at=''",
                (_now_iso(now), pmid, int(draft_id), STATUS_APPROVED))
            self.conn.execute("COMMIT")
        except Exception:
            self.conn.execute("ROLLBACK")
            raise
        return self.get(draft_id)

    @_locked
    def touch_history(self) -> list[dict]:
        """Queue rows as sequencer touch history, so planning skips leads that
        already have a pending or approved draft, stops on rejections, and
        plans the next touch once an approved draft is recorded as sent."""
        rows = self.conn.execute(
            "SELECT lead_id, touch_number, status, sent_at FROM outreach_approval_queue").fetchall()
        out = []
        for r in rows:
            if not r["lead_id"]:
                continue
            sent = r["status"] == STATUS_APPROVED and bool(r["sent_at"])
            out.append({"lead_id": r["lead_id"], "touch_number": r["touch_number"],
                        "status": seq.STATUS_SENT if sent else r["status"],
                        "sent_at": r["sent_at"] if sent else None})
        return out

    # ------------------------------------------------------------------

    def _pending_row(self, draft_id: int):
        row = self.conn.execute("SELECT * FROM outreach_approval_queue WHERE id=?",
                                (int(draft_id),)).fetchone()
        if not row:
            raise DraftNotFound(f"draft #{draft_id} not found")
        if row["status"] != STATUS_PENDING:
            raise DraftConflict(f"draft #{draft_id} is already {row['status']}")
        return row

    @staticmethod
    def _public(row) -> dict:
        draft = json.loads(row["draft_json"])
        return {
            "id": row["id"],
            "status": row["status"],
            "lead_id": draft.get("lead_id"),
            "email": row["email"],
            "touch_number": row["touch_number"],
            "planned_for": row["planned_for"],
            "subject": draft.get("subject"),
            "body": draft.get("body"),
            "footer": draft.get("footer"),
            "quality_flags": list(draft.get("quality_flags") or []),
            "content_hash": row["content_hash"],
            "approved_by": row["approved_by"],
            "approved_at": row["approved_at"],
            "rejected_reason": row["rejected_reason"],
            "rejected_at": row["rejected_at"],
            "sent_at": row["sent_at"],
            "created_at": row["created_at"],
        }
