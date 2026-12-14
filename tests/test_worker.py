import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

import app.worker as worker
from app.model_gateway import LocalModelGateway


def test_worker_claims_generates_and_completes_one_task(monkeypatch):
    calls = []
    task = {"task_id": 7, "lease_token": "x" * 32, "task_type": "research_summary",
            "payload": {"privacy_class": "internal", "prompt": "summarize"}}

    def handler(request):
        calls.append((str(request.url), request.method))
        assert request.headers["authorization"] == "Bearer machine-secret"
        if request.url.path.endswith("/claim"):
            payload = task
        else:
            payload = {"outcome": "completed"}
            assert json.loads(request.content)["result"]["execution_status"] == "completed"
        return httpx.Response(200, stream=httpx.ByteStream(json.dumps(payload).encode()))

    gateway = LocalModelGateway(enabled=True, model="local-model")
    monkeypatch.setattr(gateway, "generate", lambda **kwargs: {
        "provider": "local_ollama", "model": "local-model", "content": "answer"
    })
    result = worker.run_once("http://localhost:8000", "machine-secret", gateway,
                             transport=httpx.MockTransport(handler))
    assert result == {"outcome": "completed", "task_id": 7, "execution_status": "completed"}
    assert calls == [("http://127.0.0.1:8000/api/runtime/claim", "POST"),
                     ("http://127.0.0.1:8000/api/runtime/tasks/7/complete", "POST")]


@pytest.mark.parametrize("privacy", ["financial", "restricted", None, "", [], "PUBLIC", "MISSING"])
def test_worker_requires_explicit_eligible_privacy(privacy, monkeypatch):
    calls = []

    def handler(request):
        calls.append(str(request.url))
        if request.url.path.endswith("/claim"):
            task_payload = {"prompt": "sensitive"}
            if privacy != "MISSING":
                task_payload["privacy_class"] = privacy
            payload = {"task_id": 8, "lease_token": "y" * 32,
                       "task_type": "research_summary", "payload": task_payload}
        else:
            result = json.loads(request.content)["result"]
            assert result["execution_status"] == "blocked_by_policy"
            assert "sensitive" not in json.dumps(result)
            payload = {"outcome": "completed"}
        return httpx.Response(200, stream=httpx.ByteStream(json.dumps(payload).encode()))

    gateway = LocalModelGateway(enabled=True, model="local-model")
    monkeypatch.setattr(gateway, "generate", lambda **kwargs: pytest.fail("model must not run"))
    result = worker.run_once("http://localhost:8000", "machine-secret", gateway,
                             transport=httpx.MockTransport(handler))
    assert result["execution_status"] == "blocked_by_policy"
    assert len(calls) == 2


def test_worker_idle_does_not_call_model():
    transport = httpx.MockTransport(lambda request: httpx.Response(200, stream=httpx.ByteStream(b'{"outcome":"no_matching_task"}')))
    gateway = LocalModelGateway(enabled=False)
    assert worker.run_once("http://localhost:8000", "machine-secret", gateway, transport=transport) == {"outcome": "idle"}


def test_worker_requires_machine_token():
    with pytest.raises(ValueError):
        worker.run_once("http://localhost:8000", "", LocalModelGateway(enabled=False))


@pytest.mark.parametrize("api_base", ["http://example.com", "http://127.0.0.1:0", "https://user@host",
                                     "https://host:bad", "http://localhost\\@example.com", "https://host/\npath"])
def test_run_once_validates_origin_before_sending_token(api_base):
    transport = httpx.MockTransport(lambda request: pytest.fail("must not make a request"))
    with pytest.raises(ValueError):
        worker.run_once(api_base, "secret", LocalModelGateway(enabled=False), transport=transport)


