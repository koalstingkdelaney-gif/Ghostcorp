"""Consent-based GhostCorp System Hub installation registry.

This registry tracks app installations, not people or private device contents.
Only a random installation ID and a hash of its rotating credential are stored.
"""
import hashlib
import secrets
import sqlite3
import time
import uuid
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
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.active_window_seconds = active_window_seconds
        self.offline_window_seconds = offline_window_seconds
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
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_system_hub_seen ON system_hub_installations(last_seen_at)")
        self.conn.execute("""
        CREATE TABLE IF NOT EXISTS system_hub_pairing_codes (
            code_hash TEXT PRIMARY KEY,
            created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL,
            used_at INTEGER
        )
        """)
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
        self.conn.execute(
            """INSERT INTO system_hub_installations
            (installation_id,token_hash,display_name,platform,app_version,channel,
             consented_at,created_at,last_seen_at,reported_state)
            VALUES (?,?,?,?,?,?,?,?,?,'active')""",
            (installation_id, _hash(token), display_name.strip()[:80] or "My device",
             platform, app_version[:40], channel, now, now, now),
        )
        self.conn.commit()
        return {"installation_id": installation_id, "installation_token": token,
                "created_at": now, "channel": channel,
                "note": "Save this token securely. It is returned only once."}

    def create_pairing_code(self, ttl_seconds: int = 300) -> dict:
        """Create a short-lived, one-use code for an owner-approved app enrollment."""
        ttl = max(60, min(int(ttl_seconds), 600))
        now = _now()
        code = secrets.token_urlsafe(32)
        self.conn.execute(
            "DELETE FROM system_hub_pairing_codes WHERE expires_at < ? OR (used_at IS NOT NULL AND used_at < ?)",
            (now, now - 3600),
        )
        self.conn.execute(
            "INSERT INTO system_hub_pairing_codes (code_hash,created_at,expires_at,used_at) VALUES (?,?,?,NULL)",
            (_hash(code), now, now + ttl),
        )
        self.conn.commit()
        return {"pairing_code": code, "created_at": now, "expires_at": now + ttl,
                "note": "One-use code. Share only with the device being enrolled."}

    def register_with_pairing_code(self, *, pairing_code: str, display_name: str,
                                   platform: str, app_version: str, consent: bool,
                                   channel: str = "stable") -> dict:
        """Atomically consume a one-use pairing code and create a scoped installation."""
        if consent is not True:
            raise ValueError("explicit telemetry consent is required")
        if platform not in {"web", "windows", "macos", "linux", "android", "ios"}:
            raise ValueError("unsupported platform")
        if channel not in {"stable", "beta"}:
            raise ValueError("unsupported channel")
        if not isinstance(pairing_code, str) or not pairing_code.strip():
            raise PermissionError("pairing code is invalid or expired")

        now = _now()
        installation_id = "gch_" + uuid.uuid4().hex
        token = secrets.token_urlsafe(32)
        try:
            self.conn.execute("BEGIN IMMEDIATE")
            row = self.conn.execute(
                "SELECT expires_at,used_at FROM system_hub_pairing_codes WHERE code_hash=?",
                (_hash(pairing_code.strip()),),
            ).fetchone()
            if not row or row["used_at"] is not None or row["expires_at"] <= now:
                self.conn.rollback()
                raise PermissionError("pairing code is invalid, expired or already used")
            self.conn.execute(
                "UPDATE system_hub_pairing_codes SET used_at=? WHERE code_hash=? AND used_at IS NULL",
                (now, _hash(pairing_code.strip())),
            )
            self.conn.execute(
                """INSERT INTO system_hub_installations
                (installation_id,token_hash,display_name,platform,app_version,channel,
                 consented_at,created_at,last_seen_at,reported_state)
                VALUES (?,?,?,?,?,?,?,?,?,'active')""",
                (installation_id, _hash(token), display_name.strip()[:80] or "My device",
                 platform, app_version[:40], channel, now, now, now),
            )
            self.conn.commit()
        except Exception:
            if self.conn.in_transaction:
                self.conn.rollback()
            raise
        return {"installation_id": installation_id, "installation_token": token,
                "created_at": now, "channel": channel,
                "note": "Installation credential is returned once. Store it securely."}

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
        row = self._authorized(installation_id, token)
        if not row:
            raise PermissionError("installation credential is invalid or revoked")
        now = _now()
        active_at = now if state == "active" else row["last_active_at"]
        self.conn.execute(
            """UPDATE system_hub_installations
            SET last_seen_at=?, last_active_at=?, reported_state=?, app_version=?
            WHERE installation_id=?""",
            (now, active_at, state, app_version[:40], installation_id),
        )
        self.conn.commit()
        return {"installation_id": installation_id, "last_seen_at": now,
                "reported_state": state, "accepted": True}

    def list_installations(self, limit: int = 200) -> dict:
        limit = max(1, min(int(limit), 500))
        now = _now()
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
        cur = self.conn.execute(
            """UPDATE system_hub_installations SET revoked_at=?,reported_state='idle'
            WHERE installation_id=? AND revoked_at IS NULL""",
            (_now(), installation_id),
        )
        self.conn.commit()
        return cur.rowcount == 1

    def remove_self(self, installation_id: str, token: str) -> bool:
        row = self._authorized(installation_id, token)
        if not row:
            return False
        self.conn.execute(
            "DELETE FROM system_hub_installations WHERE installation_id=?",
            (installation_id,),
        )
        self.conn.commit()
        return True
