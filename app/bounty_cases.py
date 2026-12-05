"""Private bounty case preparation: no execution, email or submission."""
import uuid
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

from .ai_intelligence import PrivateValidationRoute, validate_url


class CaseIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    program_id: uuid.UUID
    idempotency_key: Annotated[str, StringConstraints(min_length=16, max_length=128,
                                                       pattern=r'^[A-Za-z0-9_-]+$')]
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=160)]
    asset_url: Annotated[str, StringConstraints(min_length=1, max_length=2048)]
    artifact_id: Annotated[str, StringConstraints(pattern=r'^gca_[a-f0-9]{32}$')] | None = None

    @field_validator('asset_url')
    @classmethod
    def safe_url(cls, value):
        return validate_url(value)

    @field_validator('title')
    @classmethod
    def no_controls(cls, value):
        if any(ord(char) < 32 or ord(char) == 127 for char in value):
            raise ValueError('title must not contain control characters')
        return value


SCHEMA = '''
CREATE TABLE IF NOT EXISTS security_bounty_cases (
 id TEXT PRIMARY KEY, program_id TEXT NOT NULL REFERENCES security_bounty_programs(id),
 idempotency_key TEXT NOT NULL UNIQUE, title TEXT NOT NULL, asset_url TEXT NOT NULL,
 artifact_id TEXT, artifact_sha256 TEXT, status TEXT NOT NULL DEFAULT 'DRAFT',
 created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS security_bounty_cases_program ON security_bounty_cases(program_id);
'''


class BountyCases:
    def __init__(self, registry):
        self.registry = registry
        with registry.connection() as conn:
            conn.executescript(SCHEMA)

    def create(self, payload, actor):
        now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        program_id = str(payload.program_id)
        with self.registry.connection() as conn:
            conn.execute('BEGIN IMMEDIATE')
            existing = conn.execute('SELECT * FROM security_bounty_cases WHERE idempotency_key=?',
                                    (payload.idempotency_key,)).fetchone()
            if existing:
                if (existing['program_id'], existing['title'], existing['asset_url'], existing['artifact_id']) != (
                        program_id, payload.title, payload.asset_url, payload.artifact_id):
                    raise ValueError('idempotency key already used with different case data')
                return self._case(conn, existing['id']), False
            if not conn.execute('SELECT 1 FROM security_bounty_programs WHERE id=?', (program_id,)).fetchone():
                raise LookupError('bounty program not found')
            artifact_hash = None
            if payload.artifact_id:
                table = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='quarantined_artifacts'").fetchone()
                artifact = (conn.execute('SELECT sha256,status FROM quarantined_artifacts WHERE artifact_id=?',
                                         (payload.artifact_id,)).fetchone() if table else None)
                if not artifact or artifact['status'] != 'QUARANTINED':
                    raise LookupError('quarantined artifact not found')
                artifact_hash = artifact['sha256']
            ident = str(uuid.uuid4())
            conn.execute('''INSERT INTO security_bounty_cases
                (id,program_id,idempotency_key,title,asset_url,artifact_id,artifact_sha256,created_at)
                VALUES(?,?,?,?,?,?,?,?)''',
                (ident, program_id, payload.idempotency_key, payload.title, payload.asset_url,
                 payload.artifact_id, artifact_hash, now))
            self.registry._audit(conn, actor, 'security.bounty.case_created', ident, str(uuid.uuid4()))
            return self._case(conn, ident), True

    @staticmethod
    def _case(conn, ident):
        row = conn.execute('''SELECT c.id,c.program_id,c.title,c.asset_url,c.artifact_id,c.artifact_sha256,
                              c.status,c.created_at,p.name AS program_name,p.policy_url,
                              p.scope_verification,p.research_authorization
                              FROM security_bounty_cases c JOIN security_bounty_programs p ON p.id=c.program_id
                              WHERE c.id=?''', (ident,)).fetchone()
        if not row:
            return None
        result = dict(row)
        result['report_template'] = (
            'UNSUBMITTED DRAFT — verify program scope and submission rules before testing or reporting.\n'
            'Title: ' + result['title'] + '\nAsset: ' + result['asset_url'] +
            '\nProgram policy: ' + result['policy_url'] +
            '\n\nImpact: [human review required]\nReproduction: [authorized evidence required]'
            '\nProposed fix: [reviewed fix required]\nTest results: [verified results required]'
            '\n\nDo not include bank details, credentials, or other people’s private data.'
        )
        result['submitted'] = False
        result['testing_authorized'] = False
        result['artifact_released'] = False
        return result

    def list(self, limit, offset):
        with self.registry.connection() as conn:
            rows = conn.execute("""SELECT id,program_id,title,status,created_at
                                   FROM security_bounty_cases ORDER BY created_at DESC,id DESC
                                   LIMIT ? OFFSET ?""", (limit, offset)).fetchall()
            return [dict(row) for row in rows]

    def get(self, ident):
        with self.registry.connection() as conn:
            return self._case(conn, ident)


def build_bounty_cases_router(service, owner_gate, pause_gate, actor_for_request):
    router = APIRouter(prefix='/api/v1/security', tags=['Security intelligence'],
                       dependencies=[Depends(owner_gate)], route_class=PrivateValidationRoute)

    @router.post('/bounty-cases', status_code=201)
    def create(payload: CaseIn, request: Request, response: Response):
        pause_gate()
        response.headers['Cache-Control'] = 'no-store'
        try:
            case, created = service.create(payload, actor_for_request(request))
            response.status_code = 201 if created else 200
            return case
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    @router.get('/bounty-cases')
    def list_cases(response: Response, limit: int = Query(25, ge=1, le=100),
                   offset: int = Query(0, ge=0, le=100000)):
        response.headers['Cache-Control'] = 'no-store'
        return {'items': service.list(limit, offset)}

    @router.get('/bounty-cases/{case_id}')
    def get(case_id: uuid.UUID, response: Response):
        response.headers['Cache-Control'] = 'no-store'
        case = service.get(str(case_id))
        if not case:
            raise HTTPException(404, 'case not found')
        return case

    return router
