"""Durable owner-supervised browser session and redacted action registry.

This module records session intent, control ownership and action metadata. It
does not launch a browser, stream screenshots, or store page contents.
"""
from __future__ import annotations

import json
import re
import secrets
import threading
import time
from urllib.parse import urlsplit

from app.sqlite_locking import locked
from app.browser_policy import (
    BrowserPolicyError, authorize_browser_action, domain_matches,
    validate_browser_url,
)

_SESSION_TTL_MAX = 4 * 60 * 60
_DOMAIN = re.compile(r"^(?=.{1,253}$)[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?$")
_OWNER_ACTIONS = frozenset({
    "owner_click", "owner_type", "owner_select", "owner_navigate",
    "owner_submit", "enter_password", "enter_mfa", "complete_captcha",
    "recovery_flow",
})


class BrowserSessionError(ValueError):
    """A browser session request is invalid or violates its lifecycle."""


def _now() -> int:
    return int(time.time())


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").rstrip(".").lower()


def _domains(values: list[str], start_host: str) -> list[str]:
    if not isinstance(values, list) or len(values) > 20:
        raise BrowserSessionError("approved_domains must be a list of at most 20 domains")
    clean = set()
    for value in values:
        domain = str(value).strip().lower().rstrip(".")
        if not _DOMAIN.fullmatch(domain) or ".." in domain:
            raise BrowserSessionError("approved domain is malformed")
        clean.add(domain)
    if not clean:
        clean.add(start_host)
    if not domain_matches(start_host, sorted(clean)):
        raise BrowserSessionError("start URL is outside the approved domains")
    return sorted(clean)


