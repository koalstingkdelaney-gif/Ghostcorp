import sqlite3

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import main
from app.ai_intelligence import AIRegistry
from app.security_intelligence import (GITHUB_ADVISORIES, MAX_RESPONSE_BYTES, SecurityIntelligence,
                                       SourceError, build_security_router, fetch_advisories)


def sample(updated='2026-01-02T00:00:00Z', summary='Test advisory'):
    return {'ghsa_id': 'GHSA-9239-v992-p74f', 'cve_id': 'CVE-2026-12345', 'summary': summary,
            'severity': 'high', 'published_at': '2026-01-01T00:00:00Z', 'updated_at': updated,
            'withdrawn_at': None}


def transport_for(body, status=200):
    def handler(request):
        assert str(request.url).startswith(GITHUB_ADVISORIES + '?')
        assert request.method == 'GET' and request.url.params['per_page'] == '25'
        assert 'authorization' not in request.headers
        return httpx.Response(status, json=body)
    return httpx.MockTransport(handler)


def test_refresh_is_persistent_attributed_idempotent_and_does_not_overwrite_newer(tmp_path):
    registry = AIRegistry(str(tmp_path / 'security.db'))
    service = SecurityIntelligence(registry)
    result = service.refresh('test', transport_for([sample()]))
    assert result['received'] == 1 and not result['testing_authorized']
    service.refresh('test', transport_for([sample('2026-01-01T00:00:00Z', 'stale')]))
    item = SecurityIntelligence(AIRegistry(registry.path)).list_advisories(10, 0, 'high')[0]
    assert item['summary'] == 'Test advisory'
    assert item['source_url'] == 'https://github.com/advisories/GHSA-9239-v992-p74f'
    with registry.connection() as conn:
        assert conn.execute('SELECT count(*) FROM security_advisories').fetchone()[0] == 1
        assert conn.execute("SELECT count(*) FROM ai_registry_audit WHERE action='security.advisories.refreshed'").fetchone()[0] == 2


def test_bad_or_rate_limited_source_never_writes(tmp_path):
    service = SecurityIntelligence(AIRegistry(str(tmp_path / 'security.db')))
    for body, status in [([sample()], 429), ([sample(), sample()], 200),
                         ([{**sample(), 'severity': {}}], 200),
                         ([{**sample(), 'updated_at': 'invalid'}], 200), ({}, 200)]:
        with pytest.raises(SourceError):
            service.refresh('test', transport_for(body, status))
    assert service.list_advisories(10, 0, None) == []


def test_limits_source_size_and_does_not_follow_redirects():
    large = httpx.MockTransport(lambda req: httpx.Response(200, content=b'x' * (MAX_RESPONSE_BYTES + 1)))
    with pytest.raises(SourceError, match='too large'):
        fetch_advisories(large)
    redir = httpx.MockTransport(lambda req: httpx.Response(302, headers={'Location': 'http://127.0.0.1/'}))
    with pytest.raises(SourceError):
        fetch_advisories(redir)


def test_catalog_and_api_are_owner_only_paused_and_never_authorize_scanning(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'FEDERATION_ADMIN_TOKEN', 'admin-secret')
    monkeypatch.setattr(main.settings, 'paused', False)
    service = SecurityIntelligence(AIRegistry(str(tmp_path / 'api.db')))
    api = FastAPI()
    api.include_router(build_security_router(service, main.require_federation_admin, main.guard_mutation,
                                             main.ai_registry_actor))
    client = TestClient(api)
    assert client.get('/api/v1/security/advisories').status_code == 403
    assert client.post('/api/v1/security/bounty-programs', json={}).status_code == 403
    headers = {'x-federation-admin': 'admin-secret'}
    payload = {'name': 'Example', 'policy_url': 'https://example.org/policy'}
    response = client.post('/api/v1/security/bounty-programs', headers=headers, json=payload)
    assert response.status_code == 201
    assert response.json()['research_authorization'] == 'not_granted'
    assert response.json()['scope_verification'] == 'unreviewed'
    assert client.post('/api/v1/security/bounty-programs', headers=headers, json=payload).status_code == 409
    assert client.post('/api/v1/security/bounty-programs', headers=headers,
                       json={**payload, 'policy_url': 'https://u:p@example.org/'}).status_code == 422
    assert client.get('/api/v1/security/bounty-programs', headers=headers).json()['testing_authorized'] is False
    assert client.get('/api/v1/security/advisories?severity=bad', headers=headers).status_code == 422
    monkeypatch.setattr(main.settings, 'paused', True)
    assert client.post('/api/v1/security/advisories/refresh', headers=headers).status_code == 503
    assert client.post('/api/v1/security/bounty-programs', headers=headers, json=payload).status_code == 503


def test_failed_audit_rolls_back_new_program(tmp_path):
    from app.security_intelligence import ProgramIn
    service = SecurityIntelligence(AIRegistry(str(tmp_path / 'rollback.db')))
    with service.registry.connection() as conn:
        conn.execute("CREATE TRIGGER audit_failure BEFORE INSERT ON ai_registry_audit BEGIN SELECT RAISE(ABORT, 'failed'); END")
    with pytest.raises(sqlite3.IntegrityError):
        service.add_program(ProgramIn(name='Test', policy_url='https://example.org/policy'), 'test')
    assert service.list_programs(10, 0) == []


def test_scheduled_refresh_is_disabled_by_default_and_respects_pause(monkeypatch, tmp_path):
    from scripts import refresh_security_advisories as runner
    monkeypatch.delenv('GHOSTCORP_SECURITY_ADVISORIES_ENABLED', raising=False)
    monkeypatch.setenv('AGENCY_DB_PATH', str(tmp_path / 'job.db'))
    assert runner.main() == 0
    assert not (tmp_path / 'job.db').exists()
    monkeypatch.setenv('GHOSTCORP_SECURITY_ADVISORIES_ENABLED', '1')
    monkeypatch.setenv('AGENCY_PAUSED', '1')
    assert runner.main() == 0
    assert not (tmp_path / 'job.db').exists()
    monkeypatch.setenv('AGENCY_PAUSED', '0')
    monkeypatch.setenv('AGENCY_DB_PATH', ':memory:')
    assert runner.main() == 2


def test_scheduled_refresh_runs_once_without_retries(monkeypatch, tmp_path):
    from scripts import refresh_security_advisories as runner
    monkeypatch.setenv('GHOSTCORP_SECURITY_ADVISORIES_ENABLED', '1')
    monkeypatch.setenv('AGENCY_PAUSED', '0')
    monkeypatch.setenv('AGENCY_DB_PATH', str(tmp_path / 'job.db'))
    calls = []
    def refresh(self, actor):
        calls.append(actor)
        raise SourceError('offline')
    monkeypatch.setattr(runner.SecurityIntelligence, 'refresh', refresh)
    assert runner.main() == 1
    assert calls == ['scheduled_advisory_refresh']
