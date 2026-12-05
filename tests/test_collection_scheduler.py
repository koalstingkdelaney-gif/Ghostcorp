import sqlite3
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import main
from app.ai_intelligence import AIRegistry
from app.collection_scheduler import AdvisoryScheduler, build_collection_router, INTERVAL_SECONDS, LEASE_SECONDS
from app.security_intelligence import SecurityIntelligence, retry_not_before


def advisory():
    return {'ghsa_id': 'GHSA-9239-v992-p74f', 'cve_id': None, 'summary': 'Public advisory',
            'severity': 'high', 'published_at': '2026-01-01T00:00:00Z',
            'updated_at': '2026-01-02T00:00:00Z', 'withdrawn_at': None}


def setup(tmp_path, clock):
    registry = AIRegistry(str(tmp_path / 'collection.db'))
    security = SecurityIntelligence(registry)
    return registry, security, AdvisoryScheduler(security, clock=lambda: clock[0])


def mock(status=200, headers=None):
    return httpx.MockTransport(lambda req: httpx.Response(status, json=[advisory()], headers=headers))


def test_disabled_by_default_durable_due_time_and_dedup(tmp_path):
    clock = [10000]
    registry, security, job = setup(tmp_path, clock)
    assert job.run_once(mock()) == 'idle'
    job.set_enabled(True, 'owner')
    assert job.run_once(mock()) == 'success'
    assert job.status()['next_run_at'] == 10000 + INTERVAL_SECONDS
    assert len(security.list_advisories(10, 0, None)) == 1
    restarted = AdvisoryScheduler(SecurityIntelligence(AIRegistry(registry.path)), clock=lambda: clock[0])
    assert restarted.run_once(mock()) == 'idle'
    clock[0] += INTERVAL_SECONDS
    assert restarted.run_once(mock()) == 'success'
    assert len(security.list_advisories(10, 0, None)) == 1
    with registry.connection() as conn:
        assert conn.execute("SELECT count(*) FROM ai_registry_audit WHERE action='collection.source.succeeded'").fetchone()[0] == 2


def test_concurrent_claim_and_crash_recovery(tmp_path):
    clock = [20000]
    registry, security, job = setup(tmp_path, clock)
    job.set_enabled(True, 'owner')
    other = AdvisoryScheduler(SecurityIntelligence(AIRegistry(registry.path)), clock=lambda: clock[0])
    with ThreadPoolExecutor(max_workers=2) as pool:
        claims = list(pool.map(lambda worker: worker.claim(), [job, other]))
    assert sum(c is not None for c in claims) == 1
    assert job.run_once(mock()) == 'idle'
    clock[0] += LEASE_SECONDS
    assert job.run_once(mock()) == 'success'
    assert len(security.list_advisories(10, 0, None)) == 1


def test_stop_invalidates_inflight_fetch_and_fences_old_lease(tmp_path):
    clock = [30000]
    registry, security, job = setup(tmp_path, clock)
    job.set_enabled(True, 'owner')
    def handler(req):
        job.set_enabled(False, 'owner')
        job.set_enabled(True, 'owner')
        return httpx.Response(200, json=[advisory()])
    assert job.run_once(httpx.MockTransport(handler)) == 'lease_lost'
    assert security.list_advisories(10, 0, None) == []
    assert job.run_once(mock()) == 'success'


def test_expired_fetch_cannot_commit(tmp_path):
    clock = [40000]
    _, security, job = setup(tmp_path, clock)
    job.set_enabled(True, 'owner')
    def handler(req):
        clock[0] += LEASE_SECONDS
        return httpx.Response(200, json=[advisory()])
    assert job.run_once(httpx.MockTransport(handler)) == 'lease_lost'
    assert security.list_advisories(10, 0, None) == []
    assert job.run_once(mock()) == 'success'


def test_rate_limit_headers_and_backoff_persist(tmp_path, monkeypatch):
    clock = [50000]
    _, security, job = setup(tmp_path, clock)
    monkeypatch.setattr('app.security_intelligence.time.time', lambda: clock[0])
    job.set_enabled(True, 'owner')
    assert job.run_once(mock(429, {'Retry-After': '7200', 'X-RateLimit-Reset': '60000'})) == 'source_error'
    state = job.status()
    assert state['failure_count'] == 1 and state['next_run_at'] == 60000
    assert job.run_once(mock()) == 'idle'
    clock[0] = 60000
    assert job.run_once(mock(500)) == 'source_error'
    assert job.status()['next_run_at'] == 67200
    clock[0] = 67200
    assert job.run_once(mock()) == 'success'
    assert job.status()['failure_count'] == 0
    assert len(security.list_advisories(10, 0, None)) == 1
    assert retry_not_before({'Retry-After': 'Thu, 01 Jan 1970 00:02:00 GMT'}, now=1) == 120
    assert retry_not_before({'Retry-After': 'bad'}, now=1) == 1


