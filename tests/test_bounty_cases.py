import sqlite3
import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import main
from app.ai_intelligence import AIRegistry
from app.agent_workspaces import AgentWorkspaceManager
from app.artifact_quarantine import ArtifactQuarantine
from app.bounty_cases import BountyCases, build_bounty_cases_router
from app.security_intelligence import ProgramIn, SecurityIntelligence


def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'FEDERATION_ADMIN_TOKEN', 'admin-secret')
    monkeypatch.setattr(main.settings, 'paused', False)
    db = str(tmp_path / 'db.sqlite')
    registry = AIRegistry(db)
    security = SecurityIntelligence(registry)
    program = security.add_program(ProgramIn(name='Example', policy_url='https://example.org/policy'), 'owner')
    cases = BountyCases(registry)
    app = FastAPI()
    app.include_router(build_bounty_cases_router(cases, main.require_federation_admin,
                                                 main.guard_mutation, main.ai_registry_actor))
    return db, registry, program, cases, TestClient(app)


def test_case_owner_only_idempotent_audited_and_not_a_submission(tmp_path, monkeypatch):
    db, registry, program, cases, client = setup(tmp_path, monkeypatch)
    payload = {'program_id': program['id'], 'idempotency_key': 'unique-key-123456',
               'title': 'Potential issue', 'asset_url': 'https://example.org/app'}
    headers = {'x-federation-admin': 'admin-secret'}
    assert client.post('/api/v1/security/bounty-cases', json=payload).status_code == 403
    response = client.post('/api/v1/security/bounty-cases', json=payload, headers=headers)
    assert response.status_code == 201
    assert response.headers['cache-control'] == 'no-store'
    case = response.json()
    assert case['status'] == 'DRAFT' and not case['submitted'] and not case['testing_authorized']
    assert '[reviewed fix required]' in case['report_template']
    assert client.get('/api/v1/security/bounty-cases').status_code == 403
    assert client.get('/api/v1/security/bounty-cases', headers=headers).json()['items'][0]['id'] == case['id']
    assert client.get('/api/v1/security/bounty-cases/' + case['id']).status_code == 403
    assert client.get('/api/v1/security/bounty-cases/' + case['id'], headers=headers).json() == case
    assert client.post('/api/v1/security/bounty-cases', json=payload, headers=headers).status_code == 200
    assert client.post('/api/v1/security/bounty-cases', json={**payload, 'title': 'Different'}, headers=headers).status_code == 409
    assert client.post('/api/v1/security/bounty-cases', json={**payload, 'extra': 'ignored?'}, headers=headers).status_code == 422
    assert client.post('/api/v1/security/bounty-cases', json={**payload, 'asset_url': 'https://u:p@example.org'}, headers=headers).status_code == 422
    with registry.connection() as conn:
        assert conn.execute('SELECT count(*) FROM security_bounty_cases').fetchone()[0] == 1
        assert conn.execute("SELECT count(*) FROM ai_registry_audit WHERE action='security.bounty.case_created'").fetchone()[0] == 1
    monkeypatch.setattr(main.settings, 'paused', True)
    assert client.post('/api/v1/security/bounty-cases', json=payload, headers=headers).status_code == 503


def test_links_only_existing_quarantine_artifact(tmp_path, monkeypatch):
    db, _, program, _, client = setup(tmp_path, monkeypatch)
    root, quarantine_root = tmp_path / 'workspaces', tmp_path / 'quarantine'
    quarantine_root.mkdir(mode=0o700)
    manager = AgentWorkspaceManager(db, str(root))
    workspace = manager.create('agent_123', 600)
    (root / workspace['workspace_id'] / 'patch.txt').write_text('unverified suggested patch')
    quarantine = ArtifactQuarantine(db, str(root), str(quarantine_root))
    artifact = quarantine.quarantine(workspace['workspace_id'], 'patch.txt')
    payload = {'program_id': program['id'], 'idempotency_key': 'artifact-key-12345',
               'title': 'Review patch', 'asset_url': 'https://example.org/app',
               'artifact_id': artifact['artifact_id']}
    headers = {'x-federation-admin': 'admin-secret'}
    assert client.post('/api/v1/security/bounty-cases', json={**payload, 'artifact_id': 'gca_' + '0' * 32}, headers=headers).status_code == 404
    result = client.post('/api/v1/security/bounty-cases', json=payload, headers=headers)
    assert result.status_code == 201
    assert result.json()['artifact_sha256'] == artifact['sha256']
    assert result.json()['artifact_released'] is False
    assert quarantine.list()[0]['status'] == 'QUARANTINED'
    assert client.post('/api/v1/security/bounty-cases', json={**payload, 'program_id': str(uuid.uuid4()), 'idempotency_key': 'another-key-123456'}, headers=headers).status_code == 404


def test_case_audit_failure_rolls_back(tmp_path, monkeypatch):
    _, registry, program, _, client = setup(tmp_path, monkeypatch)
    with registry.connection() as conn:
        conn.execute("CREATE TRIGGER fail_case BEFORE INSERT ON ai_registry_audit BEGIN SELECT RAISE(ABORT, 'failure'); END")
    with pytest.raises(sqlite3.IntegrityError):
        client.post('/api/v1/security/bounty-cases', headers={'x-federation-admin': 'admin-secret'},
                    json={'program_id': program['id'], 'idempotency_key': 'unique-key-123456',
                          'title': 'Potential issue', 'asset_url': 'https://example.org/'})
    with registry.connection() as conn:
        assert conn.execute('SELECT count(*) FROM security_bounty_cases').fetchone()[0] == 0
