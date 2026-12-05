import sqlite3
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import main
from app.ai_intelligence import AIRegistry
from app.collection_scheduler import AdvisoryScheduler
from app.collection_triggers import TriggerCredentials, build_collection_trigger_router
from app.security_intelligence import SecurityIntelligence
from scripts import trigger_collection


def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'FEDERATION_ADMIN_TOKEN', 'admin-secret')
    monkeypatch.setattr(main.settings, 'paused', False)
    clock = [10000]
    registry = AIRegistry(str(tmp_path / 'db.sqlite'))
    security = SecurityIntelligence(registry)
    scheduler = AdvisoryScheduler(security, clock=lambda: clock[0])
    credentials = TriggerCredentials(registry, clock=lambda: clock[0])
    app = FastAPI()
    app.include_router(build_collection_trigger_router(credentials, scheduler, main.require_federation_admin,
                                                        main.guard_mutation, main.ai_registry_actor))
    return clock, registry, scheduler, credentials, TestClient(app)


def test_issue_narrow_scope_auth_rate_pause_and_revoke(tmp_path, monkeypatch):
    clock, registry, scheduler, creds, client = setup(tmp_path, monkeypatch)
    path = '/api/v1/collection/triggers'
    admin = {'x-federation-admin': 'admin-secret'}
    assert client.post(path, json={'label': 'host one'}).status_code == 403
    assert client.post(path, headers=admin, json={'label': 'host one', 'lifetime_days': 91}).status_code == 422
    issued = client.post(path, headers=admin, json={'label': 'host one', 'lifetime_days': 1})
    assert issued.status_code == 201 and issued.headers['cache-control'] == 'no-store'
    data = issued.json()
    token = data['token']
    trigger_header = {'Authorization': 'Bearer ' + token}
    listing = client.get(path, headers=admin).json()
    assert token not in str(listing) and 'token_hash' not in str(listing)
    assert client.get(path, headers=trigger_header).status_code == 403
    assert client.post('/api/v1/collection/tick').status_code == 401
    assert client.post('/api/v1/collection/tick', headers=trigger_header).json()['outcome'] == 'idle'
    response = client.post('/api/v1/collection/tick', headers=trigger_header)
    assert response.status_code == 429 and response.headers['retry-after'] == '60'
    clock[0] += 60
    monkeypatch.setattr(main.settings, 'paused', True)
    assert client.post('/api/v1/collection/tick', headers=trigger_header).status_code == 503
    assert client.post(path, headers=admin, json={'label': 'another'}).status_code == 503
    assert client.delete(path + '/' + data['id'], headers=admin).json() == {'revoked': True}
    clock[0] += 60
    assert client.post('/api/v1/collection/tick', headers=trigger_header).status_code == 401
    with registry.connection() as conn:
        assert conn.execute("SELECT count(*) FROM ai_registry_audit WHERE action='collection.trigger.revoked'").fetchone()[0] == 1


def test_expiry_and_maximum_active_slots(tmp_path, monkeypatch):
    clock, _, _, creds, _ = setup(tmp_path, monkeypatch)
    first = creds.issue('first', 1, 'owner')
    for i in range(29):
        creds.issue('node ' + str(i), 30, 'owner')
    with pytest.raises(ValueError):
        creds.issue('one too many', 30, 'owner')
    clock[0] += 86400
    assert creds.consume(first['token']) == 'unauthorized'
    creds.issue('replacement', 1, 'owner')
    assert sum(row['status'] == 'active' for row in creds.list()) == 30


def test_concurrent_tick_uses_one_collection_lease(tmp_path, monkeypatch):
    _, registry, scheduler, creds, client = setup(tmp_path, monkeypatch)
    scheduler.set_enabled(True, 'owner')
    tokens = [creds.issue('node ' + str(i), 1, 'owner')['token'] for i in range(30)]
    calls = []
    def fetch(transport):
        calls.append(1)
        return []
    monkeypatch.setattr('app.collection_scheduler.fetch_advisories', fetch)
    def call(token):
        return client.post('/api/v1/collection/tick', headers={'Authorization': 'Bearer ' + token})
    with ThreadPoolExecutor(max_workers=30) as pool:
        responses = list(pool.map(call, tokens))
    assert all(response.status_code == 200 for response in responses)
    assert len(calls) == 1
    assert sum(r.json()['outcome'] == 'success' for r in responses) == 1
    with registry.connection() as conn:
        assert conn.execute("SELECT count(*) FROM ai_registry_audit WHERE action='collection.source.succeeded'").fetchone()[0] == 1


