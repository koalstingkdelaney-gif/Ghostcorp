"""Narrow, revocable credentials for remote scheduled collection ticks.

Remote triggers never submit URLs or data and cannot access owner APIs. All
collection and durable state stay on the existing single coordinator.
"""
import hashlib
import secrets
import time
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from typing import Annotated

from .ai_intelligence import PrivateValidationRoute

MAX_ACTIVE_TRIGGERS = 30
MIN_TICK_SECONDS = 60

SCHEMA = '''
CREATE TABLE IF NOT EXISTS collection_trigger_credentials (
 id TEXT PRIMARY KEY, label TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE,
 created_at INTEGER NOT NULL, expires_at INTEGER NOT NULL,
 revoked_at INTEGER, last_used_at INTEGER
);
'''


class TriggerIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80,
                                             pattern=r'^[A-Za-z0-9 ._-]+$')]
    lifetime_days: int = Field(default=30, strict=True, ge=1, le=90)


class TriggerCredentials:
    def __init__(self, registry, clock=time.time):
        self.registry = registry
        self.clock = clock
        with registry.connection() as conn:
            conn.executescript(SCHEMA)

    def issue(self, label, lifetime_days, actor):
        now = int(self.clock())
        token = secrets.token_urlsafe(36)
        ident = str(uuid.uuid4())
        with self.registry.connection() as conn:
            conn.execute('BEGIN IMMEDIATE')
            count = conn.execute('''SELECT count(*) FROM collection_trigger_credentials
                 WHERE revoked_at IS NULL AND expires_at>?''', (now,)).fetchone()[0]
            if count >= MAX_ACTIVE_TRIGGERS:
                raise ValueError('active trigger limit reached')
            conn.execute('''INSERT INTO collection_trigger_credentials
                 (id,label,token_hash,created_at,expires_at) VALUES (?,?,?,?,?)''',
                 (ident, label, hashlib.sha256(token.encode()).hexdigest(), now,
                  now + lifetime_days * 86400))
            self.registry._audit(conn, actor, 'collection.trigger.issued', ident, str(uuid.uuid4()))
        return {'id': ident, 'label': label, 'expires_at': now + lifetime_days * 86400,
                'token': token, 'warning': 'Shown once; keep private.'}

    def list(self, limit=50, offset=0):
        now = int(self.clock())
        with self.registry.connection() as conn:
            rows = conn.execute('''SELECT id,label,created_at,expires_at,revoked_at,last_used_at
                FROM collection_trigger_credentials ORDER BY created_at DESC,id LIMIT ? OFFSET ?''', (limit, offset)).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            item['status'] = ('revoked' if item['revoked_at'] is not None else
                              'expired' if item['expires_at'] <= now else 'active')
            items.append(item)
        return items

    def revoke(self, ident, actor):
        now = int(self.clock())
        with self.registry.connection() as conn:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute('SELECT revoked_at FROM collection_trigger_credentials WHERE id=?', (ident,)).fetchone()
            if not row:
                raise LookupError('trigger not found')
            if row['revoked_at'] is None:
                conn.execute('UPDATE collection_trigger_credentials SET revoked_at=? WHERE id=?', (now, ident))
                self.registry._audit(conn, actor, 'collection.trigger.revoked', ident, str(uuid.uuid4()))

    def consume(self, token):
        if not isinstance(token, str) or not 32 <= len(token) <= 128 or not token.isascii():
            return 'unauthorized'
        digest = hashlib.sha256(token.encode('ascii')).hexdigest()
        now = int(self.clock())
        with self.registry.connection() as conn:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute('''SELECT id,last_used_at FROM collection_trigger_credentials
                 WHERE token_hash=? AND revoked_at IS NULL AND expires_at>?''', (digest, now)).fetchone()
            if not row:
                return 'unauthorized'
            if row['last_used_at'] is not None and now - row['last_used_at'] < MIN_TICK_SECONDS:
                return 'rate_limited'
            conn.execute('UPDATE collection_trigger_credentials SET last_used_at=? WHERE id=?', (now, row['id']))
        return 'ok'


def build_collection_trigger_router(credentials, scheduler, owner_gate, pause_gate, actor_for_request):
    router = APIRouter(prefix='/api/v1/collection', tags=['Collection'], route_class=PrivateValidationRoute)
    admin = [Depends(owner_gate)]

    @router.post('/triggers', status_code=201, dependencies=admin)
    def issue(payload: TriggerIn, request: Request, response: Response):
        pause_gate()
        response.headers['Cache-Control'] = 'no-store'
        try:
            return credentials.issue(payload.label, payload.lifetime_days, actor_for_request(request))
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    @router.get('/triggers', dependencies=admin)
    def list_triggers(response: Response, limit: int = Query(50, ge=1, le=100),
                      offset: int = Query(0, ge=0, le=100000)):
        response.headers['Cache-Control'] = 'no-store'
        return {'items': credentials.list(limit, offset), 'max_active': MAX_ACTIVE_TRIGGERS}

    @router.delete('/triggers/{trigger_id}', dependencies=admin)
    def revoke(trigger_id: uuid.UUID, request: Request, response: Response):
        response.headers['Cache-Control'] = 'no-store'
        try:
            credentials.revoke(str(trigger_id), actor_for_request(request))
            return {'revoked': True}
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc

    @router.post('/tick')
    def tick(response: Response, authorization: str = Header(default='')):
        response.headers['Cache-Control'] = 'no-store'
        scheme, _, token = authorization.partition(' ')
        result = credentials.consume(token if scheme.lower() == 'bearer' else '')
        if result == 'unauthorized':
            raise HTTPException(401, 'invalid trigger credential')
        if result == 'rate_limited':
            raise HTTPException(429, 'trigger rate limit reached', headers={'Retry-After': str(MIN_TICK_SECONDS)})
        pause_gate()
        outcome = scheduler.run_once()
        if outcome == 'source_error':
            raise HTTPException(503, 'collection source unavailable')
        return {'outcome': outcome}

    return router
