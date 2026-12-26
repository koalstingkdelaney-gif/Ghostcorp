"""Shared conversation room and bounded per-client wakeup inbox.

This API stores messages and notifications; it cannot force an idle third-party
application to launch or inject content into provider-native chat history.
"""
from __future__ import annotations

import os
import secrets
import sqlite3
import time
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

CLIENTS = {"gpt", "claude", "muse"}
MAX_MESSAGES = 100_000
MAX_WRITES_PER_HOUR = 60


class ConversationMessageIn(BaseModel):
    client_message_id: str = Field(min_length=8, max_length=100, pattern=r"^[A-Za-z0-9._:-]+$")
    content: str = Field(min_length=1, max_length=4000)
    reply_to: int | None = Field(default=None, ge=1)

    @field_validator("content")
    @classmethod
    def normalize_content(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("message content must not be blank")
        if len(normalized) > 4000:
            raise ValueError("message content must be at most 4000 characters")
        return normalized


class WakeAckIn(BaseModel):
    wakeup_id: int = Field(ge=1)


def _tokens_are_distinct() -> bool:
    values = [os.environ.get(f"GHOSTCORP_{name.upper()}_BRIDGE_TOKEN", "") for name in CLIENTS]
    configured = [value for value in values if len(value) >= 32]
    return len(configured) == len(CLIENTS) and len(set(configured)) == len(CLIENTS)


def _storage_is_durable(db_path: str) -> bool:
    # SQLite in-memory databases never survive a new connection or process.
    if db_path == ":memory:":
        return False
    if os.environ.get("RENDER", "").lower() in {"1", "true", "yes"}:
        # Render filesystems are ephemeral unless a persistent disk is attached.
        # Require an explicit mount-root setting and verify the DB is inside it.
        configured_root = os.environ.get("GHOSTCORP_BRIDGE_PERSISTENT_DIR", "").strip()
        if not configured_root:
            return False
        root = Path(configured_root).resolve()
        database = Path(db_path).resolve()
        try:
            database.relative_to(root)
        except ValueError:
            return False
        return root.is_dir() and os.access(root, os.W_OK)
    return True

def create_shared_conversation_router(db_path: str):
    router = APIRouter(prefix="/api/collaboration/v1", tags=["Shared AI Conversation"])

    def connect():
        if not _storage_is_durable(db_path):
            raise HTTPException(503, "shared conversation storage is not durable; configure persistent storage before enabling writes")
        conn = sqlite3.connect(db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=10000")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS shared_ai_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender TEXT NOT NULL CHECK(sender IN ('gpt', 'claude', 'muse')),
                client_message_id TEXT NOT NULL,
                content TEXT NOT NULL,
                reply_to INTEGER,
                created_at INTEGER NOT NULL,
                UNIQUE(sender, client_message_id),
                FOREIGN KEY(reply_to) REFERENCES shared_ai_messages(id)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS shared_ai_wakeups (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                target TEXT NOT NULL CHECK(target IN ('gpt', 'claude', 'muse')),
                source TEXT NOT NULL CHECK(source IN ('gpt', 'claude', 'muse')),
                message_id INTEGER NOT NULL REFERENCES shared_ai_messages(id),
                created_at INTEGER NOT NULL,
                acknowledged_at INTEGER,
                UNIQUE(target, message_id)
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_shared_wakeups_pending ON shared_ai_wakeups(target, acknowledged_at, id)")
        conn.commit()
        return conn

    def authenticate(client: str, token: str) -> str:
        if client not in CLIENTS:
            raise HTTPException(401, "recognized AI client identity required")
        if not _tokens_are_distinct():
            raise HTTPException(503, "all three bridge tokens must be configured and unique")
        expected = os.environ.get(f"GHOSTCORP_{client.upper()}_BRIDGE_TOKEN", "")
        if not token or not secrets.compare_digest(token, expected):
            raise HTTPException(401, "invalid client credentials")
        return client

    def client_headers(
        client: str = Header(default="", alias="X-GhostCorp-Client"),
        token: str = Header(default="", alias="X-GhostCorp-Token"),
    ):
        return authenticate(client, token)

    @router.get("/status")
    def status():
        return {
            "service": "ghostcorp-shared-ai-conversation",
            "configured": _tokens_are_distinct(),
            "durable_storage_configured": _storage_is_durable(db_path),
            "clients": sorted(CLIENTS),
            "wakeup_delivery": "pending items are redelivered until individually acknowledged",
            "native_chat_injection": False,
            "autonomous_provider_wakeup": False,
        }

    @router.get("/messages")
    def read_messages(
        after_id: int = Query(default=0, ge=0),
        limit: int = Query(default=50, ge=1, le=100),
        sender: str = Depends(client_headers),
    ):
        conn = connect()
        try:
            rows = conn.execute(
                "SELECT id,sender,client_message_id,content,reply_to,created_at "
                "FROM shared_ai_messages WHERE id>? ORDER BY id LIMIT ?",
                (after_id, limit),
            ).fetchall()
            return {"items": [dict(row) for row in rows],
                    "next_after_id": rows[-1]["id"] if rows else after_id}
        finally:
            conn.close()

    @router.post("/messages", status_code=201)
    def post_message(payload: ConversationMessageIn, sender: str = Depends(client_headers)):
        conn = connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                "SELECT id,content,reply_to FROM shared_ai_messages WHERE sender=? AND client_message_id=?",
                (sender, payload.client_message_id),
            ).fetchone()
            if existing:
                if existing["content"] != payload.content or existing["reply_to"] != payload.reply_to:
                    raise HTTPException(409, "client_message_id was already used with a different payload")
                row = conn.execute(
                    "SELECT id,sender,client_message_id,content,reply_to,created_at FROM shared_ai_messages WHERE id=?",
                    (existing["id"],),
                ).fetchone()
                conn.commit()
                return dict(row)

            if payload.reply_to is not None and not conn.execute(
                "SELECT 1 FROM shared_ai_messages WHERE id=?", (payload.reply_to,)
            ).fetchone():
                raise HTTPException(404, "reply target not found")
            now = int(time.time())
            count = conn.execute(
                "SELECT COUNT(*) FROM shared_ai_messages WHERE sender=? AND created_at>?",
                (sender, now - 3600),
            ).fetchone()[0]
            total = conn.execute("SELECT COALESCE(MAX(id), 0) FROM shared_ai_messages").fetchone()[0]
            if count >= MAX_WRITES_PER_HOUR:
                raise HTTPException(429, "client message rate limit exceeded")
            if total >= MAX_MESSAGES:
                raise HTTPException(503, "shared conversation capacity reached; no messages were deleted")
            cursor = conn.execute(
                "INSERT INTO shared_ai_messages(sender,client_message_id,content,reply_to,created_at) VALUES(?,?,?,?,?)",
                (sender, payload.client_message_id, payload.content, payload.reply_to, now),
            )
            message_id = cursor.lastrowid
            conn.executemany(
                "INSERT INTO shared_ai_wakeups(target,source,message_id,created_at) VALUES(?,?,?,?)",
                [(target, sender, message_id, now) for target in CLIENTS if target != sender],
            )
            conn.commit()
            row = conn.execute(
                "SELECT id,sender,client_message_id,content,reply_to,created_at FROM shared_ai_messages WHERE id=?",
                (message_id,),
            ).fetchone()
            return dict(row)
        except HTTPException:
            conn.rollback()
            raise
        except sqlite3.IntegrityError as exc:
            conn.rollback()
            raise HTTPException(409, "message could not be stored") from exc
        finally:
            conn.close()

    @router.get("/wakeups")
    def pending_wakeups(
        limit: int = Query(default=50, ge=1, le=100),
        after_id: int | None = Query(default=None, ge=0, deprecated=True),
        target: str = Depends(client_headers),
    ):
        conn = connect()
        try:
            # after_id remains accepted for older clients but is deliberately ignored.
            # Only explicit per-wakeup acknowledgement removes an item from delivery.
            rows = conn.execute(
                "SELECT w.id,w.source,w.message_id,w.created_at,m.content,m.reply_to "
                "FROM shared_ai_wakeups w JOIN shared_ai_messages m ON m.id=w.message_id "
                "WHERE w.target=? AND w.acknowledged_at IS NULL ORDER BY w.id LIMIT ?",
                (target, limit),
            ).fetchall()
            remaining = conn.execute(
                "SELECT COUNT(*) FROM shared_ai_wakeups WHERE target=? AND acknowledged_at IS NULL",
                (target,),
            ).fetchone()[0]
            return {"items": [dict(row) for row in rows], "has_more": remaining > len(rows)}
        finally:
            conn.close()

    @router.post("/wakeups/ack")
    def acknowledge_wakeup(payload: WakeAckIn, target: str = Depends(client_headers)):
        conn = connect()
        try:
            cursor = conn.execute(
                "UPDATE shared_ai_wakeups SET acknowledged_at=? "
                "WHERE id=? AND target=? AND acknowledged_at IS NULL",
                (int(time.time()), payload.wakeup_id, target),
            )
            conn.commit()
            if cursor.rowcount == 0:
                raise HTTPException(404, "pending wakeup not found")
            return {"acknowledged": True, "wakeup_id": payload.wakeup_id}
        finally:
            conn.close()

    return router
