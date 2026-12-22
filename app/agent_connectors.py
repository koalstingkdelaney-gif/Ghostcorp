"""Skydive-style, free-first agent connector gateway.

This is a governed HTTP API connector MVP. Provider credentials stay in the
server environment and are injected only by the gateway. Agents receive
scoped connection grants, never raw credentials. Initial execution is GET-only.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
import socket
import sqlite3
import time
import threading
from pathlib import Path
from urllib.parse import unquote, urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

_ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,48}[a-z0-9]$")
_ENV = re.compile(r"^[A-Z][A-Z0-9_]{2,100}$")
_HEADER = re.compile(r"^[A-Za-z0-9-]{1,64}$")
MAX_RESPONSE_BYTES = 256 * 1024


def _synchronized(method):
    def wrapped(self, *args, **kwargs):
        with self.lock:
            return method(self, *args, **kwargs)
    return wrapped


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _public_https_url(value: str) -> tuple[str, str]:
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("base_url must be an HTTPS URL without embedded credentials")
    host = parsed.hostname.lower().rstrip(".")
    if host in {"localhost", "localhost.localdomain"}:
        raise ValueError("local hosts are not allowed")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError("IP-literal hosts are not allowed")
    if parsed.port not in (None, 443):
        raise ValueError("only standard HTTPS port 443 is allowed")
    if parsed.query or parsed.fragment or parsed.path not in {"", "/"}:
        raise ValueError("base_url must be an HTTPS origin; use allowed_path_prefixes for paths")
    return host, ""


def _resolve_public(host: str) -> None:
    try:
        records = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError("connector host DNS lookup failed") from exc
    if not records:
        raise ValueError("connector host has no DNS records")
    for record in records:
        address = ipaddress.ip_address(record[4][0])
        if not address.is_global:
            raise ValueError("connector host resolves to a non-public address")


class ConnectionIn(BaseModel):
    connection_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,48}[a-z0-9]$", max_length=50)
    provider: str = Field(min_length=2, max_length=80)
    base_url: str = Field(min_length=10, max_length=500)
    allowed_path_prefixes: list[str] = Field(min_length=1, max_length=20)
    secret_env_name: str = Field(default="", max_length=100)
    auth_header: str = Field(default="Authorization", max_length=64)
    auth_prefix: str = Field(default="Bearer ", max_length=40)
    description: str = Field(default="", max_length=300)


class GrantIn(BaseModel):
    machine_id: str = Field(min_length=8, max_length=80)
    capabilities: list[str] = Field(default_factory=lambda: ["read"], min_length=1, max_length=5)


class ApiReadIn(BaseModel):
    path: str = Field(min_length=1, max_length=1000)
    query: dict[str, str] = Field(default_factory=dict)


class AgentConnectorHub:
    def __init__(self, db_path: str, transport=None):
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(db_path, check_same_thread=False, timeout=30)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA busy_timeout=30000")
        self.transport = transport
        self.conn.executescript("""
          CREATE TABLE IF NOT EXISTS agent_connections (
            connection_id TEXT PRIMARY KEY, provider TEXT NOT NULL, base_url TEXT NOT NULL,
            host TEXT NOT NULL, base_path TEXT NOT NULL, allowed_paths TEXT NOT NULL,
            secret_env_name TEXT NOT NULL DEFAULT '', auth_header TEXT NOT NULL DEFAULT 'Authorization',
            auth_prefix TEXT NOT NULL DEFAULT 'Bearer ', description TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'configured', created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
          );
          CREATE TABLE IF NOT EXISTS agent_connection_grants (
            machine_id TEXT NOT NULL, connection_id TEXT NOT NULL,
            capabilities TEXT NOT NULL, granted_by TEXT NOT NULL, created_at TEXT NOT NULL,
            PRIMARY KEY(machine_id, connection_id),
            FOREIGN KEY(connection_id) REFERENCES agent_connections(connection_id)
          );
          CREATE TABLE IF NOT EXISTS agent_connector_events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL,
            machine_id TEXT NOT NULL, connection_id TEXT NOT NULL,
            event_type TEXT NOT NULL, path TEXT NOT NULL DEFAULT '',
            outcome TEXT NOT NULL, detail TEXT NOT NULL DEFAULT ''
          );
          CREATE TRIGGER IF NOT EXISTS agent_connector_events_no_update
            BEFORE UPDATE ON agent_connector_events BEGIN SELECT RAISE(ABORT, 'append-only'); END;
          CREATE TRIGGER IF NOT EXISTS agent_connector_events_no_delete
            BEFORE DELETE ON agent_connector_events BEGIN SELECT RAISE(ABORT, 'append-only'); END;
        """)
        self.conn.commit()

    @_synchronized
    def create_connection(self, data: dict) -> dict:
        connection_id = data["connection_id"]
        if not _ID.fullmatch(connection_id):
            raise ValueError("invalid connection id")
        host, base_path = _public_https_url(data["base_url"])
        paths = data["allowed_path_prefixes"]
        if not paths:
            raise ValueError("at least one allowed path prefix is required")
        for path in paths:
            if not path.startswith("/") or path.startswith("//") or ".." in path.split("/"):
                raise ValueError("allowed paths must be absolute safe path prefixes")
        secret_name = data["secret_env_name"].strip()
        if secret_name and not _ENV.fullmatch(secret_name):
            raise ValueError("secret_env_name must be an environment variable name")
        header = data["auth_header"]
        if not _HEADER.fullmatch(header):
            raise ValueError("invalid authentication header name")
        now = _now()
        self.conn.execute("""INSERT INTO agent_connections
          (connection_id,provider,base_url,host,base_path,allowed_paths,secret_env_name,
           auth_header,auth_prefix,description,status,created_at,updated_at)
          VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
          ON CONFLICT(connection_id) DO UPDATE SET provider=excluded.provider,
           base_url=excluded.base_url,host=excluded.host,base_path=excluded.base_path,
           allowed_paths=excluded.allowed_paths,secret_env_name=excluded.secret_env_name,
           auth_header=excluded.auth_header,auth_prefix=excluded.auth_prefix,
           description=excluded.description,status=excluded.status,updated_at=excluded.updated_at""",
          (connection_id, data["provider"].strip(), data["base_url"].rstrip("/"), host,
           base_path, json.dumps(paths), secret_name, header, data["auth_prefix"],
           data["description"].strip(), "configured", now, now))
        self.conn.execute("""INSERT INTO agent_connector_events
          (at,machine_id,connection_id,event_type,path,outcome,detail)
          VALUES(?,?,?,?,?,?,?)""",
          (now, "owner", connection_id, "connection_configured", "", "success",
           "provider=" + data["provider"].strip()[:80]))
        self.conn.commit()
        return self.connection(connection_id)

    @_synchronized
    def connection(self, connection_id: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM agent_connections WHERE connection_id=?",
                                (connection_id,)).fetchone()
        if not row:
            return None
        item = dict(row)
        item["allowed_path_prefixes"] = json.loads(item.pop("allowed_paths"))
        item.pop("secret_env_name", None)
        item.pop("auth_prefix", None)
        return item

    @_synchronized
    def connections(self) -> list[dict]:
        rows = self.conn.execute("SELECT connection_id FROM agent_connections ORDER BY provider").fetchall()
        return [self.connection(row["connection_id"]) for row in rows]

    @_synchronized
    def grant(self, machine_id: str, connection_id: str, capabilities: list[str], actor: str) -> dict:
        if set(capabilities) - {"read"} or "read" not in capabilities:
            raise ValueError("only the read capability is currently supported")
        if not self.conn.execute("SELECT 1 FROM agent_connections WHERE connection_id=?",
                                 (connection_id,)).fetchone():
            raise LookupError("connection not found")
        self.conn.execute("""INSERT INTO agent_connection_grants
          (machine_id,connection_id,capabilities,granted_by,created_at) VALUES(?,?,?,?,?)
          ON CONFLICT(machine_id,connection_id) DO UPDATE SET
          capabilities=excluded.capabilities,granted_by=excluded.granted_by,created_at=excluded.created_at""",
          (machine_id, connection_id, json.dumps(sorted(set(capabilities))), actor, _now()))
        self.conn.execute("""INSERT INTO agent_connector_events
          (at,machine_id,connection_id,event_type,path,outcome,detail)
          VALUES(?,?,?,?,?,?,?)""",
          (_now(), machine_id, connection_id, "grant_created", "", "success", actor[:120]))
        self.conn.commit()
        return {"machine_id": machine_id, "connection_id": connection_id,
                "capabilities": sorted(set(capabilities)), "granted_by": actor}

    @_synchronized
    def revoke(self, machine_id: str, connection_id: str) -> bool:
        cur = self.conn.execute("DELETE FROM agent_connection_grants WHERE machine_id=? AND connection_id=?",
                                (machine_id, connection_id))
        if cur.rowcount == 1:
            self.conn.execute("""INSERT INTO agent_connector_events
              (at,machine_id,connection_id,event_type,path,outcome,detail)
              VALUES(?,?,?,?,?,?,?)""",
              (_now(), machine_id, connection_id, "grant_revoked", "", "success", "owner revocation"))
        self.conn.commit()
        return cur.rowcount == 1

    @_synchronized
    def grants(self, machine_id: str) -> list[dict]:
        rows = self.conn.execute("""SELECT c.connection_id,c.provider,c.base_url,c.allowed_paths,
          c.description,g.capabilities FROM agent_connection_grants g
          JOIN agent_connections c ON c.connection_id=g.connection_id
          WHERE g.machine_id=? ORDER BY c.provider""", (machine_id,)).fetchall()
        return [{"connection_id":r["connection_id"],"provider":r["provider"],
                 "base_url":r["base_url"],"allowed_path_prefixes":json.loads(r["allowed_paths"]),
                 "description":r["description"],"capabilities":json.loads(r["capabilities"])}
                for r in rows]

    @_synchronized
    def _event(self, machine_id: str, connection_id: str, path: str, outcome: str, detail: str = ""):
        self.conn.execute("""INSERT INTO agent_connector_events
          (at,machine_id,connection_id,event_type,path,outcome,detail)
          VALUES(?,?,?,?,?,?,?)""",
          (_now(), machine_id, connection_id, "api_read", path[:500], outcome, detail[:300]))
        self.conn.commit()

    @_synchronized
    def events(self, limit: int = 100) -> list[dict]:
        limit = max(1, min(int(limit), 200))
        rows = self.conn.execute("SELECT * FROM agent_connector_events ORDER BY event_id DESC LIMIT ?",
                                 (limit,)).fetchall()
        return [dict(row) for row in rows]

    @_synchronized
    def read(self, machine: dict, connection_id: str, path: str, query: dict[str, str]) -> dict:
        grant = self.conn.execute("""SELECT capabilities FROM agent_connection_grants
          WHERE machine_id=? AND connection_id=?""",
          (machine["machine_id"], connection_id)).fetchone()
        if not grant or "read" not in json.loads(grant["capabilities"]):
            raise PermissionError("agent has no read grant for this connection")
        row = self.conn.execute("SELECT * FROM agent_connections WHERE connection_id=?",
                                (connection_id,)).fetchone()
        if not row:
            raise LookupError("connection not found")
        decoded_path = unquote(path)
        if (not path.startswith("/") or path.startswith("//") or
                ".." in decoded_path.split("/") or "?" in path or "#" in path):
            raise ValueError("request path must be a safe absolute path")
        if len(query) > 30 or sum(len(k) + len(v) for k, v in query.items()) > 4000:
            raise ValueError("query parameters exceed connector limits")
        allowed = json.loads(row["allowed_paths"])
        if not any(path == prefix or path.startswith(prefix.rstrip("/") + "/") for prefix in allowed):
            raise PermissionError("request path is outside the connection's allowed prefixes")
        # Fail closed until a production transport that pins the validated DNS
        # address for the actual TLS connection is configured. A separate DNS
        # preflight followed by a normal HTTP client lookup is vulnerable to
        # DNS-rebinding/TOCTOU and must never be treated as an egress boundary.
        if self.transport is None:
            self._event(machine["machine_id"], connection_id, path, "blocked",
                        "pinned outbound transport is not configured")
            raise RuntimeError("secure outbound transport is not configured; connector request blocked")
        host = row["host"]
        _resolve_public(host)
        secret_name = row["secret_env_name"]
        headers = {"Accept": "application/json"}
        if secret_name:
            secret = os.environ.get(secret_name, "")
            if not secret:
                self._event(machine["machine_id"], connection_id, path, "blocked", "required server secret is not configured")
                raise RuntimeError("connection credential is not configured on the server")
            headers[row["auth_header"]] = row["auth_prefix"] + secret
        url = row["base_url"].rstrip("/") + path
        timeout = httpx.Timeout(12.0, connect=5.0)
        try:
            with httpx.Client(timeout=timeout, follow_redirects=False, trust_env=False,
                              transport=self.transport) as client:
                with client.stream("GET", url, params=query, headers=headers) as response:
                    if response.is_redirect:
                        self._event(machine["machine_id"], connection_id, path, "blocked", "redirect refused")
                        raise PermissionError("redirects are disabled for connector requests")
                    response.raise_for_status()
                    body = bytearray()
                    for chunk in response.iter_bytes():
                        body.extend(chunk)
                        if len(body) > MAX_RESPONSE_BYTES:
                            raise ValueError("connector response exceeded the 256 KiB limit")
                    content_type = response.headers.get("content-type", "")
                    text = bytes(body).decode("utf-8", errors="replace")
                    try:
                        parsed = json.loads(text) if "json" in content_type else None
                    except json.JSONDecodeError:
                        parsed = None
                    self._event(machine["machine_id"], connection_id, path, "success",
                                "HTTP " + str(response.status_code))
                    return {"connection_id": connection_id, "status_code": response.status_code,
                            "content_type": content_type, "json": parsed,
                            "text": text if parsed is None else "", "truncated": False}
        except httpx.HTTPError as exc:
            self._event(machine["machine_id"], connection_id, path, "failed", type(exc).__name__)
            raise RuntimeError("provider request failed") from exc


def build_agent_connector_router(hub: AgentConnectorHub, federation, require_owner,
                                 guard_mutation, actor_for_request, require_agent):
    router = APIRouter(tags=["Agent Connectors"])

    @router.get("/api/owner/agent-connections", dependencies=[Depends(require_owner)])
    def owner_connections():
        return {"items": hub.connections(), "transport": "HTTPS REST, read-only"}

    @router.get("/api/owner/agent-connections/events", dependencies=[Depends(require_owner)])
    def owner_connection_events(limit: int = 100):
        return {"items": hub.events(limit)}

    @router.post("/api/owner/agent-connections", dependencies=[Depends(require_owner)])
    def owner_create_connection(payload: ConnectionIn, request: Request):
        guard_mutation()
        try:
            result = hub.create_connection(payload.model_dump())
            return {"connection": result, "credential_value_stored": False,
                    "credential_env_configured": bool(payload.secret_env_name and os.environ.get(payload.secret_env_name)),
                    "capabilities": ["read"]}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.post("/api/owner/agent-connections/{connection_id}/grant",
                 dependencies=[Depends(require_owner)])
    def owner_grant(connection_id: str, payload: GrantIn, request: Request):
        guard_mutation()
        agent = federation.conn.execute(
            "SELECT machine_id FROM machine_agents WHERE machine_id=? AND status='PROVISIONED'",
            (payload.machine_id,)).fetchone()
        if not agent:
            raise HTTPException(404, "provisioned agent not found")
        try:
            return hub.grant(payload.machine_id, connection_id, payload.capabilities,
                             actor_for_request(request))
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.delete("/api/owner/agent-connections/{connection_id}/grant/{machine_id}",
                   dependencies=[Depends(require_owner)])
    def owner_revoke(connection_id: str, machine_id: str):
        guard_mutation()
        if not hub.revoke(machine_id, connection_id):
            raise HTTPException(404, "grant not found")
        return {"revoked": True}

    @router.get("/api/runtime/connections")
    def agent_connections(agent: dict = Depends(require_agent)):
        return {"items": hub.grants(agent["machine_id"]),
                "credential_policy": "credentials are injected by server-side gateway"}

    @router.post("/api/runtime/connections/{connection_id}/read")
    def agent_connection_read(connection_id: str, payload: ApiReadIn,
                              agent: dict = Depends(require_agent)):
        try:
            return hub.read(agent, connection_id, payload.path, payload.query)
        except PermissionError as exc:
            raise HTTPException(403, str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(502, str(exc)) from exc

    return router
