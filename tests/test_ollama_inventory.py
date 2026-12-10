import http.server
import json
import sqlite3
import threading

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import main
from app.ai_intelligence import AIRegistry, ModelInput
from app.ollama_inventory import (InventoryBusy, InventoryError, OllamaInventory,
                                  build_ollama_inventory_router, fetch_inventory, local_origin)

ORIGIN = 'http://127.0.0.1:11434'


def item(name='test:latest', digest='a' * 64, size=100, modified='2026-01-01T00:00:00Z'):
    return {'name': name, 'digest': digest, 'size': size, 'modified_at': modified,
            'details': {'license': 'not established', 'description': 'untrusted'}}


def source(items, status=200):
    def handler(request):
        assert str(request.url) == ORIGIN + '/api/tags'
        assert request.method == 'GET' and 'authorization' not in request.headers
        return httpx.Response(status, json={'models': items})
    return httpx.MockTransport(handler)


def service(tmp_path, clock):
    reg = AIRegistry(str(tmp_path / 'db.sqlite'))
    return reg, OllamaInventory(reg, clock=lambda: clock[0])


@pytest.mark.parametrize('url', ['http://localhost:11434', 'http://example.org',
    'https://127.0.0.1', 'http://127.0.0.1:0', 'http://127.0.0.1/path',
    'http://user:pass@127.0.0.1:11434', 'http://127.0.0.1?x=1',
    'http://127.0.0.1/\r\nHeader:evil', 'http://[::2]:11434'])
def test_rejects_non_numeric_loopback_or_unsafe_origins(url):
    with pytest.raises(InventoryError):
        local_origin(url)


def test_snapshot_catalog_history_and_no_automatic_approval(tmp_path):
    clock = [1000]
    registry, inventory = service(tmp_path, clock)
    result = inventory.refresh(ORIGIN, 'owner', source([item(), item('other:v1', digest='b' * 64)]))
    assert result['received'] == 2 and not result['execution_authorized']
    initial = inventory.list(50, 0)
    assert len(initial) == 2 and all(row['present'] for row in initial)
    row = next(x for x in initial if x['name'] == 'test:latest')
    model = registry.get_model(row['model_id'])
    assert model['approval_status'] == 'pending' and model['deployment_status'] == 'discovered'
    assert model['weights_available'] is None and model['inference_available'] is None
    assert model['license_id'] is None and model['sources'] == []
    clock[0] += 1
    inventory.refresh(ORIGIN, 'owner', source([item(), item('other:v1', digest='b' * 64)]))
    assert len(inventory.history('test:latest', 50, 0)) == 1
    clock[0] += 1
    inventory.refresh(ORIGIN, 'owner', source([item(digest='c' * 64)]))
    states = {x['name']: x for x in inventory.list(50, 0)}
    assert states['test:latest']['digest'] == 'c' * 64 and states['test:latest']['model_id'] == model['id']
    assert states['other:v1']['present'] is False
    assert len(inventory.history('test:latest', 50, 0)) == 2
    assert registry.get_model(model['id'])['approval_status'] == 'pending'
    with registry.connection() as conn:
        assert conn.execute('SELECT count(*) FROM ai_models').fetchone()[0] == 2
        assert conn.execute("SELECT count(*) FROM ai_registry_audit WHERE action='ollama.inventory.refreshed'").fetchone()[0] == 3


def test_existing_model_name_not_taken_over_and_conflict_stays_visible(tmp_path):
    clock = [1000]
    registry, inventory = service(tmp_path, clock)
    manual = registry.create_model(ModelInput(canonical_name='ollama-local:test:latest', display_name='owner entry'), 'owner')
    assert inventory.refresh(ORIGIN, 'owner', source([item()]))['name_conflicts'] == 1
    assert inventory.refresh(ORIGIN, 'owner', source([item()]))['name_conflicts'] == 1
    assert inventory.list(10, 0)[0]['model_id'] is None
    assert registry.get_model(manual['id'])['display_name'] == 'owner entry'


