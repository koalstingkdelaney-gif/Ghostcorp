import pytest
from fastapi import FastAPI, Header, HTTPException
from fastapi.testclient import TestClient

from app.ai_intelligence import AIRegistry
from app.capability_registry import CapabilityInput, CapabilityRegistry, normalize_term, build_capability_router


def setup(tmp_path):
    registry = AIRegistry(str(tmp_path / "ghostcorp.sqlite"))
    service = CapabilityRegistry(registry)
    api = FastAPI()
    def owner_gate(x_federation_admin: str = Header(default="")):
        token = x_federation_admin
        if token != "owner-test":
            raise HTTPException(403, "owner only")
    def pause_gate():
        return None
    def actor(request):
        return "test-owner"
    api.include_router(build_capability_router(service, owner_gate, pause_gate, actor))
    return TestClient(api), service, registry


def payload(**overrides):
    value = {
        "name": "Database backup verification",
        "summary": "Verify that a database backup can be restored and data integrity checks pass.",
        "department": "Data Engineering",
        "domain": "Database Reliability",
        "task_types": ["verify", "test"],
        "keywords": ["backup", "restore test", "sqlite"],
        "aliases": ["recovery drill"],
        "prerequisites": ["authorized database backup"],
        "permissions": ["read_only"],
        "safety_class": "general",
    }
    value.update(overrides)
    return value


def auth():
    return {"x-federation-admin": "owner-test"}


def test_owner_gate_and_private_no_store(tmp_path):
    client, _, _ = setup(tmp_path)
    denied = client.get("/api/v1/capabilities")
    assert denied.status_code == 403
    allowed = client.get("/api/v1/capabilities", headers=auth())
    assert allowed.status_code == 200
    assert allowed.headers["cache-control"] == "no-store"


def test_create_persists_normalized_keywords_and_audit(tmp_path):
    client, service, registry = setup(tmp_path)
    response = client.post("/api/v1/capabilities", headers=auth(), json=payload())
    assert response.status_code == 201, response.text
    item = response.json()
    assert item["status"] == "PROPOSED"
    assert item["department"] == "data engineering"
    assert item["keywords"] == ["backup", "restore test", "sqlite"]
    assert service.get(item["id"]) == item
    with registry.connection() as conn:
        row = conn.execute("SELECT actor,action FROM gc_capability_history").fetchone()
        assert tuple(row) == ("test-owner", "created")


def test_duplicate_capability_is_rejected(tmp_path):
    client, _, _ = setup(tmp_path)
    assert client.post("/api/v1/capabilities", headers=auth(), json=payload()).status_code == 201
    duplicate = client.post("/api/v1/capabilities", headers=auth(), json=payload())
    assert duplicate.status_code == 409


def test_keyword_alias_search_and_relevance(tmp_path):
    client, _, _ = setup(tmp_path)
    first = client.post("/api/v1/capabilities", headers=auth(), json=payload()).json()
    client.post("/api/v1/capabilities", headers=auth(), json=payload(
        name="General database documentation",
        summary="Write a guide for database operators.",
        keywords=["documentation"], aliases=["manual writing"],
        task_types=["document"],
    ))
    result = client.get("/api/v1/capabilities/search", headers=auth(), params={"q": "recovery drill"})
    assert result.status_code == 200
    assert result.json()["items"][0]["id"] == first["id"]
    assert result.json()["items"][0]["match"]["terms"] == ["recovery", "drill"]


def test_technical_terms_remain_searchable(tmp_path):
    client, _, _ = setup(tmp_path)
    item = client.post("/api/v1/capabilities", headers=auth(), json=payload(
        name="C++ and IPv6 diagnostics",
        keywords=["C++", "C#", "IPv6", "OAuth 2.0"],
        aliases=["protocol troubleshooting"],
    )).json()
    for term in ("C++", "C#", "IPv6", "OAuth 2.0"):
        response = client.get("/api/v1/capabilities/search", headers=auth(), params={"q": term})
        assert response.status_code == 200
        assert any(row["id"] == item["id"] for row in response.json()["items"])


def test_filters_and_pagination_are_bounded(tmp_path):
    client, _, _ = setup(tmp_path)
    client.post("/api/v1/capabilities", headers=auth(), json=payload())
    response = client.get("/api/v1/capabilities", headers=auth(), params={"department": "DATA ENGINEERING", "limit": 1})
    assert response.status_code == 200 and len(response.json()["items"]) == 1
    assert client.get("/api/v1/capabilities", headers=auth(), params={"limit": 101}).status_code == 422
    assert client.get("/api/v1/capabilities/search", headers=auth(), params={"q": "x" * 501}).status_code == 422


