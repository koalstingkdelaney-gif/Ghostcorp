from fastapi.testclient import TestClient

from app import main, owner_auth


def test_classifier_requires_session_csrf_and_origin(monkeypatch, tmp_path):
    monkeypatch.setenv("AGENCY_DB_PATH", str(tmp_path / "owner-sessions.db"))
    monkeypatch.setattr(main, "FEDERATION_ADMIN_TOKEN", "")
    monkeypatch.setattr(main.settings, "paused", False)
    monkeypatch.setenv("GITHUB_OAUTH_CLIENT_ID", "client-id")
    monkeypatch.setenv("GITHUB_OAUTH_CLIENT_SECRET", "client-secret")
    monkeypatch.setenv("OWNER_GITHUB_LOGIN", "owner-test")
    monkeypatch.setenv("GHOSTCORP_OWNER_EMAIL", "owner@example.invalid")
    monkeypatch.setenv("OWNER_SESSION_SECRET", "test-session-secret-that-is-long-enough")
    monkeypatch.setenv("GITHUB_OAUTH_REDIRECT_URI", "https://api.example.invalid/auth/github/callback")
    monkeypatch.setenv("GHOSTCORP_SITE_ORIGIN", "https://site.example.invalid")
    token, csrf = owner_auth._issue_session("owner-test")
    cookie = f"{owner_auth.SESSION_COOKIE}={token}"
    body = {"data_use_authorized": True, "examples": [
        {"label": "one", "text": "apple one"}, {"label": "one", "text": "apple"},
        {"label": "two", "text": "orange two"}, {"label": "two", "text": "orange"},
    ], "queries": ["apple"]}
    client = TestClient(main.app, base_url="https://testserver")
    path = "/api/v1/ai/classifier/preview"
    assert client.post(path, json=body, headers={"Cookie": cookie}).status_code == 403
    assert client.post(path, json=body, headers={"Cookie": cookie, "X-CSRF-Token": csrf,
                                               "Origin": "https://wrong.example.invalid"}).status_code == 403
    allowed = client.post(path, json=body, headers={"Cookie": cookie, "X-CSRF-Token": csrf,
                                                    "Origin": "https://site.example.invalid"})
    assert allowed.status_code == 200
    assert allowed.json()["predictions"][0]["label"] == "one"
