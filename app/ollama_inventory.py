"""Explicitly enabled, loopback-only Ollama model inventory.

Presence is a reported observation, not an inference, licence or execution grant.
"""
import json
import re
import time
import uuid
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from .ai_intelligence import PrivateValidationRoute

MAX_BYTES = 2_000_000
MAX_MODELS = 500
LEASE_SECONDS = 120
NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._:/-]{0,159}$')
DIGEST = re.compile(r'^[0-9a-f]{64}$')
TIMESTAMP = re.compile(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,9})?(?:Z|[+-]\d{2}:\d{2})$')


class InventoryError(Exception):
    pass


class InventoryBusy(InventoryError):
    pass


def local_origin(value):
    """No DNS, proxies, userinfo, path, redirect or remote endpoint."""
    try:
        parsed = urlsplit(value)
        port = parsed.port
        if (parsed.scheme != 'http' or parsed.hostname not in {'127.0.0.1', '::1'}
                or parsed.username is not None or parsed.password is not None
                or parsed.path not in ('', '/') or parsed.query or parsed.fragment
                or (port is not None and not 1 <= port <= 65535)
                or any(ord(c) < 33 or ord(c) == 127 for c in value)):
            raise ValueError()
        return value.rstrip('/')
    except (ValueError, TypeError) as exc:
        raise InventoryError('invalid local Ollama origin') from exc


def parse_inventory(value):
    if not isinstance(value, dict) or not isinstance(value.get('models'), list) or len(value['models']) > MAX_MODELS:
        raise InventoryError('invalid inventory response')
    records, seen = [], set()
    for item in value['models']:
        if not isinstance(item, dict):
            raise InventoryError('invalid inventory record')
        name, digest, size, modified = (item.get(k) for k in ('name', 'digest', 'size', 'modified_at'))
        if (not isinstance(name, str) or not NAME.fullmatch(name) or name.lower() in seen
                or not isinstance(digest, str) or not DIGEST.fullmatch(digest)
                or isinstance(size, bool) or not isinstance(size, int) or not 0 <= size <= 2**63 - 1
                or not isinstance(modified, str) or not TIMESTAMP.fullmatch(modified)):
            raise InventoryError('invalid inventory fields')
        try:
            parsed = datetime.fromisoformat(modified.replace('Z', '+00:00'))
            if parsed.tzinfo is None or parsed.utcoffset() is None:
                raise ValueError()
        except ValueError as exc:
            raise InventoryError('invalid inventory timestamp') from exc
        seen.add(name.lower())
        records.append((name, digest, size, modified))
    return records


def fetch_inventory(origin, transport=None):
    origin = local_origin(origin)
    try:
        with httpx.Client(timeout=httpx.Timeout(10.0), follow_redirects=False,
                          trust_env=False, transport=transport) as client:
            with client.stream('GET', origin + '/api/tags', headers={'Accept': 'application/json',
                                                                     'Accept-Encoding': 'identity'}) as response:
                if response.status_code != 200:
                    raise InventoryError('local inventory source unavailable')
                data = bytearray()
                for chunk in response.iter_bytes():
                    data.extend(chunk)
                    if len(data) > MAX_BYTES:
                        raise InventoryError('inventory response too large')
        return parse_inventory(json.loads(data))
    except (httpx.HTTPError, ValueError) as exc:
        raise InventoryError('local inventory request or response failed') from exc


SCHEMA = '''
CREATE TABLE IF NOT EXISTS ai_ollama_inventory_state (
 id INTEGER PRIMARY KEY CHECK (id=1), lease_token TEXT, lease_until INTEGER,
 source_origin TEXT, last_success_at INTEGER, last_count INTEGER
);
INSERT OR IGNORE INTO ai_ollama_inventory_state (id) VALUES (1);
CREATE TABLE IF NOT EXISTS ai_ollama_observations (
 name TEXT PRIMARY KEY COLLATE NOCASE, model_id TEXT REFERENCES ai_models(id),
 digest TEXT NOT NULL, size_bytes INTEGER NOT NULL, modified_at TEXT NOT NULL,
 present INTEGER NOT NULL CHECK (present IN (0,1)),
 first_seen_at INTEGER NOT NULL, last_seen_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS ai_ollama_observation_history (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, digest TEXT NOT NULL,
 size_bytes INTEGER NOT NULL, modified_at TEXT NOT NULL, observed_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ai_ollama_history_name ON ai_ollama_observation_history(name,observed_at);
'''


