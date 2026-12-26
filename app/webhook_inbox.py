"""Deduplicate provider events after their raw request signatures are verified."""
from __future__ import annotations
import sqlite3
import threading
import time
from pathlib import Path
from dataclasses import dataclass
from app.webhook_security import WebhookVerification
from app.sqlite_locking import locked

class WebhookInboxError(ValueError):
    pass

@dataclass(frozen=True)
class InboxResult:
    accepted: bool
    status: str
    provider: str
    event_id: str

class WebhookInbox:
    def __init__(self, db_path: str):
        self._lock = threading.RLock()
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False, timeout=30)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA busy_timeout=30000")
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS webhook_inbox (
          provider TEXT NOT NULL, event_id TEXT NOT NULL, body_sha256 TEXT NOT NULL,
          status TEXT NOT NULL CHECK(status IN ('RECEIVED','PROCESSED')),
          received_at INTEGER NOT NULL, processed_at INTEGER,
          PRIMARY KEY(provider,event_id)
        );
        """)
        self.conn.commit()

    @locked
    def accept_verified(self, *, verification: WebhookVerification, event_id: str) -> InboxResult:
        if not isinstance(verification, WebhookVerification):
            raise WebhookInboxError("verified webhook evidence is required")
        if not isinstance(event_id, str) or not 1 <= len(event_id) <= 200 or event_id != event_id.strip():
            raise WebhookInboxError("invalid provider event ID")
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            row = self.conn.execute(
                "SELECT body_sha256,status FROM webhook_inbox WHERE provider=? AND event_id=?",
                (verification.provider,event_id)).fetchone()
            if row:
                if row["body_sha256"] != verification.body_sha256:
                    raise WebhookInboxError("event ID was reused with a different payload")
                self.conn.commit()
                return InboxResult(False,row["status"],verification.provider,event_id)
            self.conn.execute(
                """INSERT INTO webhook_inbox
                   (provider,event_id,body_sha256,status,received_at)
                   VALUES(?,?,?,'RECEIVED',?)""",
                (verification.provider,event_id,verification.body_sha256,int(time.time())))
            self.conn.commit()
            return InboxResult(True,"RECEIVED",verification.provider,event_id)
        except Exception:
            self.conn.rollback()
            raise

    @locked
    def mark_processed(self, *, provider: str, event_id: str) -> bool:
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            row = self.conn.execute(
                "SELECT status FROM webhook_inbox WHERE provider=? AND event_id=?",
                (provider,event_id)).fetchone()
            if not row:
                raise LookupError("webhook event not found")
            if row["status"] == "PROCESSED":
                self.conn.commit()
                return False
            self.conn.execute(
                """UPDATE webhook_inbox SET status='PROCESSED',processed_at=?
                   WHERE provider=? AND event_id=? AND status='RECEIVED'""",
                (int(time.time()),provider,event_id))
            self.conn.commit()
            return True
        except Exception:
            self.conn.rollback()
            raise

    @locked
    def get(self, *, provider: str, event_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM webhook_inbox WHERE provider=? AND event_id=?",
            (provider,event_id)).fetchone()
        return dict(row) if row else None