def test_unknown_fields_and_ambiguous_keyword_alias_are_rejected(tmp_path):
    client, _, _ = setup(tmp_path)
    bad = payload(api_key="never-store-secrets")
    response = client.post("/api/v1/capabilities", headers=auth(), json=bad)
    assert response.status_code == 422
    bad = payload(aliases=["backup"])
    assert client.post("/api/v1/capabilities", headers=auth(), json=bad).status_code == 422


def test_versioned_update_and_history(tmp_path):
    client, _, _ = setup(tmp_path)
    item = client.post("/api/v1/capabilities", headers=auth(), json=payload()).json()
    update = payload(name="Database restore validation", version="0.2.0")
    update["expected_version"] = "0.1.0"
    changed = client.put("/api/v1/capabilities/" + item["id"], headers=auth(), json=update)
    assert changed.status_code == 200, changed.text
    assert changed.json()["version"] == "0.2.0"
    stale = client.put("/api/v1/capabilities/" + item["id"], headers=auth(), json=update)
    assert stale.status_code == 409
    history = client.get("/api/v1/capabilities/" + item["id"] + "/history", headers=auth()).json()["items"]
    assert [row["action"] for row in history] == ["created", "updated"]


def test_lifecycle_requires_valid_transition_and_evidence(tmp_path):
    client, _, _ = setup(tmp_path)
    item = client.post("/api/v1/capabilities", headers=auth(), json=payload()).json()
    url = "/api/v1/capabilities/" + item["id"] + "/transition"
    assert client.post(url, headers=auth(), json={"status": "LIVE"}).status_code == 422
    designed = client.post(url, headers=auth(), json={"status": "DESIGNED"}).json()
    assert designed["status"] == "DESIGNED"
    assert client.post(url, headers=auth(), json={"status": "LIVE", "evidence_note": "proof"}).status_code == 422


def test_search_does_not_promote_or_authorize_capability(tmp_path):
    client, _, _ = setup(tmp_path)
    item = client.post("/api/v1/capabilities", headers=auth(), json=payload()).json()
    found = client.get("/api/v1/capabilities/search", headers=auth(), params={"q": "backup"}).json()["items"][0]
    assert found["id"] == item["id"]
    assert found["status"] == "PROPOSED"
    assert found["permissions"] == ["read_only"]


def test_normalization_is_unicode_and_case_stable():
    assert normalize_term("  OAuth   2.0 ") == "oauth 2.0"
    assert normalize_term("Ｃ＋＋") == "c++"


def test_seed_import_parser_preserves_source_id_and_planned_state():
    from scripts.import_capability_catalogue import parse_catalogue
    source = """## Executive strategy (executive-strategy)

Scope: goals, decisions, scenarios and governance.

- [ ] `GC-EXECUTIVE_STRATEGY-001` — discover: find and inventory for goals, decisions, scenarios and governance. **PLANNED**
"""
    records = list(parse_catalogue(source))
    assert len(records) == 1
    item = records[0]
    assert item.external_id == "GC-EXECUTIVE_STRATEGY-001"
    assert item.name == "Discover executive strategy"
    assert item.evidence[0]["declared_status"] == "PLANNED"
    assert item.permissions == ["read_only"]


def test_task_retrieval_is_bounded_and_never_authorizes_execution(tmp_path):
    client, _, _ = setup(tmp_path)
    item = client.post("/api/v1/capabilities", headers=auth(), json=payload()).json()
    response = client.post("/api/v1/capabilities/retrieve", headers=auth(), json={
        "query": "database backup recovery drill", "limit": 5,
        "allowed_permissions": ["read_only"],
    })
    assert response.status_code == 200
    assert response.json()["execution_enabled"] is False
    found = response.json()["items"][0]
    assert found["id"] == item["id"]
    assert found["execution_allowed"] is False
    assert found["status"] == "PROPOSED"


def test_capability_stats_are_status_aware_and_non_executable(tmp_path):
    client, service, _ = setup(tmp_path)
    client.post("/api/v1/capabilities", headers=auth(), json=payload())
    stats = service.stats()
    assert stats["total_records"] == 1
    assert stats["departments"] == 1
    assert stats["by_status"] == {"PROPOSED": 1}
    assert stats["execution_enabled"] is False
