import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import main
from app.ai_intelligence import AIRegistry, build_router


@pytest.fixture
def registry_client(tmp_path, monkeypatch):
    path = str(tmp_path / 'existing.db')
    with sqlite3.connect(path) as conn:
        conn.execute('CREATE TABLE existing_data (value TEXT)')
        conn.execute("INSERT INTO existing_data VALUES ('preserved')")
    registry = AIRegistry(path)
    monkeypatch.setattr(main, 'FEDERATION_ADMIN_TOKEN', 'test-owner-token')
    monkeypatch.setattr(main.settings, 'paused', False)
    api = FastAPI()
    api.include_router(build_router(registry, main.require_federation_admin,
                                    main.guard_mutation, main.ai_registry_actor))
    return TestClient(api), registry, path


def auth():
    return {'x-federation-admin': 'test-owner-token'}


def test_auth_and_locked_configuration(registry_client, monkeypatch):
    client, _, _ = registry_client
    for method, path in [('get', '/api/v1/ai/models'), ('get', '/api/v1/ai/providers'),
                         ('post', '/api/v1/ai/models'), ('post', '/api/v1/ai/providers')]:
        assert client.request(method, path, json={} if method == 'post' else None).status_code == 403
    monkeypatch.setattr(main, 'FEDERATION_ADMIN_TOKEN', '')
    assert client.get('/api/v1/ai/models').status_code == 503


def test_provider_model_persistence_provenance_and_audit(registry_client):
    client, registry, path = registry_client
    provider = client.post('/api/v1/ai/providers', headers=auth(), json={
        'name': 'Example', 'provider_type': 'hosted', 'official_url': 'https://example.org/'})
    assert provider.status_code == 201
    p = provider.json()
    assert p['status'] == 'unapproved'
    result = client.post('/api/v1/ai/models', headers=auth(), json={
        'canonical_name': 'Example/Model', 'display_name': 'Model', 'provider_id': p['id'],
        'capabilities': ['coding'], 'source_name': 'manual', 'source_url': 'https://example.org/model'})
    assert result.status_code == 201
    model = result.json()
    assert model['approval_status'] == 'pending'
    assert model['weights_available'] is None and model['inference_available'] is None
    assert model['sources'][0]['verification_status'] == 'unverified'
    assert client.get('/api/v1/ai/models/' + model['id'], headers=auth()).json() == model
    assert len(client.get('/api/v1/ai/models', headers=auth(), params={'search': 'MODEL', 'provider_id': p['id']}).json()['items']) == 1
    assert client.get('/api/v1/ai/providers/' + p['id'], headers=auth()).json() == p
    assert AIRegistry(path).get_model(model['id']) == model
    with sqlite3.connect(path) as conn:
        assert conn.execute('SELECT value FROM existing_data').fetchone()[0] == 'preserved'
        rows = conn.execute('SELECT actor, action FROM ai_registry_audit ORDER BY rowid').fetchall()
        assert rows == [('admin_token', 'provider.created'), ('admin_token', 'model.created')]


def test_validation_duplicates_pagination_and_pause(registry_client, monkeypatch):
    client, _, _ = registry_client
    base = '/api/v1/ai/models'
    payload = {'canonical_name': 'a_b', 'display_name': 'A'}
    assert client.post(base, headers=auth(), json=payload).status_code == 201
    assert client.post(base, headers=auth(), json=payload).status_code == 409
    assert client.post(base, headers=auth(), json={**payload, 'canonical_name': 'other', 'provider_id': 'missing'}).status_code == 404
    assert client.post(base, headers=auth(), json={**payload, 'canonical_name': 'other', 'source_url': 'https://example.org/x'}).status_code == 422
    assert client.post(base, headers=auth(), json={**payload, 'api_key': 'not-accepted'}).status_code == 422
    assert client.post(base, headers=auth(), json={**payload, 'canonical_name': 'other', 'source_name': 'x', 'source_url': 'https://user:pass@example.org/'}).status_code == 422
    assert client.get(base, headers=auth(), params={'limit': 101}).status_code == 422
    assert len(client.get(base, headers=auth(), params={'search': '_'}).json()['items']) == 1
    assert client.get(base, headers=auth(), params={'search': '%'}).json()['items'] == []
    monkeypatch.setattr(main.settings, 'paused', True)
    assert client.post(base, headers=auth(), json={**payload, 'canonical_name': 'new'}).status_code == 503
    assert client.get(base, headers=auth()).status_code == 200


def test_schema_foreign_keys_are_enforced(registry_client):
    _, registry, _ = registry_client
    with pytest.raises(sqlite3.IntegrityError):
        with registry.connection() as conn:
            conn.execute("INSERT INTO ai_model_sources (id,model_id,source_name,source_url) VALUES ('1','missing','x','https://example.org')")


