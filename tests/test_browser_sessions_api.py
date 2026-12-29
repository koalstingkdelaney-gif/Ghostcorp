from fastapi.testclient import TestClient

from app import main


def owner_headers(monkeypatch):
    monkeypatch.setattr(main, "FEDERATION_ADMIN_TOKEN", "browser-test-owner")
    return {"X-Federation-Admin": "browser-test-owner"}


def test_browser_session_api_is_owner_protected(monkeypatch):
    client = TestClient(main.app)
    monkeypatch.setattr(main, "FEDERATION_ADMIN_TOKEN", "")
    assert client.get("/api/browser/sessions").status_code == 503


def test_owner_can_create_handoff_session_pause_resume_and_close(monkeypatch):
    client = TestClient(main.app)
    headers = owner_headers(monkeypatch)
    created = client.post("/api/browser/sessions", headers=headers, json={
        "task": "Review Cloudflare dashboard",
        "start_url": "https://dash.cloudflare.com/",
        "approved_domains": ["cloudflare.com"],
        "ttl_seconds": 600,
    })
    assert created.status_code == 200, created.text
    session = created.json()
    assert session["mode"] == "OWNER_HANDOFF"
    sid = session["session_id"]

    owner_action = client.post(f"/api/browser/sessions/{sid}/owner-actions",
        headers=headers, json={"action": "owner_click",
                               "url": "https://dash.cloudflare.com/login",
                               "outcome": "succeeded"})
    assert owner_action.status_code == 200, owner_action.text

    switched = client.post(f"/api/browser/sessions/{sid}/mode",
                           headers=headers, json={"mode": "AGENT_CONTROL"})
    assert switched.status_code == 200
    paused = client.post(f"/api/browser/sessions/{sid}/mode",
                         headers=headers, json={"mode": "PAUSED"})
    assert paused.status_code == 200
    closed = client.post(f"/api/browser/sessions/{sid}/close", headers=headers)
    assert closed.status_code == 200
    assert closed.json()["mode"] == "CLOSED"

    timeline = client.get(f"/api/browser/sessions/{sid}/timeline", headers=headers)
    assert timeline.status_code == 200
    assert len(timeline.json()["items"]) == 1
    assert timeline.json()["items"][0]["action"] == "owner_click"


def test_browser_session_api_rejects_domain_escape_and_owner_action_without_handoff(monkeypatch):
    client = TestClient(main.app)
    headers = owner_headers(monkeypatch)
    created = client.post("/api/browser/sessions", headers=headers, json={
        "task": "Inspect service health",
        "start_url": "https://status.example.com/",
        "approved_domains": ["example.com"],
    })
    assert created.status_code == 200, created.text
    sid = created.json()["session_id"]
    escaped = client.post(f"/api/browser/sessions/{sid}/owner-actions",
        headers=headers, json={"action": "owner_navigate",
                               "url": "https://example.com.attacker.test/"})
    assert escaped.status_code == 409
    switched = client.post(f"/api/browser/sessions/{sid}/mode",
                           headers=headers, json={"mode": "AGENT_CONTROL"})
    assert switched.status_code == 200
    blocked = client.post(f"/api/browser/sessions/{sid}/owner-actions",
        headers=headers, json={"action": "owner_click",
                               "url": "https://status.example.com/"})
    assert blocked.status_code == 409
