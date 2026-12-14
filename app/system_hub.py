"""Consent-based GhostCorp System Hub installation registry.

This registry tracks app installations, not people or private device contents.
Only a random installation ID and a hash of its rotating credential are stored.
"""
import hashlib
import secrets
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path


TOKEN_TTL_SECONDS = 90 * 24 * 60 * 60


def _now() -> int:
    return int(time.time())


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class SystemHub:
    def __init__(self, db_path: str, active_window_seconds: int = 180,
                 offline_window_seconds: int = 900):
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False,
                                    timeout=10.0)
        self.conn.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        self.active_window_seconds = active_window_seconds
        self.offline_window_seconds = offline_window_seconds
        with self._lock:
            self.conn.execute("""
            CREATE TABLE IF NOT EXISTS system_hub_installations (
                installation_id TEXT PRIMARY KEY,
                token_hash TEXT NOT NULL,
                display_name TEXT NOT NULL,
                platform TEXT NOT NULL,
                app_version TEXT NOT NULL,
                channel TEXT NOT NULL DEFAULT 'stable',
                consented_at INTEGER NOT NULL,
                created_at INTEGER NOT NULL,
                last_seen_at INTEGER NOT NULL,
                last_active_at INTEGER,
                reported_state TEXT NOT NULL DEFAULT 'idle',
                token_created_at INTEGER NOT NULL DEFAULT 0,
                token_expires_at INTEGER NOT NULL DEFAULT 0,
                last_rotated_at INTEGER,
                revoked_at INTEGER
            )
            """)
            columns = {row["name"] for row in self.conn.execute("PRAGMA table_info(system_hub_installations)")}
            for name, declaration in (
                ("token_created_at", "INTEGER NOT NULL DEFAULT 0"),
                ("token_expires_at", "INTEGER NOT NULL DEFAULT 0"),
                ("last_rotated_at", "INTEGER"),
            ):
                if name not in columns:
                    self.conn.execute(f"ALTER TABLE system_hub_installations ADD COLUMN {name} {declaration}")
            self.conn.execute(
                "UPDATE system_hub_installations SET token_created_at=created_at WHERE token_created_at=0"
            )
            self.conn.execute(
                "UPDATE system_hub_installations SET token_expires_at=created_at+? WHERE token_expires_at=0",
                (TOKEN_TTL_SECONDS,),
            )
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS system_hub_credential_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    installation_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    occurred_at INTEGER NOT NULL,
                    detail TEXT NOT NULL DEFAULT ''
                )
            """)
            self.conn.execute("""
                CREATE TRIGGER IF NOT EXISTS system_hub_credential_events_no_update
                BEFORE UPDATE ON system_hub_credential_events
                BEGIN SELECT RAISE(ABORT, 'credential audit events are append-only'); END
            """)
            self.conn.execute("""
                CREATE TRIGGER IF NOT EXISTS system_hub_credential_events_no_delete
                BEFORE DELETE ON system_hub_credential_events
                BEGIN SELECT RAISE(ABORT, 'credential audit events are append-only'); END
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_system_hub_seen "
                "ON system_hub_installations(last_seen_at)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_system_hub_credential_events "
                "ON system_hub_credential_events(installation_id, occurred_at DESC)"
            )
            self.conn.commit()

    def _record_credential_event(self, installation_id: str, event_type: str,
                                 occurred_at: int, detail: str = "") -> None:
        """Append a secret-free credential lifecycle event inside the caller's transaction."""
        self.conn.execute(
            """INSERT INTO system_hub_credential_events
               (installation_id,event_type,occurred_at,detail) VALUES (?,?,?,?)""",
            (installation_id, event_type, occurred_at, detail[:160]),
        )

    @contextmanager
    def _write_transaction(self):
        """Serialize writers across threads and SQLite connections/processes."""
        with self._lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                yield
            except BaseException:
                self.conn.rollback()
                raise
            else:
                self.conn.commit()

    def register(self, *, display_name: str, platform: str, app_version: str,
                 consent: bool, channel: str = "stable") -> dict:
        if consent is not True:
            raise ValueError("explicit telemetry consent is required")
        if platform not in {"web", "windows", "macos", "linux", "android", "ios"}:
            raise ValueError("unsupported platform")
        if channel not in {"stable", "beta"}:
            raise ValueError("unsupported update channel")
        now = _now()
        installation_id = "gch_" + uuid.uuid4().hex
        token = secrets.token_urlsafe(32)
        with self._write_transaction():
            self.conn.execute(
                """INSERT INTO system_hub_installations
                (installation_id,token_hash,display_name,platform,app_version,channel,
                 consented_at,created_at,last_seen_at,reported_state,token_created_at,token_expires_at)
                VALUES (?,?,?,?,?,?,?,?,?,'active',?,?)""",
                (installation_id, _hash(token), display_name.strip()[:80] or "My device",
                 platform, app_version[:40], channel, now, now, now, now, now + TOKEN_TTL_SECONDS),
            )
            self._record_credential_event(installation_id, "registered", now,
                                          f"platform={platform};channel={channel}")
        return {"installation_id": installation_id, "installation_token": token,
                "created_at": now, "channel": channel,
                "note": "Save this token securely. It is returned only once."}

    def _authorized(self, installation_id: str, token: str):
        row = self.conn.execute(
            "SELECT * FROM system_hub_installations WHERE installation_id=?",
            (installation_id,),
        ).fetchone()
        if not row or row["revoked_at"] is not None:
            return None
        if row["token_expires_at"] and _now() >= row["token_expires_at"]:
            return None
        if not token or not secrets.compare_digest(row["token_hash"], _hash(token)):
            return None
        return row

    def heartbeat(self, installation_id: str, token: str, *, state: str,
                  app_version: str) -> dict:
        if state not in {"active", "idle"}:
            raise ValueError("state must be active or idle")
        with self._write_transaction():
            row = self._authorized(installation_id, token)
            if not row:
                raise PermissionError("installation credential is invalid or revoked")
            now = _now()
            active_at = now if state == "active" else row["last_active_at"]
            cur = self.conn.execute(
                """UPDATE system_hub_installations
                SET last_seen_at=?, last_active_at=?, reported_state=?, app_version=?
                WHERE installation_id=? AND revoked_at IS NULL""",
                (now, active_at, state, app_version[:40], installation_id),
            )
            if cur.rowcount != 1:
                raise PermissionError("installation credential is invalid or revoked")
        return {"installation_id": installation_id, "last_seen_at": now,
                "reported_state": state, "accepted": True}

    def rotate(self, installation_id: str) -> dict | None:
        """Rotate an active installation credential; return the new token once."""
        with self._write_transaction():
            row = self.conn.execute(
                "SELECT revoked_at FROM system_hub_installations WHERE installation_id=?",
                (installation_id,),
            ).fetchone()
            if not row or row["revoked_at"] is not None:
                return None
            now = _now()
            token = secrets.token_urlsafe(32)
            cur = self.conn.execute(
                """UPDATE system_hub_installations
                   SET token_hash=?,token_created_at=?,token_expires_at=?,last_rotated_at=?
                   WHERE installation_id=? AND revoked_at IS NULL""",
                (_hash(token), now, now + TOKEN_TTL_SECONDS, now, installation_id),
            )
            if cur.rowcount != 1:
                return None
            self._record_credential_event(installation_id, "credential_rotated", now,
                                          f"expires_at={now + TOKEN_TTL_SECONDS}")
        return {"installation_id": installation_id, "installation_token": token,
                "rotated_at": now, "token_expires_at": now + TOKEN_TTL_SECONDS,
                "note": "Save this replacement token securely. It is returned only once."}

    def list_installations(self, limit: int = 200) -> dict:
        limit = max(1, min(int(limit), 500))
        now = _now()
        with self._lock:
            rows = self.conn.execute(
                """SELECT installation_id,display_name,platform,app_version,channel,
                consented_at,created_at,last_seen_at,last_active_at,reported_state,
                token_created_at,token_expires_at,last_rotated_at,revoked_at
                FROM system_hub_installations ORDER BY last_seen_at DESC LIMIT ?""",
                (limit,),
            ).fetchall()
        items = []
        for raw in rows:
            item = dict(raw)
            if item["revoked_at"] is not None:
                status = "revoked"
            elif now - item["last_seen_at"] > self.offline_window_seconds:
                status = "offline"
            elif (item["reported_state"] == "active" and item["last_active_at"]
                  and now - item["last_active_at"] <= self.active_window_seconds):
                status = "active"
            else:
                status = "idle"
            item["status"] = status
            item.pop("revoked_at", None)
            items.append(item)
        counts = {key: sum(1 for item in items if item["status"] == key)
                  for key in ("active", "idle", "offline", "revoked")}
        return {"items": items, "counts": counts, "total_returned": len(items),
                "activity_windows_seconds": {
                    "active": self.active_window_seconds,
                    "offline": self.offline_window_seconds,
                }}

    def revoke(self, installation_id: str) -> bool:
        with self._write_transaction():
            now = _now()
            cur = self.conn.execute(
                """UPDATE system_hub_installations SET revoked_at=?,reported_state='idle'
                WHERE installation_id=? AND revoked_at IS NULL""",
                (now, installation_id),
            )
            if cur.rowcount == 1:
                self._record_credential_event(installation_id, "revoked", now)
                return True
            return False

    def list_credential_events(self, limit: int = 100,
                               installation_id: str | None = None) -> dict:
        """Return bounded, secret-free owner audit history, newest first."""
        limit = max(1, min(int(limit), 500))
        with self._lock:
            if installation_id:
                rows = self.conn.execute(
                    """SELECT event_id,installation_id,event_type,occurred_at,detail
                       FROM system_hub_credential_events
                       WHERE installation_id=? ORDER BY event_id DESC LIMIT ?""",
                    (installation_id, limit),
                ).fetchall()
            else:
                rows = self.conn.execute(
                    """SELECT event_id,installation_id,event_type,occurred_at,detail
                       FROM system_hub_credential_events
                       ORDER BY event_id DESC LIMIT ?""",
                    (limit,),
                ).fetchall()
        return {"items": [dict(row) for row in rows], "total_returned": len(rows)}

    def remove_self(self, installation_id: str, token: str) -> bool:
        with self._write_transaction():
            row = self._authorized(installation_id, token)
            if not row:
                return False
            self._record_credential_event(installation_id, "self_removed", _now())
            self.conn.execute(
                "DELETE FROM system_hub_installations WHERE installation_id=?",
                (installation_id,),
            )
            return True
