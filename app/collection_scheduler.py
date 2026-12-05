"""Opt-in, fixed-source advisory collector with durable leases and fencing.

Not a general-purpose crawler: no arbitrary URLs, signup, or form submission.
"""
import time
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, StrictBool

from .ai_intelligence import PrivateValidationRoute
from .security_intelligence import SourceError, fetch_advisories

SOURCE = 'github-public-advisories'
INTERVAL_SECONDS = 3600
LEASE_SECONDS = 120
MAX_BACKOFF_SECONDS = 86400

SCHEMA = '''
CREATE TABLE IF NOT EXISTS collection_source_state (
 source TEXT PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 0,
 next_run_at INTEGER NOT NULL DEFAULT 0, lease_token TEXT, lease_until INTEGER,
 failure_count INTEGER NOT NULL DEFAULT 0, last_started_at INTEGER,
 last_success_at INTEGER, last_failure_at INTEGER, last_result TEXT,
 last_received INTEGER
);
'''


class EnabledIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    enabled: StrictBool


class AdvisoryScheduler:
    def __init__(self, security, clock=time.time):
        self.security = security
        self.registry = security.registry
        self.clock = clock
        with self.registry.connection() as conn:
            conn.executescript(SCHEMA)
            conn.execute('INSERT OR IGNORE INTO collection_source_state (source) VALUES (?)', (SOURCE,))

    def status(self):
        with self.registry.connection() as conn:
            row = conn.execute('''SELECT source,enabled,next_run_at,lease_until,failure_count,
                 last_started_at,last_success_at,last_failure_at,last_result,last_received
                 FROM collection_source_state WHERE source=?''', (SOURCE,)).fetchone()
        data = dict(row)
        data['enabled'] = bool(data['enabled'])
        data['interval_seconds'] = INTERVAL_SECONDS
        data['source_scope'] = 'latest 25 GitHub-reviewed public advisories'
        return data

    def set_enabled(self, enabled, actor):
        with self.registry.connection() as conn:
            conn.execute('BEGIN IMMEDIATE')
            # Disable also invalidates any in-flight lease; a resumed worker cannot write.
            if enabled:
                conn.execute('UPDATE collection_source_state SET enabled=1 WHERE source=?', (SOURCE,))
            else:
                conn.execute('UPDATE collection_source_state SET enabled=0,lease_token=NULL,lease_until=NULL WHERE source=?', (SOURCE,))
            self.registry._audit(conn, actor, 'collection.source.enabled' if enabled else 'collection.source.disabled',
                                 SOURCE, str(uuid.uuid4()))
        return self.status()

    def claim(self):
        now = int(self.clock())
        token = uuid.uuid4().hex
        with self.registry.connection() as conn:
            conn.execute('BEGIN IMMEDIATE')
            cursor = conn.execute('''UPDATE collection_source_state SET lease_token=?, lease_until=?, last_started_at=?
                WHERE source=? AND enabled=1 AND next_run_at<=?
                AND (lease_token IS NULL OR lease_until<=?)''',
                (token, now + LEASE_SECONDS, now, SOURCE, now, now))
            return token if cursor.rowcount == 1 else None

    def _valid_lease(self, conn, token, now):
        return conn.execute('''SELECT failure_count FROM collection_source_state
            WHERE source=? AND enabled=1 AND lease_token=? AND lease_until>?''',
            (SOURCE, token, now)).fetchone()

    def run_once(self, transport=None):
        token = self.claim()
        if token is None:
            return 'idle'
        try:
            records = fetch_advisories(transport)
        except SourceError as exc:
            now = int(self.clock())
            with self.registry.connection() as conn:
                conn.execute('BEGIN IMMEDIATE')
                state = self._valid_lease(conn, token, now)
                if not state:
                    return 'lease_lost'
                failures = min(state['failure_count'] + 1, 100)
                delay = min(INTERVAL_SECONDS * (2 ** min(failures - 1, 5)), MAX_BACKOFF_SECONDS)
                next_run = max(now + delay, exc.retry_not_before or 0)
                conn.execute('''UPDATE collection_source_state SET failure_count=?,last_failure_at=?,
                     last_result='source_error',next_run_at=?,lease_token=NULL,lease_until=NULL WHERE source=?''',
                     (failures, now, next_run, SOURCE))
                self.registry._audit(conn, 'scheduled_collector', 'collection.source.failed', SOURCE, str(uuid.uuid4()))
            return 'source_error'
        now = int(self.clock())
        stamp = datetime.fromtimestamp(now, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        with self.registry.connection() as conn:
            conn.execute('BEGIN IMMEDIATE')
            if not self._valid_lease(conn, token, now):
                return 'lease_lost'
            self.security.write_records(conn, records, stamp, 'scheduled_collector')
            conn.execute('''UPDATE collection_source_state SET failure_count=0,last_success_at=?,
                 last_result='success',last_received=?,next_run_at=?,lease_token=NULL,lease_until=NULL
                 WHERE source=?''', (now, len(records), now + INTERVAL_SECONDS, SOURCE))
            self.registry._audit(conn, 'scheduled_collector', 'collection.source.succeeded', SOURCE, str(uuid.uuid4()))
        return 'success'


def build_collection_router(scheduler, owner_gate, pause_gate, actor_for_request):
    router = APIRouter(prefix='/api/v1/collection', tags=['Collection'],
                       dependencies=[Depends(owner_gate)], route_class=PrivateValidationRoute)

    @router.get('/sources/github-advisories')
    def status(response: Response):
        response.headers['Cache-Control'] = 'no-store'
        return scheduler.status()

    @router.put('/sources/github-advisories')
    def configure(payload: EnabledIn, request: Request, response: Response):
        # Emergency stop remains available even if the general mutation gate is paused.
        if payload.enabled:
            pause_gate()
        response.headers['Cache-Control'] = 'no-store'
        return scheduler.set_enabled(payload.enabled, actor_for_request(request))

    return router