class BrowserSessionRegistry:
    def __init__(self, connection, lock=None):
        self.conn = connection
        self._lock = lock or threading.RLock()
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS browser_sessions (
              session_id TEXT PRIMARY KEY,
              owner_id TEXT NOT NULL,
              task TEXT NOT NULL,
              start_url TEXT NOT NULL,
              current_url TEXT NOT NULL,
              approved_domains TEXT NOT NULL,
              mode TEXT NOT NULL,
              status TEXT NOT NULL,
              created_at INTEGER NOT NULL,
              expires_at INTEGER NOT NULL,
              updated_at INTEGER NOT NULL,
              closed_reason TEXT NOT NULL DEFAULT ''
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS browser_action_events (
              event_id INTEGER PRIMARY KEY AUTOINCREMENT,
              session_id TEXT NOT NULL,
              actor TEXT NOT NULL,
              action TEXT NOT NULL,
              url TEXT NOT NULL,
              outcome TEXT NOT NULL,
              approval_required INTEGER NOT NULL DEFAULT 0,
              owner_approved INTEGER NOT NULL DEFAULT 0,
              created_at INTEGER NOT NULL,
              FOREIGN KEY(session_id) REFERENCES browser_sessions(session_id)
            )
        """)
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_browser_events_session "
            "ON browser_action_events(session_id,event_id)"
        )
        self.conn.commit()

    @locked
    def create(self, owner_id: str, task: str, start_url: str,
               approved_domains: list[str] | None = None,
               ttl_seconds: int = 3600) -> dict:
        owner_id = str(owner_id or "").strip()[:120]
        task = str(task or "").strip()
        if not owner_id:
            raise BrowserSessionError("owner identity is required")
        if not task or len(task) > 500:
            raise BrowserSessionError("task must contain 1 to 500 characters")
        try:
            start_url = validate_browser_url(start_url)
        except BrowserPolicyError as exc:
            raise BrowserSessionError(str(exc)) from exc
        if type(ttl_seconds) is not int or not 60 <= ttl_seconds <= _SESSION_TTL_MAX:
            raise BrowserSessionError("session TTL must be between 60 seconds and 4 hours")
        allowed = _domains(approved_domains or [], _host(start_url))
        now = _now()
        session_id = "gcbrowser_" + secrets.token_urlsafe(18)
        self.conn.execute("""
            INSERT INTO browser_sessions
            (session_id,owner_id,task,start_url,current_url,approved_domains,mode,
             status,created_at,expires_at,updated_at,closed_reason)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
        """, (session_id, owner_id, task, start_url, start_url, json.dumps(allowed),
              "OWNER_HANDOFF", "ACTIVE", now, now + ttl_seconds, now, ""))
        self.conn.commit()
        return self.get(session_id, owner_id)

    @locked
    def get(self, session_id: str, owner_id: str) -> dict:
        row = self.conn.execute(
            "SELECT * FROM browser_sessions WHERE session_id=? AND owner_id=?",
            (session_id, owner_id),
        ).fetchone()
        if not row:
            raise LookupError("browser session not found")
        item = dict(row)
        item["approved_domains"] = json.loads(item["approved_domains"])
        if item["status"] == "ACTIVE" and item["expires_at"] <= _now():
            self.conn.execute(
                "UPDATE browser_sessions SET status='CLOSED',mode='CLOSED',"
                "closed_reason='expired',updated_at=? WHERE session_id=?",
                (_now(), session_id),
            )
            self.conn.commit()
            item["status"], item["mode"], item["closed_reason"] = "CLOSED", "CLOSED", "expired"
        return item

    @locked
    def list(self, owner_id: str, limit: int = 50) -> list[dict]:
        if type(limit) is not int or not 1 <= limit <= 100:
            raise BrowserSessionError("limit must be between 1 and 100")
        rows = self.conn.execute(
            "SELECT session_id FROM browser_sessions WHERE owner_id=? "
            "ORDER BY created_at DESC LIMIT ?", (owner_id, limit)
        ).fetchall()
        return [self.get(row["session_id"], owner_id) for row in rows]

    @locked
    def set_mode(self, session_id: str, owner_id: str, mode: str) -> dict:
        if mode not in {"OWNER_HANDOFF", "AGENT_CONTROL", "PAUSED"}:
            raise BrowserSessionError("mode must be OWNER_HANDOFF, AGENT_CONTROL or PAUSED")
        current = self.get(session_id, owner_id)
        if current["status"] != "ACTIVE":
            raise BrowserSessionError("closed or expired browser sessions cannot resume")
        if current["mode"] == "PAUSED" and mode not in {"OWNER_HANDOFF", "AGENT_CONTROL"}:
            raise BrowserSessionError("paused session must resume into an explicit control mode")
        self.conn.execute(
            "UPDATE browser_sessions SET mode=?,updated_at=? WHERE session_id=? AND owner_id=?",
            (mode, _now(), session_id, owner_id),
        )
        self.conn.commit()
        return self.get(session_id, owner_id)

    @locked
    def close(self, session_id: str, owner_id: str, reason: str = "owner_closed") -> dict:
        current = self.get(session_id, owner_id)
        if current["status"] != "CLOSED":
            self.conn.execute(
                "UPDATE browser_sessions SET status='CLOSED',mode='CLOSED',"
                "closed_reason=?,updated_at=? WHERE session_id=? AND owner_id=?",
                (str(reason or "owner_closed")[:80], _now(), session_id, owner_id),
            )
            self.conn.commit()
        return self.get(session_id, owner_id)

    @locked
    def record_action(self, session_id: str, owner_id: str, actor: str,
                      action: str, url: str, *, owner_approved: bool = False,
                      outcome: str = "observed") -> dict:
        session = self.get(session_id, owner_id)
        if session["status"] != "ACTIVE":
            raise BrowserSessionError("browser session is not active")
        try:
            url = validate_browser_url(url)
        except BrowserPolicyError as exc:
            raise BrowserSessionError(str(exc)) from exc
        host = _host(url)
        if not domain_matches(host, session["approved_domains"]):
            raise BrowserSessionError("URL is outside this session's approved domains")
        actor = str(actor or "").strip().lower()
        action = str(action or "").strip().lower()
        if actor not in {"owner", "jarvis"}:
            raise BrowserSessionError("actor must be owner or jarvis")
        if actor == "owner":
            if session["mode"] != "OWNER_HANDOFF" or action not in _OWNER_ACTIONS:
                raise BrowserSessionError("owner browser input is allowed only during owner handoff")
            decision = {"allowed": True, "approval_required": False,
                        "reason": "owner-controlled browser input"}
        else:
            try:
                decision = authorize_browser_action(
                    action, mode=session["mode"], owner_approved=owner_approved
                )
            except BrowserPolicyError as exc:
                raise BrowserSessionError(str(exc)) from exc
            if not decision["allowed"]:
                raise BrowserSessionError(decision["reason"])
        outcome = str(outcome or "observed").strip().lower()
        if outcome not in {"observed", "started", "succeeded", "failed", "blocked"}:
            raise BrowserSessionError("unsupported action outcome")
        self.conn.execute("""
            INSERT INTO browser_action_events
            (session_id,actor,action,url,outcome,approval_required,owner_approved,created_at)
            VALUES(?,?,?,?,?,?,?,?)
        """, (session_id, actor, action, url, outcome,
              int(bool(decision.get("approval_required"))), int(bool(owner_approved)), _now()))
        self.conn.execute(
            "UPDATE browser_sessions SET current_url=?,updated_at=? WHERE session_id=?",
            (url, _now(), session_id),
        )
        self.conn.commit()
        return {"session_id": session_id, "actor": actor, "action": action,
                "url": url, "outcome": outcome,
                "approval_required": bool(decision.get("approval_required")),
                "owner_approved": bool(owner_approved), "created_at": _now()}

    @locked
    def events(self, session_id: str, owner_id: str, limit: int = 100) -> list[dict]:
        self.get(session_id, owner_id)
        if type(limit) is not int or not 1 <= limit <= 200:
            raise BrowserSessionError("limit must be between 1 and 200")
        rows = self.conn.execute(
            "SELECT event_id,actor,action,url,outcome,approval_required,owner_approved,created_at "
            "FROM browser_action_events WHERE session_id=? ORDER BY event_id DESC LIMIT ?",
            (session_id, limit),
        ).fetchall()
        return [dict(row) for row in reversed(rows)]
