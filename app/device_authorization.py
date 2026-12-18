"""One-time owner-approved enrollment for native GhostCorp clients.

This module issues per-install credentials. It deliberately does not grant
federation-admin privileges. Callers must enforce the returned device scope.
"""
from __future__ import annotations

import hashlib
import secrets
import sqlite3
import time
from pathlib import Path


class DeviceAuthorization:
    def __init__(self, db_path: str):
        self.db_path = db_path
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS app_device_codes (
                    device_code_hash TEXT PRIMARY KEY,
                    user_code_hash TEXT NOT NULL UNIQUE,
                    created_at INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('pending','approved','denied','consumed')),
                    device_name TEXT NOT NULL DEFAULT '',
                    device_token_hash TEXT UNIQUE,
                    approved_by TEXT NOT NULL DEFAULT '',
                    approved_at INTEGER NOT NULL DEFAULT 0
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS app_devices (
                    device_token_hash TEXT PRIMARY KEY,
                    device_id TEXT NOT NULL UNIQUE,
                    device_name TEXT NOT NULL DEFAULT '',
                    scope TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    last_seen_at INTEGER NOT NULL,
                    revoked_at INTEGER NOT NULL DEFAULT 0
                )
            """)

    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=15)
        conn.execute("PRAGMA busy_timeout=15000")
        return conn

    @staticmethod
    def _hash(value: str) -> str:
        return hashlib.sha256(value.encode("utf-8")).hexdigest()

    def begin(self, device_name: str = "") -> dict:
        now = int(time.time())
        device_code = secrets.token_urlsafe(32)
        user_code = secrets.token_hex(4).upper()
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO app_device_codes
                   (device_code_hash,user_code_hash,created_at,expires_at,status,device_name)
                   VALUES(?,?,?,?, 'pending', ?)""",
                (self._hash(device_code), self._hash(user_code), now, now + 600,
                 device_name[:80]),
            )
        return {"device_code": device_code, "user_code": user_code,
                "expires_in": 600, "interval": 5,
                "verification_uri": "/spectre/authorize"}

    def approve(self, user_code: str, owner_login: str) -> bool:
        now = int(time.time())
        with self._connect() as conn:
            cur = conn.execute(
                """UPDATE app_device_codes SET status='approved', approved_by=?, approved_at=?
                   WHERE user_code_hash=? AND status='pending' AND expires_at>?""",
                (owner_login, now, self._hash(user_code.strip().upper()), now),
            )
            return cur.rowcount == 1

    def deny(self, user_code: str) -> bool:
        now = int(time.time())
        with self._connect() as conn:
            cur = conn.execute(
                """UPDATE app_device_codes SET status='denied'
                   WHERE user_code_hash=? AND status='pending' AND expires_at>?""",
                (self._hash(user_code.strip().upper()), now),
            )
            return cur.rowcount == 1

    def poll(self, device_code: str) -> dict:
        now = int(time.time())
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                """SELECT device_code_hash,expires_at,status,device_name,approved_by
                   FROM app_device_codes WHERE device_code_hash=?""",
                (self._hash(device_code),),
            ).fetchone()
            if not row:
                return {"status": "invalid"}
            if row[1] <= now:
                conn.execute("DELETE FROM app_device_codes WHERE device_code_hash=?", (row[0],))
                return {"status": "expired"}
            if row[2] != "approved":
                return {"status": row[2]}
            token = secrets.token_urlsafe(40)
            token_hash = self._hash(token)
            device_id = secrets.token_urlsafe(18)
            conn.execute(
                """INSERT INTO app_devices
                   (device_token_hash,device_id,device_name,scope,created_at,last_seen_at)
                   VALUES(?,?,?,?,?,?)""",
                (token_hash, device_id, row[3], "spectre:device", now, now),
            )
            conn.execute(
                """UPDATE app_device_codes SET status='consumed',device_token_hash=?
                   WHERE device_code_hash=? AND status='approved'""",
                (token_hash, row[0]),
            )
            return {"status": "authorized", "access_token": token,
                    "token_type": "Bearer", "scope": "spectre:device",
                    "device_id": device_id}

    def authenticate(self, token: str) -> dict | None:
        if not token or len(token) > 256:
            return None
        now = int(time.time())
        with self._connect() as conn:
            row = conn.execute(
                """SELECT device_id,device_name,scope,revoked_at
                   FROM app_devices WHERE device_token_hash=?""",
                (self._hash(token),),
            ).fetchone()
            if not row or row[3]:
                return None
            conn.execute(
                "UPDATE app_devices SET last_seen_at=? WHERE device_token_hash=?",
                (now, self._hash(token)),
            )
            return {"device_id": row[0], "device_name": row[1], "scope": row[2]}

    def revoke(self, device_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE app_devices SET revoked_at=? WHERE device_id=? AND revoked_at=0",
                (int(time.time()), device_id),
            )
            return cur.rowcount == 1