class OllamaInventory:
    def __init__(self, registry, clock=time.time):
        self.registry, self.clock = registry, clock
        with registry.connection() as conn:
            conn.executescript(SCHEMA)
            # Additive upgrade for databases created by early local pilots.
            conn.execute('BEGIN IMMEDIATE')
            columns = {row['name'] for row in conn.execute('PRAGMA table_info(ai_ollama_inventory_state)')}
            if 'source_origin' not in columns:
                conn.execute('ALTER TABLE ai_ollama_inventory_state ADD COLUMN source_origin TEXT')

    def _claim(self, origin):
        now = int(self.clock())
        token = uuid.uuid4().hex
        with self.registry.connection() as conn:
            conn.execute('BEGIN IMMEDIATE')
            state = conn.execute('SELECT source_origin FROM ai_ollama_inventory_state WHERE id=1').fetchone()
            if state['source_origin'] and state['source_origin'] != origin:
                raise InventoryError('inventory is bound to a different local origin')
            updated = conn.execute('''UPDATE ai_ollama_inventory_state SET lease_token=?,lease_until=?
                WHERE id=1 AND (lease_token IS NULL OR lease_until<=?)''',
                (token, now + LEASE_SECONDS, now))
            if updated.rowcount != 1:
                raise InventoryBusy('local inventory refresh already running')
        return token

    def refresh(self, origin, actor, transport=None):
        # Validate before claiming and never contact a caller-supplied URL from an API payload.
        origin = local_origin(origin)
        token = self._claim(origin)
        try:
            records = fetch_inventory(origin, transport)
            now = int(self.clock())
            with self.registry.connection() as conn:
                conn.execute('BEGIN IMMEDIATE')
                lease = conn.execute('SELECT lease_token,lease_until,source_origin FROM ai_ollama_inventory_state WHERE id=1').fetchone()
                if lease['lease_token'] != token or lease['lease_until'] <= now:
                    raise InventoryError('local inventory lease expired')
                if lease['source_origin'] and lease['source_origin'] != origin:
                    raise InventoryError('inventory is bound to a different local origin')
                # A successful complete snapshot may mark old observations absent;
                # it never deletes a model or changes its approval/execution flags.
                conn.execute('UPDATE ai_ollama_observations SET present=0')
                conflicts = 0
                for name, digest, size, modified in records:
                    previous = conn.execute('SELECT * FROM ai_ollama_observations WHERE name=? COLLATE NOCASE',
                                            (name,)).fetchone()
                    model_id = previous['model_id'] if previous else None
                    if previous and not model_id:
                        conflicts += 1
                    if not previous:
                        canonical = 'ollama-local:' + name
                        existing = conn.execute('SELECT id FROM ai_models WHERE canonical_name=? COLLATE NOCASE',
                                                (canonical,)).fetchone()
                        if existing:
                            # Never adopt or overwrite an existing owner-created model.
                            conflicts += 1
                        else:
                            model_id = str(uuid.uuid4())
                            conn.execute('''INSERT INTO ai_models
                                (id,canonical_name,display_name,capabilities,input_modalities,output_modalities)
                                VALUES(?,?,?,?,?,?)''', (model_id, canonical, name, '[]', '[]', '[]'))
                    if not previous or (previous['digest'], previous['size_bytes'], previous['modified_at']) != (digest, size, modified):
                        conn.execute('''INSERT INTO ai_ollama_observation_history
                            (id,name,digest,size_bytes,modified_at,observed_at) VALUES(?,?,?,?,?,?)''',
                            (str(uuid.uuid4()), name, digest, size, modified, now))
                    conn.execute('''INSERT INTO ai_ollama_observations
                        (name,model_id,digest,size_bytes,modified_at,present,first_seen_at,last_seen_at)
                        VALUES (?,?,?,?,?,1,?,?) ON CONFLICT(name) DO UPDATE SET
                        digest=excluded.digest,size_bytes=excluded.size_bytes,modified_at=excluded.modified_at,
                        present=1,last_seen_at=excluded.last_seen_at''',
                        (name, model_id, digest, size, modified, now, now))
                conn.execute('''UPDATE ai_ollama_inventory_state SET lease_token=NULL,lease_until=NULL,
                                source_origin=?,last_success_at=?,last_count=? WHERE id=1''', (origin, now, len(records)))
                self.registry._audit(conn, actor, 'ollama.inventory.refreshed', 'ollama-local', str(uuid.uuid4()))
            return {'received': len(records), 'name_conflicts': conflicts, 'observed_at': now,
                    'execution_authorized': False}
        finally:
            # Never clear another process's lease, including after expiry and reclaim.
            with self.registry.connection() as conn:
                conn.execute('''UPDATE ai_ollama_inventory_state SET lease_token=NULL,lease_until=NULL
                                WHERE id=1 AND lease_token=?''', (token,))

    def status(self):
        now = int(self.clock())
        with self.registry.connection() as conn:
            row = conn.execute('SELECT lease_token,lease_until,last_success_at,last_count FROM ai_ollama_inventory_state WHERE id=1').fetchone()
        return {'refresh_in_progress': bool(row['lease_token'] and row['lease_until'] > now),
                'last_success_at': row['last_success_at'], 'last_count': row['last_count']}

    def list(self, limit, offset):
        with self.registry.connection() as conn:
            rows = conn.execute('''SELECT name,model_id,digest,size_bytes,modified_at,present,
                                   first_seen_at,last_seen_at FROM ai_ollama_observations
                                   ORDER BY name LIMIT ? OFFSET ?''', (limit, offset)).fetchall()
        return [{**dict(row), 'present': bool(row['present']),
                 'observation': 'reported_by_local_ollama', 'execution_authorized': False} for row in rows]

    def history(self, name, limit, offset):
        with self.registry.connection() as conn:
            rows = conn.execute('''SELECT name,digest,size_bytes,modified_at,observed_at
                FROM ai_ollama_observation_history WHERE name=? COLLATE NOCASE
                ORDER BY observed_at DESC,rowid DESC LIMIT ? OFFSET ?''', (name, limit, offset)).fetchall()
        return [dict(row) for row in rows]


