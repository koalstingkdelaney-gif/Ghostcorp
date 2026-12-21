import json

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.openrouter_gateway import OpenRouterGateway, OpenRouterPolicyError
from app.ai_hive import build_router


def test_disabled_and_unconfigured_by_default(monkeypatch):
    monkeypatch.delenv("GHOSTCORP_OPENROUTER_ENABLED", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    gateway = OpenRouterGateway()
    assert gateway.status()["enabled"] is False
    assert gateway.status()["paid_model_fallback"] is False
    with pytest.raises(OpenRouterPolicyError):
        gateway.dispatch(prompt="hello", model_ids=["provider/model:free"])


@pytest.mark.parametrize("model_ids", [
    [], ["provider/model"], ["provider/model:free", "provider/model:free"],
    ["provider/model:free", "provider/paid-model"],
    ["provider/model:free"] * 5, ["https://attacker.example:free"],
])
def test_rejects_non_free_duplicate_or_excess_models(model_ids):
    gateway = OpenRouterGateway(enabled=True, api_key="test-key")
    with pytest.raises(OpenRouterPolicyError):
        gateway.dispatch(prompt="hello", model_ids=model_ids)


@pytest.mark.parametrize("privacy", ["internal", "restricted", "financial", "unknown"])
def test_remote_provider_rejects_non_public_data(privacy):
    gateway = OpenRouterGateway(enabled=True, api_key="test-key")
    with pytest.raises(OpenRouterPolicyError):
        gateway.dispatch(prompt="private data", model_ids=["provider/model:free"],
                         privacy_class=privacy)


def test_parallel_dispatch_uses_only_free_models_and_returns_actual_provenance():
    seen = []
    def handler(request):
        body = json.loads(request.content)
        seen.append((body["model"], body["messages"][0]["content"]))
        assert request.headers["authorization"] == "Bearer test-key"
        assert body["tools"] == []
        return httpx.Response(200, json={
            "model": body["model"],
            "choices": [{"message": {"content": "answer from " + body["model"]}}],
            "usage": {"prompt_tokens": 2, "completion_tokens": 3, "total_tokens": 5},
        })
    gateway = OpenRouterGateway(enabled=True, api_key="test-key",
                                 transport=httpx.MockTransport(handler))
    result = gateway.dispatch(prompt="public question", model_ids=[
        "provider/a:free", "provider/b:free"
    ])
    assert result["status"] == "completed"
    assert result["completed_count"] == 2
    assert len(seen) == 2
    assert all(prompt == "public question" for _, prompt in seen)
    assert all(r["status"] == "completed" and r["tools_executed"] is False
               for r in result["results"])


def test_paid_model_never_dispatched():
    calls = []
    gateway = OpenRouterGateway(enabled=True, api_key="test-key",
                                transport=httpx.MockTransport(
                                    lambda req: calls.append(req) or httpx.Response(200)))
    with pytest.raises(OpenRouterPolicyError):
        gateway.dispatch(prompt="hello", model_ids=["provider/paid-model"])
    assert calls == []


def test_non_200_does_not_echo_provider_body():
    gateway = OpenRouterGateway(enabled=True, api_key="test-key",
                                transport=httpx.MockTransport(
                                    lambda req: httpx.Response(429, text="secret diagnostics")))
    result = gateway.dispatch(prompt="hello", model_ids=["provider/model:free"])
    assert result["results"][0]["status"] == "failed"
    assert "secret diagnostics" not in str(result)


def test_owner_only_routes_and_dispatch(monkeypatch):
    monkeypatch.setattr("app.openrouter_gateway.OpenRouterGateway.dispatch",
                        lambda self, **kwargs: {"status": "completed", "results": [], "result_count": 1, "completed_count": 1, "failed_count": 0})
    gateway = OpenRouterGateway(enabled=True, api_key="test-key")
    app = FastAPI()
    audit = []
    app.include_router(build_router(gateway, lambda: True, lambda: None,
                                    lambda request: "owner:test",
                                    lambda *args: audit.append(args)))
    client = TestClient(app)
    body = {"prompt": "hello", "model_ids": ["provider/model:free"]}
    assert client.get("/api/v1/ai/hive/status").status_code == 200
    assert client.post("/api/v1/ai/hive/dispatch", json={**body, "api_key": "leak"}).status_code == 422
    response = client.post("/api/v1/ai/hive/dispatch", json=body)
    assert response.status_code == 200
    assert response.json()["actor"] == "owner:test"
    assert response.json()["correlation_id"]
    assert audit and audit[0][0] == "owner:test"
    assert "hello" not in str(audit)
