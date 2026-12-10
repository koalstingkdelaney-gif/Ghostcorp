import math
import sqlite3

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import main
from app.ai_intelligence import AIRegistry, build_router
from app.text_classifier import classify


EXAMPLES = [
    {"label": "security", "text": "security vulnerability report"},
    {"label": "security", "text": "security patch vulnerability"},
    {"label": "hosting", "text": "hosting volunteer cloud"},
    {"label": "hosting", "text": "hosting cloud machine"},
]


def test_trains_from_examples_and_abstains_on_unknown_terms():
    result = classify(EXAMPLES, ["security vulnerability", "cloud hosting", "unknown words"])
    assert result["algorithm"] == "multinomial_naive_bayes_laplace_v1"
    assert [r["label"] for r in result["predictions"]] == ["security", "hosting", None]
    assert result["predictions"][2]["reason"] == "no_known_terms"
    assert math.isclose(sum(result["predictions"][0]["scores"].values()), 1.0)
    assert result == classify(EXAMPLES, ["security vulnerability", "cloud hosting", "unknown words"])


def test_classifier_owner_gate_privacy_pause_and_validation(tmp_path, monkeypatch):
    path = str(tmp_path / "models.db")
    registry = AIRegistry(path)
    monkeypatch.setattr(main, "FEDERATION_ADMIN_TOKEN", "owner-test-token")
    monkeypatch.setattr(main.settings, "paused", False)
    api = FastAPI()
    api.include_router(build_router(registry, main.require_federation_admin,
                                    main.guard_mutation, main.ai_registry_actor))
    client = TestClient(api)
    endpoint = "/api/v1/ai/classifier/preview"
    payload = {"data_use_authorized": True, "examples": EXAMPLES, "queries": ["security patch"]}
    headers = {"x-federation-admin": "owner-test-token"}
    denied = client.post(endpoint, json=payload)
    assert denied.status_code == 403
    assert denied.headers["cache-control"] == "no-store"
    response = client.post(endpoint, headers=headers, json=payload)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["predictions"][0]["label"] == "security"
    for bad in [dict(payload, data_use_authorized=False),
                dict(payload, examples=EXAMPLES[:3]),
                dict(payload, examples=[dict(EXAMPLES[0], text="!!!")] + EXAMPLES[1:]),
                dict(payload, queries=["private-example-secret"] * 21)]:
        response = client.post(endpoint, headers=headers, json=bad)
        assert response.status_code == 422
        assert "private-example-secret" not in response.text
        assert response.headers["cache-control"] == "no-store"
    monkeypatch.setattr(main.settings, "paused", True)
    paused = client.post(endpoint, headers=headers, json=payload)
    assert paused.status_code == 503
    assert paused.headers["cache-control"] == "no-store"
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT count(*) FROM ai_registry_audit").fetchone()[0] == 0
        assert conn.execute("SELECT count(*) FROM ai_models").fetchone()[0] == 0