def test_owner_session_requires_origin_and_csrf_on_mutations(registry_client, monkeypatch, tmp_path):
    client, registry, _ = registry_client
    for key, value in {
        'GITHUB_OAUTH_CLIENT_ID': 'client', 'GITHUB_OAUTH_CLIENT_SECRET': 'secret',
        'OWNER_GITHUB_LOGIN': 'owner', 'GHOSTCORP_OWNER_EMAIL': 'owner@example.org',
        'OWNER_SESSION_SECRET': 'x' * 40, 'GITHUB_OAUTH_REDIRECT_URI': 'https://example.org/auth/github/callback',
        'GHOSTCORP_SITE_ORIGIN': 'https://example.org', 'AGENCY_DB_PATH': str(tmp_path / 'sessions.db'),
    }.items():
        monkeypatch.setenv(key, value)
    token, csrf = main.owner_auth._issue_session('owner')
    client.cookies.set(main.owner_auth.SESSION_COOKIE, token)
    payload = {'name': 'Owner provider', 'provider_type': 'local'}
    assert client.get('/api/v1/ai/providers').status_code == 200
    assert client.post('/api/v1/ai/providers', json=payload).status_code == 403
    assert client.post('/api/v1/ai/providers', json=payload, headers={
        'origin': 'https://attacker.example', 'x-csrf-token': csrf}).status_code == 403
    assert client.post('/api/v1/ai/providers', json=payload, headers={
        'origin': 'https://example.org', 'x-csrf-token': csrf}).status_code == 201
    with registry.connection() as conn:
        assert conn.execute('SELECT actor FROM ai_registry_audit').fetchone()[0] == 'owner:owner'


def test_memory_registry_for_tests():
    from app.ai_intelligence import ProviderInput
    registry = AIRegistry(':memory:')
    item = registry.create_provider(ProviderInput(name='Local', provider_type='local'), 'test')
    assert registry.get_provider(item['id']) == item


def test_private_validation_does_not_echo_submitted_values(registry_client):
    client, _, _ = registry_client
    secret = 'DO-NOT-ECHO-THIS-SECRET'
    response = client.post('/api/v1/ai/providers', headers=auth(), json={
        'name': secret, 'provider_type': 'invalid', 'api_key': secret})
    assert response.status_code == 422
    assert secret not in response.text
    assert response.json() == {'detail': 'Invalid request'}


@pytest.mark.parametrize('url', [
    'https://example.org:99999/x', 'https://example.org:bad/x',
    'https://example.org/\u0000x', 'https://[bad/x',
])
def test_rejects_malformed_source_urls(registry_client, url):
    client, _, _ = registry_client
    response = client.post('/api/v1/ai/models', headers=auth(), json={
        'canonical_name': 'model', 'display_name': 'Model',
        'source_name': 'source', 'source_url': url})
    assert response.status_code == 422


def test_empty_provider_and_blank_source_name_are_invalid(registry_client):
    client, _, _ = registry_client
    body = {'canonical_name': 'model', 'display_name': 'Model'}
    assert client.post('/api/v1/ai/models', headers=auth(), json={**body, 'provider_id': ''}).status_code == 422
    assert client.post('/api/v1/ai/models', headers=auth(), json={
        **body, 'source_name': '   ', 'source_url': 'https://example.org/'}).status_code == 422


def test_audit_failure_is_not_mislabeled_duplicate_and_rolls_back(registry_client):
    client, registry, _ = registry_client
    with registry.connection() as conn:
        conn.execute("CREATE TRIGGER fail_ai_audit BEFORE INSERT ON ai_registry_audit BEGIN SELECT RAISE(ABORT, 'audit unavailable'); END")
    # Disable exception propagation to inspect the HTTP response of the real router.
    api = client.app
    failure_client = TestClient(api, raise_server_exceptions=False)
    for path, body in [('/api/v1/ai/providers', {'name': 'new', 'provider_type': 'local'}),
                       ('/api/v1/ai/models', {'canonical_name': 'new', 'display_name': 'New'})]:
        response = failure_client.post(path, headers=auth(), json=body)
        assert response.status_code == 500
        assert 'audit unavailable' not in response.text
    with registry.connection() as conn:
        assert conn.execute('SELECT count(*) FROM ai_providers').fetchone()[0] == 0
        assert conn.execute('SELECT count(*) FROM ai_models').fetchone()[0] == 0
        assert conn.execute('SELECT count(*) FROM ai_registry_audit').fetchone()[0] == 0


def test_duplicate_provider_name_is_a_conflict(registry_client):
    client, registry, _ = registry_client
    body = {'name': ' Example ', 'provider_type': 'hosted'}
    assert client.post('/api/v1/ai/providers', headers=auth(), json=body).status_code == 201
    assert client.post('/api/v1/ai/providers', headers=auth(), json={**body, 'name': 'example'}).status_code == 409
    with registry.connection() as conn:
        assert conn.execute('SELECT count(*) FROM ai_providers').fetchone()[0] == 1
        assert conn.execute('SELECT count(*) FROM ai_registry_audit').fetchone()[0] == 1


def test_private_reads_and_validation_are_not_cacheable(registry_client):
    client, _, _ = registry_client
    result = client.get('/api/v1/ai/models', headers=auth())
    assert result.status_code == 200 and result.headers['cache-control'] == 'no-store'
    invalid = client.post('/api/v1/ai/providers', headers=auth(), json={'name': 'secret', 'provider_type': 'invalid'})
    assert invalid.status_code == 422 and invalid.headers['cache-control'] == 'no-store'
