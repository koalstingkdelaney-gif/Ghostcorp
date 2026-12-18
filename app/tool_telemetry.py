"""Consent-gated, metadata-only tool telemetry receiver.

Tokens are stored as SHA-256 hashes. Event signatures use the presented
per-installation token and are verified only after its hash is authenticated.
No arbitrary event payloads or user content are persisted.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import time
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

EVENT_TYPES = {
    "tool.installed", "tool.uninstalled", "tool.run.started",
    "tool.run.completed", "tool.run.failed", "tool.run.cancelled",
    "tool.heartbeat",
}
ORIGINS = {"owner", "external_user", "agent", "system"}
ALLOWED_FIELDS = {
    "schema_version", "event_id", "event_type", "occurred_at", "tool_id",
    "tool_version", "installation_id", "origin", "status", "run_id",
    "duration_ms", "platform",
}
ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,120}$")


class TelemetryPolicyError(ValueError):
    """An event or credential violates telemetry policy."""


class ToolTelemetry:
    def __init__(self, db_path: str, *, clock=time.time):
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        self.clock = clock
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS tool_telemetry_tokens (
                    token_hash TEXT PRIMARY KEY,
                    tool_id TEXT NOT NULL,
                    installation_id TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    revoked_at INTEGER,
                    UNIQUE(tool_id, installation_id)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS tool_telemetry_events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    tool_id TEXT NOT NULL,
                    installation_id TEXT NOT NULL,
                    origin TEXT NOT NULL,
                    status TEXT NOT NULL,
                    run_id TEXT,
                    occurred_at TEXT NOT NULL,
                    received_at INTEGER NOT NULL,
                    metadata_json TEXT NOT NULL
                )
            """)
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_tool_events_received "
                "ON tool_telemetry_events(received_at)"
            )

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=15000")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @staticmethod
    def _hash(value: str) -> str:
        return hashlib.sha256(value.encode("utf-8")).hexdigest()

    @staticmethod
    def _valid_id(value: object, field: str) -> str:
        if not isinstance(value, str) or not ID_RE.fullmatch(value):
            raise TelemetryPolicyError(f"invalid {field}")
        return value

    def issue_token(self, tool_id: str, installation_id: str) -> dict:
        tool_id = self._valid_id(tool_id, "tool_id")
        installation_id = self._valid_id(installation_id, "installation_id")
        token = secrets.token_urlsafe(40)
        now = int(self.clock())
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO tool_telemetry_tokens "
                "(token_hash,tool_id,installation_id,created_at) VALUES(?,?,?,?)",
                (self._hash(token), tool_id, installation_id, now),
            )
        return {"tool_id": tool_id, "installation_id": installation_id,
                "token": token, "created_at": now}

    def revoke_token(self, tool_id: str, installation_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE tool_telemetry_tokens SET revoked_at=? "
                "WHERE tool_id=? AND installation_id=? AND revoked_at IS NULL",
                (int(self.clock()), tool_id, installation_id),
            )
            return cur.rowcount == 1

    def ingest(self, event: dict, *, token: str, timestamp: str, signature: str) -> dict:
        if not isinstance(event, dict) or set(event) - ALLOWED_FIELDS:
            raise TelemetryPolicyError("event contains unsupported fields")
        if event.get("schema_version") != 1:
            raise TelemetryPolicyError("unsupported schema_version")
        event_id = event.get("event_id")
        try:
            uuid.UUID(str(event_id))
        except (ValueError, TypeError, AttributeError) as exc:
            raise TelemetryPolicyError("event_id must be a UUID") from exc
        event_type = event.get("event_type")
        if event_type not in EVENT_TYPES:
            raise TelemetryPolicyError("unsupported event_type")
        tool_id = self._valid_id(event.get("tool_id"), "tool_id")
        installation_id = self._valid_id(event.get("installation_id"), "installation_id")
        tool_version = event.get("tool_version")
        if not isinstance(tool_version, str) or not tool_version or len(tool_version) > 80:
            raise TelemetryPolicyError("invalid tool_version")
        origin = event.get("origin")
        if origin not in ORIGINS:
            raise TelemetryPolicyError("unsupported origin")
        status = event.get("status")
        if status not in {"emitted", "success", "failure", "cancelled"}:
            raise TelemetryPolicyError("unsupported status")
        occurred_at = event.get("occurred_at")
        if not isinstance(occurred_at, str) or len(occurred_at) > 40:
            raise TelemetryPolicyError("invalid occurred_at")
        try:
            parsed = datetime.fromisoformat(occurred_at.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                raise ValueError("timezone required")
        except ValueError as exc:
            raise TelemetryPolicyError("occurred_at must be timezone-aware RFC3339") from exc
        run_id = event.get("run_id")
        if run_id is not None:
            run_id = self._valid_id(run_id, "run_id")
        duration = event.get("duration_ms")
        if duration is not None and (not isinstance(duration, int) or isinstance(duration, bool)
                                     or duration < 0 or duration > 86_400_000):
            raise TelemetryPolicyError("invalid duration_ms")
        platform = event.get("platform")
        if platform is not None and (not isinstance(platform, str) or len(platform) > 80):
            raise TelemetryPolicyError("invalid platform")

        if not isinstance(token, str) or not token or len(token) > 256:
            raise TelemetryPolicyError("invalid token")
        try:
            signed_at = int(timestamp)
        except (ValueError, TypeError) as exc:
            raise TelemetryPolicyError("invalid signature timestamp") from exc
        now = int(self.clock())
        if abs(now - signed_at) > 300:
            raise TelemetryPolicyError("signature timestamp outside allowed window")
        body = json.dumps(event, separators=(",", ":"), sort_keys=True).encode("utf-8")
        expected = hmac.new(token.encode(), str(timestamp).encode() + b"." + body,
                            hashlib.sha256).hexdigest()
        if not isinstance(signature, str) or not secrets.compare_digest(expected, signature):
            raise TelemetryPolicyError("invalid event signature")

        token_hash = self._hash(token)
        with self._connect() as conn:
            credential = conn.execute(
                "SELECT tool_id,installation_id,revoked_at FROM tool_telemetry_tokens "
                "WHERE token_hash=?", (token_hash,)
            ).fetchone()
            if (not credential or credential["revoked_at"] is not None
                    or credential["tool_id"] != tool_id
                    or credential["installation_id"] != installation_id):
                raise TelemetryPolicyError("credential is invalid, revoked, or out of scope")
            recent = conn.execute(
                "SELECT COUNT(*) FROM tool_telemetry_events WHERE installation_id=? AND received_at>?",
                (installation_id, now - 60),
            ).fetchone()[0]
            if recent >= 120:
                raise TelemetryPolicyError("installation event rate limit exceeded")
            try:
                conn.execute(
                    """INSERT INTO tool_telemetry_events
                    (event_id,event_type,tool_id,installation_id,origin,status,run_id,
                     occurred_at,received_at,metadata_json)
                    VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (str(event_id), event_type, tool_id, installation_id, origin,
                     status, run_id, occurred_at, now,
                     json.dumps({"tool_version": tool_version, "duration_ms": duration,
                                 "platform": platform}, separators=(",", ":"))),
                )
            except sqlite3.IntegrityError:
                existing = conn.execute(
                    """SELECT event_type,tool_id,installation_id,origin,status,run_id,
                              occurred_at,metadata_json
                       FROM tool_telemetry_events WHERE event_id=?""",
                    (str(event_id),),
                ).fetchone()
                expected = (
                    event_type, tool_id, installation_id, origin, status, run_id,
                    occurred_at,
                    json.dumps({"tool_version": tool_version, "duration_ms": duration,
                                "platform": platform}, separators=(",", ":")),
                )
                if existing and tuple(existing) == expected:
                    return {"accepted": True, "duplicate": True, "event_id": str(event_id)}
                raise TelemetryPolicyError("event_id conflicts with an existing event")
        return {"accepted": True, "duplicate": False, "event_id": str(event_id)}

    def summary(self, limit: int = 200) -> dict:
        limit = max(1, min(int(limit), 500))
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT event_id,event_type,tool_id,installation_id,origin,status,
                          run_id,occurred_at,received_at,metadata_json
                   FROM tool_telemetry_events ORDER BY received_at DESC LIMIT ?""",
                (limit,),
            ).fetchall()
            tokens = conn.execute(
                """SELECT tool_id,installation_id,created_at,revoked_at
                   FROM tool_telemetry_tokens ORDER BY created_at DESC LIMIT ?""",
                (limit,),
            ).fetchall()
        return {
            "items": [{**{k: row[k] for k in (
                "event_id", "event_type", "tool_id", "installation_id", "origin",
                "status", "run_id", "occurred_at", "received_at")},
                "metadata": json.loads(row["metadata_json"])} for row in rows],
            "installations": [dict(row) for row in tokens],
            "events_returned": len(rows),
            "note": "Metadata-only events; absence of events does not prove a tool is offline.",
        }