def build_ollama_inventory_router(inventory, owner_gate, pause_gate, actor_for_request, config):
    router = APIRouter(prefix='/api/v1/ai/ollama', tags=['AI intelligence'],
                       dependencies=[Depends(owner_gate)], route_class=PrivateValidationRoute)

    @router.post('/inventory/refresh')
    def refresh(request: Request, response: Response):
        pause_gate()
        response.headers['Cache-Control'] = 'no-store'
        enabled, origin = config()
        if not enabled:
            raise HTTPException(503, 'local inventory discovery disabled')
        try:
            return inventory.refresh(origin, actor_for_request(request))
        except InventoryBusy as exc:
            raise HTTPException(409, str(exc)) from exc
        except InventoryError as exc:
            raise HTTPException(503, str(exc)) from exc

    @router.get('/inventory')
    def list_inventory(response: Response, limit: int = Query(50, ge=1, le=100),
                       offset: int = Query(0, ge=0, le=100000)):
        response.headers['Cache-Control'] = 'no-store'
        return {'items': inventory.list(limit, offset), 'status': inventory.status(), 'execution_authorized': False}

    @router.get('/inventory/history')
    def history(response: Response, name: str = Query(min_length=1, max_length=160),
                limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=100000)):
        response.headers['Cache-Control'] = 'no-store'
        return {'items': inventory.history(name, limit, offset)}

    return router
