import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.skiv_connector import SkivClient, build_skiv_router


def app_for(client):
    app = FastAPI()
    app.include_router(build_skiv_router(lambda: True, client))
    return TestClient(app)


def test_status_is_read_only_and_does_not_require_a_key():
    response = app_for(SkivClient(api_key="")).get("/api/skiv/status")
    assert response.status_code == 200
    assert response.json()["configured"] is False
    assert response.json()["writes_enabled"] is False
    assert response.json()["previous_name"] == "muse.ai"


def test_video_listing_strips_provider_urls_and_private_identifiers(monkeypatch):
    def fake_get(url, **kwargs):
        assert url == "https://api.skiv.com/api/files/videos"
        assert kwargs["headers"] == {"Key": "test-key"}
        return httpx.Response(200, json=[{
            "svid": "abc123", "fid": "private-file-id",
            "title": "GhostCorp prototype", "description": "Owner-only video",
            "visibility": "private", "url": "https://cdn.skiv.com/private-file",
            "duration": 42.5, "views": 3, "media": "video",
        }])

    monkeypatch.setattr("app.skiv_connector.httpx.get", fake_get)
    response = app_for(SkivClient(api_key="test-key")).get("/api/skiv/videos")
    assert response.status_code == 200
    item = response.json()["items"][0]
    assert item["svid"] == "abc123"
    assert item["visibility"] == "private"
    assert "url" not in item
    assert "fid" not in item


def test_collection_listing_returns_metadata_only(monkeypatch):
    def fake_get(url, **kwargs):
        return httpx.Response(200, json=[{
            "scid": "collection1", "name": "Build ideas", "visibility": "private",
            "path": "", "videos": [{"svid": "abc"}, {"svid": "def"}],
        }])

    monkeypatch.setattr("app.skiv_connector.httpx.get", fake_get)
    response = app_for(SkivClient(api_key="test-key")).get("/api/skiv/collections")
    assert response.status_code == 200
    assert response.json()["items"] == [{
        "scid": "collection1", "name": "Build ideas", "path": "",
        "visibility": "private", "video_count": 2,
    }]


def test_search_parses_video_timestamps(monkeypatch):
    def fake_get(url, **kwargs):
        assert kwargs["params"] == {"q": "VR server"}
        return httpx.Response(200, json=[["abc123", [1.2, 8.4]], ["def456", []]])

    monkeypatch.setattr("app.skiv_connector.httpx.get", fake_get)
    response = app_for(SkivClient(api_key="test-key")).get(
        "/api/skiv/search", params={"q": "VR server"}
    )
    assert response.status_code == 200
    assert response.json()["items"] == [
        {"svid": "abc123", "timestamps": [1.2, 8.4]},
        {"svid": "def456", "timestamps": []},
    ]


def test_missing_key_fails_closed():
    response = app_for(SkivClient(api_key="")).get("/api/skiv/videos")
    assert response.status_code == 503


def test_invalid_key_is_not_returned_to_browser(monkeypatch):
    def fake_get(url, **kwargs):
        return httpx.Response(401, json={"error": "unauthorized"})

    monkeypatch.setattr("app.skiv_connector.httpx.get", fake_get)
    response = app_for(SkivClient(api_key="secret-test-key")).get("/api/skiv/videos")
    assert response.status_code == 502
    assert "secret-test-key" not in response.text


def test_search_query_bounds_are_enforced():
    response = app_for(SkivClient(api_key="test-key")).get(
        "/api/skiv/search", params={"q": "x"}
    )
    assert response.status_code == 422
