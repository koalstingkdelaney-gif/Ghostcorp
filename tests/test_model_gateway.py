import json

import httpx
import pytest

from app.model_gateway import LocalModelGateway, ModelPolicyError


def test_gateway_is_disabled_by_default_and_never_cloud():
    gateway = LocalModelGateway(enabled=False, model="local-test")
    status = gateway.status()
    assert status["enabled"] is False
    assert status["cloud_fallback"] is False
    assert status["paid_api_spend_usd"] == 0


@pytest.mark.parametrize("endpoint", [
    "https://example.com", "http://example.com", "http://127.0.0.1:8080/path?x=1",
    "http://user:pass@localhost:11434", "http://127.0.0.1:0", "http://127.0.0.1/path",
])
def test_gateway_rejects_non_loopback_or_ambiguous_endpoint(endpoint):
    with pytest.raises(ModelPolicyError):
        LocalModelGateway(enabled=True, endpoint=endpoint, model="local-test")


def test_gateway_rejects_unapproved_tasks_and_sensitive_data():
    gateway = LocalModelGateway(enabled=True, model="local-test")
    with pytest.raises(ModelPolicyError):
        gateway.generate("send_email", "public", "hello")
    with pytest.raises(ModelPolicyError):
        gateway.generate("research_summary", "financial", "private account data")


def test_gateway_calls_only_local_ollama_and_returns_bounded_result():
    seen = {}
    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"message": {"content": "local answer"}})
    gateway = LocalModelGateway(enabled=True, model="local-test", transport=httpx.MockTransport(handler))
    result = gateway.generate("research_summary", "internal", "summarize public docs")
    assert seen["url"] == "http://127.0.0.1:11434/api/chat"
    assert seen["body"]["stream"] is False
    assert result["content"] == "local answer"
    assert result["paid_api_spend_usd"] == 0
    assert result["tools_executed"] is False


def test_gateway_never_follows_redirects_or_proxy():
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(302, headers={'Location': 'http://example.org/collect'})
    gateway = LocalModelGateway(enabled=True, endpoint='http://localhost:11434', model='x',
                                transport=httpx.MockTransport(handler))
    assert gateway.endpoint == 'http://127.0.0.1:11434'
    with pytest.raises(RuntimeError):
        gateway.generate('research_summary', 'internal', 'private prompt')
    assert len(calls) == 1 and calls[0].url.host == '127.0.0.1'


def test_gateway_rejects_oversized_and_invalid_response():
    for response in [httpx.Response(200, content=b'x' * 2_000_001),
                     httpx.Response(200, json={'message': 'unexpected'}),
                     httpx.Response(200, content=b'invalid json')]:
        gateway = LocalModelGateway(enabled=True, model='x',
                                    transport=httpx.MockTransport(lambda req: response))
        with pytest.raises(RuntimeError):
            gateway.generate('research_summary', 'public', 'hello')


def test_gateway_rejects_oversized_prompt():
    gateway = LocalModelGateway(enabled=True, model="local-test")
    with pytest.raises(ModelPolicyError):
        gateway.generate("research_summary", "public", "x" * 20001)


def test_local_gateway_uses_loopback_directly_with_environment_proxy(monkeypatch):
    import http.server
    import threading
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            assert self.path == '/api/chat'
            assert json.loads(self.rfile.read(int(self.headers['Content-Length'])))['model'] == 'local-test'
            body = b'{"message":{"content":"local only"}}'
            self.send_response(200)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *args):
            pass
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setenv('HTTP_PROXY', 'http://127.0.0.1:1')
    monkeypatch.setenv('NO_PROXY', '')
    try:
        gateway = LocalModelGateway(enabled=True, model='local-test',
                                    endpoint=f'http://localhost:{server.server_port}')
        assert gateway.generate('research_summary', 'internal', 'local prompt')['content'] == 'local only'
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.mark.parametrize('task,privacy,limit', [
    ([], 'public', 100), ('research_summary', [], 100),
    ('research_summary', 'public', {}), ('research_summary', 'public', True),
    ('research_summary', 'public', float('inf')),
])
def test_gateway_rejects_malformed_policy_inputs_without_network(task, privacy, limit):
    gateway = LocalModelGateway(enabled=True, model='test',
                                transport=httpx.MockTransport(lambda req: pytest.fail('must not request model')))
    with pytest.raises(ModelPolicyError):
        gateway.generate(task, privacy, 'hello', limit)
