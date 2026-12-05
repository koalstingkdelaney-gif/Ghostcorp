"""Public advisory intake and owner-managed bounty opportunities.

No target scanning, exploit execution, submissions, credentials or network
access to user-provided URLs. The only remote source is GitHub's public API.
"""
from __future__ import annotations

import json
import re
import sqlite3
import ssl
import uuid
import time
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

from .ai_intelligence import PrivateValidationRoute, validate_url

GITHUB_ADVISORIES = 'https://api.github.com/advisories'
MAX_RESPONSE_BYTES = 2_000_000
GHSA_RE = re.compile(r'^GHSA-[23456789cfghjmpqrvwx]{4}-[23456789cfghjmpqrvwx]{4}-[23456789cfghjmpqrvwx]{4}$')
SEVERITIES = {'unknown', 'low', 'medium', 'high', 'critical'}


class SourceError(Exception):
    def __init__(self, message, retry_not_before=None):
        super().__init__(message)
        self.retry_not_before = retry_not_before


def retry_not_before(headers, now=None):
    """Respect source-provided retry/reset times; never use headers as URLs."""
    now = int(time.time() if now is None else now)
    times = []
    value = headers.get('Retry-After', '').strip()
    try:
        if value.isascii() and value.isdigit() and len(value) <= 12:
            times.append(now + int(value))
        elif value:
            times.append(int(parsedate_to_datetime(value).timestamp()))
    except (ValueError, TypeError, OverflowError):
        pass
    reset = headers.get('X-RateLimit-Reset', '').strip()
    if reset.isascii() and reset.isdigit() and len(reset) <= 12:
        times.append(int(reset))
    return max([now] + times)


class ProgramIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    policy_url: Annotated[str, StringConstraints(min_length=1, max_length=2048)]

    @field_validator('policy_url')
    @classmethod
    def url_is_https(cls, value):
        return validate_url(value)