def test_invalid_response_never_replaces_previous_snapshot(tmp_path):
    clock = [1000]
    _, inventory = service(tmp_path, clock)
    inventory.refresh(ORIGIN, 'owner', source([item()]))
    for response in [source([item(digest='bad')]), source([item(), item()]), source([], 429),
                     source([item(size=True)]), source([item(modified='2026-01-01')]),
                     source([item(name='bad\nname')])]:
        with pytest.raises(InventoryError):
            inventory.refresh(ORIGIN, 'owner', response)
    assert inventory.list(10, 0)[0]['present'] is True
    assert inventory.status()['last_success_at'] == 1000
    assert inventory.status()['refresh_in_progress'] is False
    with pytest.raises(InventoryError):
        fetch_inventory(ORIGIN, httpx.MockTransport(lambda r: httpx.Response(302, headers={'Location': 'http://10.0.0.1'})))
    with pytest.raises(InventoryError):
        fetch_inventory(ORIGIN, httpx.MockTransport(lambda r: httpx.Response(200, content=b'x' * 2_000_001)))


def test_origin_binding_prevents_contacting_other_local_source(tmp_path):
    clock = [1000]
    _, inventory = service(tmp_path, clock)
    inventory.refresh(ORIGIN, 'owner', source([item()]))
    contacted = []
    transport = httpx.MockTransport(lambda r: contacted.append(r) or httpx.Response(200, json={'models': []}))
    with pytest.raises(InventoryError, match='different local origin'):
        inventory.refresh('http://127.0.0.1:11435', 'owner', transport)
    assert contacted == [] and inventory.list(1, 0)[0]['present']


def test_concurrent_lease_and_stale_worker_fenced(tmp_path):
    clock = [1000]
    _, inventory = service(tmp_path, clock)
    def handler(request):
        with pytest.raises(InventoryBusy):
            inventory.refresh(ORIGIN, 'second', source([]))
        clock[0] += 120
        inventory.refresh(ORIGIN, 'second', source([item('new:latest')]))
        return httpx.Response(200, json={'models': [item()]})
    with pytest.raises(InventoryError, match='lease expired'):
        inventory.refresh(ORIGIN, 'first', httpx.MockTransport(handler))
    assert [x['name'] for x in inventory.list(10, 0)] == ['new:latest']


def test_audit_failure_rolls_back_everything(tmp_path):
    clock = [1000]
    registry, inventory = service(tmp_path, clock)
    with registry.connection() as conn:
        conn.execute("CREATE TRIGGER failed_audit BEFORE INSERT ON ai_registry_audit BEGIN SELECT RAISE(ABORT, 'failure'); END")
    with pytest.raises(sqlite3.IntegrityError):
        inventory.refresh(ORIGIN, 'owner', source([item()]))
    assert inventory.list(10, 0) == [] and inventory.status()['last_success_at'] is None
    with registry.connection() as conn:
        assert conn.execute('SELECT count(*) FROM ai_models').fetchone()[0] == 0


def test_owner_api_feature_flag_pause_and_no_store(tmp_path, monkeypatch):
    clock = [1000]
    _, inventory = service(tmp_path, clock)
    monkeypatch.setattr(main, 'FEDERATION_ADMIN_TOKEN', 'owner-secret')
    monkeypatch.setattr(main.settings, 'paused', False)
    enabled = [False]
    api = FastAPI()
    api.include_router(build_ollama_inventory_router(inventory, main.require_federation_admin,
                                                     main.guard_mutation, main.ai_registry_actor,
                                                     lambda: (enabled[0], ORIGIN)))
    client = TestClient(api)
    auth = {'x-federation-admin': 'owner-secret'}
    assert client.get('/api/v1/ai/ollama/inventory').status_code == 403
    assert client.post('/api/v1/ai/ollama/inventory/refresh', headers=auth).status_code == 503
    enabled[0] = True
    monkeypatch.setattr('app.ollama_inventory.fetch_inventory', lambda origin, transport: [])
    assert client.post('/api/v1/ai/ollama/inventory/refresh', headers=auth).status_code == 200
    result = client.get('/api/v1/ai/ollama/inventory', headers=auth)
    assert result.headers['cache-control'] == 'no-store' and result.json()['status']['last_count'] == 0
    assert client.get('/api/v1/ai/ollama/inventory/history', headers=auth, params={'name': 'test'}).status_code == 200
    monkeypatch.setattr(main.settings, 'paused', True)
    assert client.post('/api/v1/ai/ollama/inventory/refresh', headers=auth).status_code == 503


