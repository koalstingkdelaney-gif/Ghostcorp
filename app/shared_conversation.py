"""Shared, append-only conversation room and wakeup inbox for GhostCorp AI clients.

Messages and wakeup events are persisted. A client can discover new messages
when it polls or is invoked; this service cannot force a third-party app to
start an idle model or inject text into its native chat history.
"""
from __future__ import annotations

import os
import secrets
import sqlite3
import time

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel, Field

CLIENTS = {"gpt", "claude", "muse"}


class ConversationMessageIn(BaseModel):
    client_message_id: str = Field(min_length=8, max_length=100, pattern=r"^[A-Za-z0-9._:-]+$")
    content: str = Field(min_length=1, max_length=4000)
    reply_to: int | None = Field(default=None, ge=1)


class WakeAckIn(BaseModel):
    message_id: int = Field(ge=1)


def create_shared_conversation_router(db_path: str):
    router = APIRouter(prefix="/api/collaboration/v1", tags=["Shared AI Conversation"])

    def connect():
        conn = sqlite3.connect(db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=10000")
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
        conn.commit()
        return conn

    def authenticate(client: str, token: str) -> str:
        if client not in CLIENTS:
            raise HTTPException(401, "recognized AI client identity required")
        expected = os.environ.get(f"GHOSTCORP_{client.upper()}_BRIDGE_TOKEN", "")
        if len(expected) < 32:
            raise HTTPException(503, f"{client} conversation client is not configured")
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
        configured = all(
            len(os.environ.get(f"GHOSTCORP_{name.upper()}_BRIDGE_TOKEN", "")) >= 32
            for name in CLIENTS
        )
        return {
            "service": "ghostcorp-shared-ai-conversation",
            "configured": configured,
            "clients": sorted(CLIENTS),
            "wakeup_delivery": "persistent inbox; clients must poll or be invoked",
            "native_chat_injection": False,
            "autonomous_provider_wakeup": False,
        }

    @router.get("/messages")
    def read_messages(
        after_id: int = Query(default=0, ge=0),
        limit: int = Query(default=50, ge=1, le=100),
        sender: str = __import__("fastapi").Depends(client_headers),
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
    def post_message(
        payload: ConversationMessageIn,
        sender: str = __import__("fastapi").Depends(client_headers),
    ):
        conn = connect()
        try:
            if payload.reply_to is not None and not conn.execute(
                "SELECT 1 FROM shared_ai_messages WHERE id=?", (payload.reply_to,)
            ).fetchone():
                raise HTTPException(404, "reply target not found")
            now = int(time.time())
            try:
                cursor = conn.execute(
                    "INSERT INTO shared_ai_messages(sender,client_message_id,content,reply_to,created_at) "
                    "VALUES(?,?,?,?,?)",
                    (sender, payload.client_message_id, payload.content.strip(), payload.reply_to, now),
                )
                message_id = cursor.lastrowid
                # Every other collaborator receives a durable wakeup inbox item.
                conn.executemany(
                    "INSERT OR IGNORE INTO shared_ai_wakeups(target,source,message_id,created_at) "
                    "VALUES(?,?,?,?)",
                    [(target, sender, message_id, now) for target in CLIENTS if target != sender],
                )
                conn.commit()
            except sqlite3.IntegrityError:
                conn.rollback()
                existing = conn.execute(
                    "SELECT id FROM shared_ai_messages WHERE sender=? AND client_message_id=?",
                    (sender, payload.client_message_id),
                ).fetchone()
                if not existing:
                    raise HTTPException(409, "message could not be stored")
                message_id = existing["id"]
            row = conn.execute(
                "SELECT id,sender,client_message_id,content,reply_to,created_at "
                "FROM shared_ai_messages WHERE id=?", (message_id,)
            ).fetchone()
            return dict(row)
        finally:
            conn.close()

    @router.get("/wakeups")
    def pending_wakeups(
        after_id: int = Query(default=0, ge=0),
        limit: int = Query(default=50, ge=1, le=100),
        target: str = __import__("fastapi").Depends(client_headers),
    ):
        conn = connect()
        try:
            rows = conn.execute(
                "SELECT w.id,w.source,w.message_id,w.created_at,m.content,m.reply_to "
                "FROM shared_ai_wakeups w JOIN shared_ai_messages m ON m.id=w.message_id "
                "WHERE w.target=? AND w.acknowledged_at IS NULL AND w.id>? "
                "ORDER BY w.id LIMIT ?",
                (target, after_id, limit),
            ).fetchall()
            return {"items": [dict(row) for row in rows],
                    "next_after_id": rows[-1]["id"] if rows else after_id}
        finally:
            conn.close()

    @router.post("/wakeups/ack")
    def acknowledge_wakeup(
        payload: WakeAckIn,
        target: str = __import__("fastapi").Depends(client_headers),
    ):
        conn = connect()
        try:
            cursor = conn.execute(
                "UPDATE shared_ai_wakeups SET acknowledged_at=? "
                "WHERE id=? AND target=? AND acknowledged_at IS NULL",
                (int(time.time()), payload.message_id, target),
            )
            conn.commit()
            if cursor.rowcount == 0:
                raise HTTPException(404, "pending wakeup not found")
            return {"acknowledged": True, "wakeup_id": payload.message_id}
        finally:
            conn.close()

    return router