def parse_advisories(value):
    if not isinstance(value, list) or len(value) > 25:
        raise SourceError('invalid advisory response')
    result = []
    seen = set()
    for item in value:
        if not isinstance(item, dict):
            raise SourceError('invalid advisory record')
        ident, summary, severity = item.get('ghsa_id'), item.get('summary'), item.get('severity')
        if (not isinstance(ident, str) or not GHSA_RE.fullmatch(ident)
                or not isinstance(summary, str) or not summary.strip() or len(summary) > 1000
                or not isinstance(severity, str) or severity not in SEVERITIES or ident in seen):
            raise SourceError('invalid advisory fields')
        seen.add(ident)
        cve = item.get('cve_id')
        if cve is not None and (not isinstance(cve, str) or not re.fullmatch(r'CVE-\d{4}-\d{4,}', cve)):
            raise SourceError('invalid CVE identifier')
        def timestamp(key, optional=False):
            raw = item.get(key)
            if raw is None and optional:
                return None
            if not isinstance(raw, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z', raw):
                raise SourceError('invalid advisory timestamp')
            try:
                datetime.strptime(raw, '%Y-%m-%dT%H:%M:%SZ')
            except ValueError as exc:
                raise SourceError('invalid advisory timestamp') from exc
            return raw
        result.append((ident, cve, summary.strip(), severity, timestamp('published_at'),
                       timestamp('updated_at'), timestamp('withdrawn_at', optional=True)))
    return result


def fetch_advisories(transport=None):
    try:
        with httpx.Client(timeout=httpx.Timeout(10.0), follow_redirects=False,
                          verify=ssl.create_default_context(), transport=transport) as client:
            with client.stream('GET', GITHUB_ADVISORIES,
                               params={'per_page': 25, 'sort': 'updated', 'direction': 'desc', 'type': 'reviewed'},
                               headers={'Accept': 'application/vnd.github+json',
                                        'User-Agent': 'GhostCorp-security-intelligence'}) as response:
                if response.status_code != 200:
                    raise SourceError('GitHub advisory source unavailable or rate limited',
                                      retry_not_before(response.headers))
                data = bytearray()
                for chunk in response.iter_bytes():
                    data.extend(chunk)
                    if len(data) > MAX_RESPONSE_BYTES:
                        raise SourceError('advisory response too large')
        return parse_advisories(json.loads(data))
    except (httpx.HTTPError, ValueError) as exc:
        raise SourceError('GitHub advisory source request or response failed') from exc


SCHEMA = '''
CREATE TABLE IF NOT EXISTS security_advisories (
 ghsa_id TEXT PRIMARY KEY, cve_id TEXT, summary TEXT NOT NULL, severity TEXT NOT NULL,
 published_at TEXT NOT NULL, updated_at TEXT NOT NULL, withdrawn_at TEXT,
 retrieved_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS security_advisories_updated ON security_advisories(updated_at DESC);
CREATE TABLE IF NOT EXISTS security_bounty_programs (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, policy_url TEXT NOT NULL UNIQUE,
 scope_verification TEXT NOT NULL DEFAULT 'unreviewed',
 research_authorization TEXT NOT NULL DEFAULT 'not_granted',
 created_at TEXT NOT NULL
);
'''


class SecurityIntelligence:
    def __init__(self, registry):
        self.registry = registry
        with registry.connection() as conn:
            conn.executescript(SCHEMA)

    def refresh(self, actor, transport=None):
        records = fetch_advisories(transport)
        now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        with self.registry.connection() as conn:
            self.write_records(conn, records, now, actor)
        return {'received': len(records), 'retrieved_at': now, 'source': GITHUB_ADVISORIES,
                'scope': 'latest 25 GitHub-reviewed advisories only', 'testing_authorized': False}

    def write_records(self, conn, records, now, actor):
        """Persist already validated records and their audit in caller's transaction."""
        for row in records:
            conn.execute('''INSERT INTO security_advisories
              (ghsa_id,cve_id,summary,severity,published_at,updated_at,withdrawn_at,retrieved_at)
              VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(ghsa_id) DO UPDATE SET
              cve_id=excluded.cve_id,summary=excluded.summary,severity=excluded.severity,
              published_at=excluded.published_at,updated_at=excluded.updated_at,
              withdrawn_at=excluded.withdrawn_at,retrieved_at=excluded.retrieved_at
              WHERE excluded.updated_at >= security_advisories.updated_at''', (*row, now))
        self.registry._audit(conn, actor, 'security.advisories.refreshed',
                             'github-public-advisories', str(uuid.uuid4()))

    def list_advisories(self, limit, offset, severity):
        where = ' WHERE severity=?' if severity else ''
        args = (severity,) if severity else ()
        with self.registry.connection() as conn:
            rows = conn.execute('SELECT * FROM security_advisories' + where +
                                ' ORDER BY updated_at DESC,ghsa_id LIMIT ? OFFSET ?', (*args, limit, offset)).fetchall()
        items = [dict(row) for row in rows]
        for item in items:
            item['source_url'] = 'https://github.com/advisories/' + item['ghsa_id']
            item['source'] = 'GitHub Advisory Database'
        return items

    def add_program(self, payload, actor):
        ident = str(uuid.uuid4())
        now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        with self.registry.connection() as conn:
            if conn.execute('SELECT 1 FROM security_bounty_programs WHERE policy_url=?', (payload.policy_url,)).fetchone():
                raise ValueError('policy URL already registered')
            try:
                conn.execute('INSERT INTO security_bounty_programs(id,name,policy_url,created_at) VALUES(?,?,?,?)',
                             (ident, payload.name, payload.policy_url, now))
            except sqlite3.IntegrityError as exc:
                if (exc.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_UNIQUE
                        and 'security_bounty_programs.policy_url' in str(exc)):
                    raise ValueError('policy URL already registered') from exc
                raise
            self.registry._audit(conn, actor, 'security.bounty.registered', ident, str(uuid.uuid4()))
            return dict(conn.execute('SELECT * FROM security_bounty_programs WHERE id=?', (ident,)).fetchone())

    def list_programs(self, limit, offset):
        with self.registry.connection() as conn:
            return [dict(row) for row in conn.execute(
                'SELECT * FROM security_bounty_programs ORDER BY created_at DESC,id LIMIT ? OFFSET ?', (limit, offset))]


def build_security_router(service, owner_gate, pause_gate, actor_for_request):
    router = APIRouter(prefix='/api/v1/security', tags=['Security intelligence'],
                       dependencies=[Depends(owner_gate)], route_class=PrivateValidationRoute)

    @router.post('/advisories/refresh')
    def refresh(request: Request):
        pause_gate()
        try:
            return service.refresh(actor_for_request(request))
        except SourceError as exc:
            raise HTTPException(503, str(exc)) from exc

    @router.get('/advisories')
    def advisories(response: Response, limit: int = Query(50, ge=1, le=100),
                   offset: int = Query(0, ge=0), severity: str | None = None):
        if severity is not None and severity not in SEVERITIES:
            raise HTTPException(422, 'invalid severity')
        response.headers['Cache-Control'] = 'no-store'
        return {'items': service.list_advisories(limit, offset, severity), 'limit': limit, 'offset': offset,
                'attribution': 'GitHub Advisory Database — https://github.com/github/advisory-database'}

    @router.post('/bounty-programs', status_code=201)
    def add_program(payload: ProgramIn, request: Request):
        pause_gate()
        try:
            return service.add_program(payload, actor_for_request(request))
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    @router.get('/bounty-programs')
    def programs(response: Response, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
        response.headers['Cache-Control'] = 'no-store'
        return {'items': service.list_programs(limit, offset), 'limit': limit, 'offset': offset,
                'testing_authorized': False}

    return router