def test_transaction_failure_leaves_no_records_or_false_success(tmp_path):
    clock = [10000]
    registry, security, job = setup(tmp_path, clock)
    job.set_enabled(True, 'owner')
    with registry.connection() as conn:
        conn.execute("CREATE TRIGGER fail_success BEFORE INSERT ON ai_registry_audit WHEN NEW.action='collection.source.succeeded' BEGIN SELECT RAISE(ABORT, 'failure'); END")
    with pytest.raises(sqlite3.IntegrityError):
        job.run_once(mock())
    assert security.list_advisories(10, 0, None) == []
    assert job.status()['last_success_at'] is None
    clock[0] += LEASE_SECONDS
    with registry.connection() as conn:
        conn.execute('DROP TRIGGER fail_success')
    assert job.run_once(mock()) == 'success'


def test_api_auth_pause_stop_and_strict_payload(tmp_path, monkeypatch):
    clock = [10000]
    _, _, job = setup(tmp_path, clock)
    monkeypatch.setattr(main, 'FEDERATION_ADMIN_TOKEN', 'admin-secret')
    monkeypatch.setattr(main.settings, 'paused', False)
    api = FastAPI()
    api.include_router(build_collection_router(job, main.require_federation_admin,
                                                main.guard_mutation, main.ai_registry_actor))
    client = TestClient(api)
    path = '/api/v1/collection/sources/github-advisories'
    headers = {'x-federation-admin': 'admin-secret'}
    assert client.get(path).status_code == 403
    assert client.put(path, json={'enabled': True}).status_code == 403
    assert client.put(path, headers=headers, json={'enabled': 'true'}).status_code == 422
    assert client.put(path, headers=headers, json={'enabled': True}).json()['enabled'] is True
    assert client.get(path, headers=headers).headers['cache-control'] == 'no-store'
    monkeypatch.setattr(main.settings, 'paused', True)
    assert client.put(path, headers=headers, json={'enabled': True}).status_code == 503
    assert client.put(path, headers=headers, json={'enabled': False}).json()['enabled'] is False


def test_worker_defaults_off_and_requires_persistent_db(tmp_path, monkeypatch):
    from scripts import run_collection_loop
    monkeypatch.delenv('GHOSTCORP_COLLECTION_WORKER_ENABLED', raising=False)
    monkeypatch.setenv('AGENCY_DB_PATH', str(tmp_path / 'no.db'))
    assert run_collection_loop.main() == 0
    assert not (tmp_path / 'no.db').exists()
    monkeypatch.setenv('GHOSTCORP_COLLECTION_WORKER_ENABLED', '1')
    monkeypatch.setenv('AGENCY_PAUSED', '1')
    assert run_collection_loop.main() == 0
    assert not (tmp_path / 'no.db').exists()
    monkeypatch.setenv('AGENCY_PAUSED', '0')
    monkeypatch.setenv('AGENCY_DB_PATH', ':memory:')
    assert run_collection_loop.main() == 2


def test_browser_owner_session_requires_origin_and_csrf(tmp_path, monkeypatch):
    clock = [10000]
    _, _, job = setup(tmp_path, clock)
    monkeypatch.setattr(main, 'FEDERATION_ADMIN_TOKEN', '')
    monkeypatch.setattr(main.owner_auth, 'read_session', lambda cookie: {'sub': 'owner', 'csrf': 'test-csrf'} if cookie else None)
    monkeypatch.setattr(main.owner_auth, 'site_origin', lambda: 'https://example.org')
    api = FastAPI()
    api.include_router(build_collection_router(job, main.require_federation_admin,
                                                main.guard_mutation, main.ai_registry_actor))
    client = TestClient(api, cookies={main.owner_auth.SESSION_COOKIE: 'session'})
    path = '/api/v1/collection/sources/github-advisories'
    assert client.put(path, json={'enabled': True}).status_code == 403
    assert client.put(path, json={'enabled': True}, headers={'origin': 'https://example.org', 'x-csrf-token': 'wrong'}).status_code == 403
    assert client.put(path, json={'enabled': True}, headers={'origin': 'https://evil.example', 'x-csrf-token': 'test-csrf'}).status_code == 403
    assert client.put(path, json={'enabled': True}, headers={'origin': 'https://example.org', 'x-csrf-token': 'test-csrf'}).status_code == 200


def test_worker_loop_runs_and_stops_cleanly(tmp_path, monkeypatch):
    from scripts import run_collection_loop as runner
    calls = []
    class FakeScheduler:
        def __init__(self, security):
            pass
        def run_once(self):
            calls.append('run')
            runner._STOP.set()
            return 'success'
    runner._STOP.clear()
    monkeypatch.setenv('GHOSTCORP_COLLECTION_WORKER_ENABLED', '1')
    monkeypatch.setenv('AGENCY_PAUSED', '0')
    monkeypatch.setenv('AGENCY_DB_PATH', str(tmp_path / 'worker.db'))
    monkeypatch.setattr(runner, 'AdvisoryScheduler', FakeScheduler)
    try:
        assert runner.main() == 0
        assert calls == ['run']
    finally:
        runner._STOP.clear()