def test_real_loopback_http_not_external_and_proxy_ignored(tmp_path, monkeypatch):
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            assert self.path == '/api/tags'
            body = json.dumps({'models': [item()]}).encode()
            self.send_response(200)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *args):
            pass
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    monkeypatch.setenv('HTTP_PROXY', 'http://127.0.0.1:1')
    try:
        clock = [1000]
        _, inv = service(tmp_path, clock)
        assert inv.refresh(f'http://127.0.0.1:{server.server_port}', 'test')['received'] == 1
    finally:
        server.shutdown()
        server.server_close()
        t.join()


def test_one_shot_is_default_off_paused_and_requires_persistent_db(tmp_path, monkeypatch):
    from scripts import refresh_ollama_inventory as runner
    monkeypatch.delenv('GHOSTCORP_OLLAMA_INVENTORY_ENABLED', raising=False)
    monkeypatch.setenv('AGENCY_DB_PATH', str(tmp_path / 'notcreated.db'))
    assert runner.main() == 0 and not (tmp_path / 'notcreated.db').exists()
    monkeypatch.setenv('GHOSTCORP_OLLAMA_INVENTORY_ENABLED', '1')
    monkeypatch.setenv('AGENCY_PAUSED', '1')
    assert runner.main() == 0 and not (tmp_path / 'notcreated.db').exists()
    monkeypatch.setenv('AGENCY_PAUSED', '0')
    monkeypatch.setenv('AGENCY_DB_PATH', ':memory:')
    assert runner.main() == 2


def test_migrates_early_state_schema_without_losing_existing_data(tmp_path):
    registry = AIRegistry(str(tmp_path / 'old.db'))
    with registry.connection() as conn:
        conn.execute('''CREATE TABLE ai_ollama_inventory_state (
             id INTEGER PRIMARY KEY, lease_token TEXT, lease_until INTEGER,
             last_success_at INTEGER, last_count INTEGER)''')
        conn.execute('INSERT INTO ai_ollama_inventory_state (id,last_success_at,last_count) VALUES (1,42,3)')
    inventory = OllamaInventory(registry, clock=lambda: 1000)
    assert inventory.status()['last_success_at'] == 42
    with registry.connection() as conn:
        assert 'source_origin' in {row['name'] for row in conn.execute('PRAGMA table_info(ai_ollama_inventory_state)')}
    assert OllamaInventory(registry, clock=lambda: 1000).status()['last_count'] == 3


def test_owner_session_requires_origin_and_csrf(tmp_path, monkeypatch):
    clock = [1000]
    _, inventory = service(tmp_path, clock)
    monkeypatch.setattr(main, 'FEDERATION_ADMIN_TOKEN', '')
    monkeypatch.setattr(main.owner_auth, 'read_session', lambda cookie: {'sub': 'owner', 'csrf': 'csrf-token'} if cookie else None)
    monkeypatch.setattr(main.owner_auth, 'site_origin', lambda: 'https://example.org')
    monkeypatch.setattr('app.ollama_inventory.fetch_inventory', lambda origin, transport: [])
    api = FastAPI()
    api.include_router(build_ollama_inventory_router(inventory, main.require_federation_admin,
                                                     main.guard_mutation, main.ai_registry_actor,
                                                     lambda: (True, ORIGIN)))
    client = TestClient(api, cookies={main.owner_auth.SESSION_COOKIE: 'session'})
    path = '/api/v1/ai/ollama/inventory/refresh'
    assert client.post(path).status_code == 403
    assert client.post(path, headers={'origin': 'https://example.org', 'x-csrf-token': 'csrf-token'}).status_code == 200
