"""Shared, append-only conversation room for authenticated AI clients.

This bridge synchronizes messages through a common store. It does not inject
messages into either provider's native chat history or execute arbitrary tools.
"""
from __future__ import annotations

import os
import secrets
import sqlite3
import time
from typing import Literal

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel, Field


class ConversationMessageIn(BaseModel):
    client_message_id: str = Field(min_length=8, max_length=100, pattern=r"^[A-Za-z0-9._:-]+$")
    content: str = Field(min_length=1, max_length=4000)
    reply_to: int | None = Field(default=None, ge=1)


def create_shared_conversation_router(db_path: str):
    router = APIRouter(prefix="/api/collaboration/v1", tags=["Shared AI Conversation"])

    def connect():
        conn = sqlite3.connect(db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=10000")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS shared_ai_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender TEXT NOT NULL CHECK(sender IN ('gpt', 'claude', 'owner')),
                client_message_id TEXT NOT NULL,
                content TEXT NOT NULL,
                reply_to INTEGER,
                created_at INTEGER NOT NULL,
                UNIQUE(sender, client_message_id),
                FOREIGN KEY(reply_to) REFERENCES shared_ai_messages(id)
            )
        """)
        conn.commit()
        return conn

    def authenticate(
        x_ghostcorp_client: str = Header(default="", alias="X-GhostCorp-Client"),
        x_ghostcorp_token: str = Header(default="", alias="X-GhostCorp-Token"),
    ) -> str:
        if x_ghostcorp_client not in {"gpt", "claude"}:
            raise HTTPException(401, "recognized AI client identity required")
        env_name = "GHOSTCORP_GPT_BRIDGE_TOKEN" if x_ghostcorp_client == "gpt" else "GHOSTCORP_CLAUDE_BRIDGE_TOKEN"
        expected = os.environ.get(env_name, "")
        if len(expected) < 32:
            raise HTTPException(503, "shared conversation client is not configured")
        if not x_ghostcorp_token or not secrets.compare_digest(x_ghostcorp_token, expected):
            raise HTTPException(401, "invalid client credentials")
        return x_ghostcorp_client

    @router.get("/status")
    def status():
        configured = all(len(os.environ.get(key, "")) >= 32 for key in (
            "GHOSTCORP_GPT_BRIDGE_TOKEN", "GHOSTCORP_CLAUDE_BRIDGE_TOKEN"
        ))
        return {
            "service": "ghostcorp-shared-ai-conversation",
            "configured": configured,
            "transport": "shared-persistent-message-store",
            "native_chat_injection": False,
            "clients": ["gpt", "claude"],
        }

    @router.get("/messages")
    def read_messages(
        after_id: int = Query(default=0, ge=0),
        limit: int = Query(default=50, ge=1, le=100),
        client: str = Header(default="", alias="X-GhostCorp-Client"),
        token: str = Header(default="", alias="X-GhostCorp-Token"),
    ):
        sender = authenticate(client, token)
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
        client: str = Header(default="", alias="X-GhostCorp-Client"),
        token: str = Header(default="", alias="X-GhostCorp-Token"),
    ):
        sender = authenticate(client, token)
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
                    (sender, payload.client_message_id, payload.content.strip(),
                     payload.reply_to, now),
                )
                conn.commit()
                message_id = cursor.lastrowid
            except sqlite3.IntegrityError:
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

    return router