@pytest.mark.parametrize("response", [
    httpx.Response(200, stream=httpx.ByteStream(b'x' * 1_000_001)),
    httpx.Response(200, stream=httpx.ByteStream(b'{}'), headers={'Content-Encoding': 'gzip'}),
    httpx.Response(200, stream=httpx.ByteStream(b'invalid json')),
    httpx.Response(200, stream=httpx.ByteStream(b'[]')),
    httpx.Response(500, content=b'secret error'),
])
def test_worker_rejects_invalid_responses(response):
    gateway = LocalModelGateway(enabled=False)
    with pytest.raises(RuntimeError) as exc:
        worker.run_once("http://127.0.0.1:8000", "secret", gateway,
                        transport=httpx.MockTransport(lambda request: response))
    assert 'secret error' not in str(exc.value)


def test_worker_does_not_follow_redirect_or_use_environment_proxy(monkeypatch):
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            received.append((self.path, self.headers.get('Authorization')))
            self.send_response(302)
            self.send_header('Location', f'http://127.0.0.1:{self.server.server_port}/steal')
            self.end_headers()
        def do_GET(self):
            received.append((self.path, self.headers.get('Authorization')))
            self.send_response(200)
            self.end_headers()
        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setenv('HTTP_PROXY', 'http://127.0.0.1:1')
    monkeypatch.setenv('NO_PROXY', '')
    try:
        with pytest.raises(RuntimeError):
            worker.run_once(f'http://localhost:{server.server_port}', 'secret', LocalModelGateway(enabled=False))
        assert received == [('/api/runtime/claim', 'Bearer secret')]
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_worker_round_trip_with_local_http_server(monkeypatch):
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get('Content-Length', '0'))
            data = self.rfile.read(length)
            calls.append((self.path, self.headers.get('Authorization'), data))
            if self.path.endswith('/claim'):
                result = {"task_id": 3, "lease_token": "test-lease", "task_type": "classify",
                          "payload": {"privacy_class": "public", "prompt": "hello"}}
            else:
                result = {"outcome": "completed"}
            encoded = json.dumps(result).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)
        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    gateway = LocalModelGateway(enabled=True, model='mock')
    monkeypatch.setattr(gateway, 'generate', lambda **kw: {
        'provider': 'local_ollama', 'model': 'mock', 'content': 'mock response'})
    try:
        result = worker.run_once(f'http://127.0.0.1:{server.server_port}', 'token', gateway)
        assert result == {'outcome': 'completed', 'task_id': 3, 'execution_status': 'completed'}
        assert [entry[0] for entry in calls] == ['/api/runtime/claim', '/api/runtime/tasks/3/complete']
        assert all(entry[1] == 'Bearer token' for entry in calls)
        assert json.loads(calls[1][2])['lease_token'] == 'test-lease'
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_completion_redirect_is_not_followed(monkeypatch):
    calls = []

    def handler(request):
        calls.append(str(request.url))
        if request.url.path.endswith('/claim'):
            data = {"task_id": 4, "lease_token": "lease", "task_type": "classify",
                    "payload": {"privacy_class": "public", "prompt": "hello"}}
            return httpx.Response(200, stream=httpx.ByteStream(json.dumps(data).encode()))
        return httpx.Response(307, headers={'Location': 'https://attacker.example/steal'})

    gateway = LocalModelGateway(enabled=True, model='mock')
    monkeypatch.setattr(gateway, 'generate', lambda **kw: {
        'provider': 'local_ollama', 'model': 'mock', 'content': 'mock response'})
    with pytest.raises(RuntimeError):
        worker.run_once('https://backend.example', 'token', gateway, transport=httpx.MockTransport(handler))
    assert calls == ['https://backend.example/api/runtime/claim',
                     'https://backend.example/api/runtime/tasks/4/complete']


def test_worker_rejects_stream_that_crosses_size_limit():
    class Chunks(httpx.SyncByteStream):
        def __iter__(self):
            yield b' ' * 600_000
            yield b' ' * 400_001

    with pytest.raises(RuntimeError, match='too large'):
        worker.run_once('https://backend.example', 'token', LocalModelGateway(enabled=False),
                        transport=httpx.MockTransport(lambda request: httpx.Response(200, stream=Chunks())))