def test_transaction_audit_failure_leaves_no_credential(tmp_path, monkeypatch):
    _, registry, _, creds, _ = setup(tmp_path, monkeypatch)
    with registry.connection() as conn:
        conn.execute("CREATE TRIGGER fail BEFORE INSERT ON ai_registry_audit BEGIN SELECT RAISE(ABORT, 'failure'); END")
    with pytest.raises(sqlite3.IntegrityError):
        creds.issue('test', 1, 'owner')
    assert creds.list() == []


def test_one_shot_does_not_follow_redirects_or_leak_token(tmp_path, monkeypatch, capsys):
    token = 'A' * 48
    calls = []
    def handler(request):
        calls.append(request)
        assert request.url.path == '/api/v1/collection/tick'
        assert request.headers['Authorization'] == 'Bearer ' + token
        assert not request.content
        return httpx.Response(302, headers={'Location': 'https://other.example/'})
    assert trigger_collection.trigger('https://example.org', token, httpx.MockTransport(handler)) == 1
    assert len(calls) == 1
    assert trigger_collection.trigger('https://example.org', token, httpx.MockTransport(lambda r: httpx.Response(429))) == 0
    monkeypatch.delenv('GHOSTCORP_TRIGGER_ENABLED', raising=False)
    assert trigger_collection.main() == 0
    monkeypatch.setenv('GHOSTCORP_TRIGGER_ENABLED', '1')
    monkeypatch.setenv('GHOSTCORP_NODE_COORDINATOR', 'https://example.org')
    p = tmp_path / 'token'
    p.write_text(token)
    p.chmod(0o600)
    monkeypatch.setenv('GHOSTCORP_NODE_TOKEN_FILE', str(p))
    monkeypatch.setattr(trigger_collection, 'trigger', lambda origin, secret: 0)
    assert trigger_collection.main() == 0
    output = capsys.readouterr().out
    assert token not in output and str(p) not in output


def test_cloudflare_worker_contract():
    import shutil
    import subprocess
    if not shutil.which('node'):
        pytest.skip('Node.js unavailable')
    subprocess.run(['node', 'tests/test_cloudflare_collection_trigger.mjs'], check=True, timeout=10)


def test_one_trigger_cannot_be_used_concurrently_more_than_once(tmp_path, monkeypatch):
    _, _, _, creds, _ = setup(tmp_path, monkeypatch)
    token = creds.issue('concurrent', 1, 'owner')['token']
    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(creds.consume, [token] * 10))
    assert results.count('ok') == 1
    assert results.count('rate_limited') == 9


def test_owner_session_requires_same_origin_and_csrf_to_issue_or_revoke(tmp_path, monkeypatch):
    _, _, _, _, client = setup(tmp_path, monkeypatch)
    monkeypatch.setattr(main, 'FEDERATION_ADMIN_TOKEN', '')
    monkeypatch.setattr(main.owner_auth, 'read_session', lambda cookie: {'sub': 'owner', 'csrf': 'csrf-value'} if cookie else None)
    monkeypatch.setattr(main.owner_auth, 'site_origin', lambda: 'https://example.org')
    client.cookies.set(main.owner_auth.SESSION_COOKIE, 'session')
    path = '/api/v1/collection/triggers'
    assert client.post(path, json={'label': 'test'}).status_code == 403
    headers = {'origin': 'https://example.org', 'x-csrf-token': 'csrf-value'}
    response = client.post(path, headers=headers, json={'label': 'test'})
    assert response.status_code == 201
    assert client.delete(path + '/' + response.json()['id']).status_code == 403
    assert client.delete(path + '/' + response.json()['id'], headers=headers).status_code == 200
