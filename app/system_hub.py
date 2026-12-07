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
                revoked_at INTEGER
            )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_system_hub_seen "
                "ON system_hub_installations(last_seen_at)"
            )
            self.conn.commit()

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
                 consented_at,created_at,last_seen_at,reported_state)
                VALUES (?,?,?,?,?,?,?,?,?,'active')""",
                (installation_id, _hash(token), display_name.strip()[:80] or "My device",
                 platform, app_version[:40], channel, now, now, now),
            )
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

    def list_installations(self, limit: int = 200) -> dict:
        limit = max(1, min(int(limit), 500))
        now = _now()
        with self._lock:
            rows = self.conn.execute(
                """SELECT installation_id,display_name,platform,app_version,channel,
                consented_at,created_at,last_seen_at,last_active_at,reported_state,revoked_at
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
            cur = self.conn.execute(
                """UPDATE system_hub_installations SET revoked_at=?,reported_state='idle'
                WHERE installation_id=? AND revoked_at IS NULL""",
                (_now(), installation_id),
            )
            return cur.rowcount == 1

    def remove_self(self, installation_id: str, token: str) -> bool:
        with self._write_transaction():
            row = self._authorized(installation_id, token)
            if not row:
                return False
            self.conn.execute(
                "DELETE FROM system_hub_installations WHERE installation_id=?",
                (installation_id,),
            )
            return True
