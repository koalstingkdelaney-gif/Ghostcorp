import http.server
import json
import threading
from datetime import datetime, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main
from app.platform_registry import PlatformRegistry
from scripts import compute_presence as node


@pytest.mark.parametrize('origin', ['http://example.org', 'http://localhost:8000',
    'https://u:p@example.org', 'https://example.org/api', 'https://example.org?key=secret',
    'https://example.org/#fragment', 'https://example.org:0', 'file:///etc/passwd',
    'https://example.org/\r\nHost:evil'])
def test_unsafe_origins_rejected(origin):
    with pytest.raises(ValueError):
        node.coordinator_origin(origin)


def test_loopback_is_explicitly_opt_in():
    with pytest.raises(ValueError):
        node.coordinator_origin('http://127.0.0.1:8000')
    assert node.coordinator_origin('http://127.0.0.1:8000/', True) == 'http://127.0.0.1:8000'
    assert node.coordinator_origin('https://example.org/') == 'https://example.org'


def test_credential_file_permissions_and_symlinks(tmp_path):
    token = 'A' * 40
    path = tmp_path / 'token'
    path.write_text(token + '\n')
    path.chmod(0o600)
    assert node.read_token(str(path)) == token
    path.chmod(0o644)
    with pytest.raises(ValueError):
        node.read_token(str(path))
    path.chmod(0o600)
    (tmp_path / 'link').symlink_to(path)
    with pytest.raises(OSError):
        node.read_token(str(tmp_path / 'link'))
    path.write_text('bad token')
    with pytest.raises(ValueError):
        node.read_token(str(path))


def test_heartbeat_is_presence_only_and_never_follows_redirect():
    calls = []
    def handler(request):
        calls.append(request)
        assert request.url.path == node.HEARTBEAT_PATH
        assert request.headers['Authorization'] == 'Bearer ' + 'A' * 40
        assert json.loads(request.content) == {'cpu_percent': None, 'ram_used_mb': None, 'paused': False}
        return httpx.Response(302, headers={'Location': 'https://elsewhere.example/'})
    assert node.heartbeat('https://example.org', 'A' * 40, httpx.MockTransport(handler)) == 'unavailable'
    assert len(calls) == 1
    assert node.heartbeat('https://example.org', 'A' * 40,
                          httpx.MockTransport(lambda req: httpx.Response(403))) == 'revoked_or_unauthorized'


def test_worker_is_disabled_by_default_and_stops_when_revoked(tmp_path, monkeypatch):
    monkeypatch.delenv('GHOSTCORP_NODE_ENABLED', raising=False)
    assert node.main() == 0
    path = tmp_path / 'token'
    path.write_text('A' * 40)
    path.chmod(0o600)
    monkeypatch.setenv('GHOSTCORP_NODE_ENABLED', '1')
    monkeypatch.setenv('GHOSTCORP_NODE_COORDINATOR', 'https://example.org')
    monkeypatch.setenv('GHOSTCORP_NODE_TOKEN_FILE', str(path))
    monkeypatch.setattr(node, 'heartbeat', lambda *a: 'revoked_or_unauthorized')
    node.STOP.clear()
    assert node.main() == 1


def test_presence_snapshot_distinguishes_states(tmp_path):
    registry = PlatformRegistry(str(tmp_path / 'db.sqlite'))
    pending = registry.enroll('Pending machine', 'ghostcorp-compute-v1', {})
    running = registry.enroll('Running machine', 'ghostcorp-compute-v1', {})
    registry.approve(running['node_id'])
    now = datetime.now(timezone.utc).timestamp()
    by_id = {x['node_id']: x for x in registry.availability_snapshot(now)['items']}
    assert by_id[pending['node_id']]['heartbeat_status'] == 'PENDING_REVIEW'
    assert by_id[running['node_id']]['heartbeat_status'] == 'NEVER_SEEN'
    registry.heartbeat(running['node_id'], {'paused': False})
    metrics = next(x for x in registry.list_nodes() if x['node_id'] == running['node_id'])['metrics']
    assert metrics['cpu_percent'] is None and metrics['ram_used_mb'] is None
    now = datetime.now(timezone.utc).timestamp()
    assert next(x for x in registry.availability_snapshot(now)['items'] if x['node_id'] == running['node_id'])['heartbeat_status'] == 'RECENT'
    assert next(x for x in registry.availability_snapshot(now + 181)['items'] if x['node_id'] == running['node_id'])['heartbeat_status'] == 'STALE'
    assert next(x for x in registry.availability_snapshot(now - 60)['items'] if x['node_id'] == running['node_id'])['heartbeat_status'] == 'UNKNOWN'
    registry.heartbeat(running['node_id'], {'paused': True})
    now = datetime.now(timezone.utc).timestamp()
    assert next(x for x in registry.availability_snapshot(now)['items'] if x['node_id'] == running['node_id'])['heartbeat_status'] == 'PAUSED'
    registry.revoke(running['node_id'])
    assert next(x for x in registry.availability_snapshot()['items'] if x['node_id'] == running['node_id'])['heartbeat_status'] == 'REVOKED'


def test_local_http_presence_enrollment_and_revocation(tmp_path, monkeypatch):
    registry = PlatformRegistry(str(tmp_path / 'db.sqlite'))
    monkeypatch.setattr(main, 'platform_registry', registry)
    monkeypatch.setattr(main, 'FEDERATION_ADMIN_TOKEN', 'private-admin')
    client = TestClient(main.app)
    enrolled = client.post('/api/platform/compute/enroll', json={'display_name': 'Local test node',
        'consent_version': 'ghostcorp-compute-v1', 'terms_accepted': True, 'resources': {}}).json()
    node_id = enrolled['node_id']
    assert client.get('/api/platform/compute/availability').status_code == 403
    admin = {'x-federation-admin': 'private-admin'}
    approved = client.post(f'/api/platform/compute/{node_id}/approve', headers=admin).json()
    token = approved['node_token']
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get('content-length', 0))
            result = client.post(self.path, content=self.rfile.read(length),
                headers={'Authorization': self.headers.get('Authorization', ''), 'content-type': 'application/json'})
            self.send_response(result.status_code)
            self.end_headers()
            self.wfile.write(result.content)
        def log_message(self, *args):
            pass
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        origin = node.coordinator_origin(f'http://127.0.0.1:{server.server_port}', True)
        assert node.heartbeat(origin, token) == 'ok'
        status = client.get('/api/platform/compute/availability', headers=admin)
        assert status.headers['cache-control'] == 'no-store'
        assert status.json()['items'][0]['heartbeat_status'] == 'RECENT'
        assert client.post(f'/api/platform/compute/{node_id}/revoke', headers=admin).status_code == 200
        assert node.heartbeat(origin, token) == 'revoked_or_unauthorized'
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_pause_blocks_new_approval_but_allows_revocation(tmp_path, monkeypatch):
    registry = PlatformRegistry(str(tmp_path / 'db.sqlite'))
    monkeypatch.setattr(main, 'platform_registry', registry)
    monkeypatch.setattr(main, 'FEDERATION_ADMIN_TOKEN', 'private-admin')
    monkeypatch.setattr(main.settings, 'paused', True)
    node_id = registry.enroll('Paused test', 'ghostcorp-compute-v1', {})['node_id']
    client = TestClient(main.app)
    admin = {'x-federation-admin': 'private-admin'}
    assert client.post(f'/api/platform/compute/{node_id}/approve', headers=admin).status_code == 503
    assert client.post(f'/api/platform/compute/{node_id}/revoke', headers=admin).status_code == 200
