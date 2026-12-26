import pytest

from app.tiktok_connector import TikTokClient, build_authorization_url


def test_authorization_url_uses_https_and_state():
    url, state = build_authorization_url("key", "https://api.example.com/tiktok/callback", ["user.info.basic", "video.publish"], "state-value")
    assert "client_key=key" in url
    assert "state=state-value" in url
    assert state == "state-value"


def test_authorization_url_rejects_http_redirect():
    with pytest.raises(ValueError):
        build_authorization_url("key", "http://example.com/callback", ["video.publish"])


class FakeResponse:
    def __init__(self, payload): self.payload = payload
    def raise_for_status(self): return None
    def json(self): return self.payload


class FakeClient:
    def __init__(self, *args, **kwargs): pass
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def post(self, url, *args, **kwargs):
        if url.endswith("/creator_info/query/"):
            return FakeResponse({"data": {"privacy_level_options": ["SELF_ONLY"], "can_post": True}, "error": {"code": "ok"}})
        return FakeResponse({"data": {"publish_id": "test-publish-id"}, "error": {"code": "ok"}})


def test_direct_post_requires_explicit_consent(monkeypatch):
    monkeypatch.setattr("app.tiktok_connector.httpx.Client", FakeClient)
    client = TikTokClient("test-token")
    with pytest.raises(PermissionError):
        client.initialize_video_direct_post("https://media.example/video.mp4", "caption", "SELF_ONLY")


def test_direct_post_checks_creator_privacy_options_and_posts(monkeypatch):
    monkeypatch.setattr("app.tiktok_connector.httpx.Client", FakeClient)
    client = TikTokClient("test-token")
    result = client.initialize_video_direct_post("https://media.example/video.mp4", "caption", "SELF_ONLY", confirm_owner_consent=True)
    assert result["publish_id"] == "test-publish-id"


def test_direct_post_rejects_unavailable_privacy_option(monkeypatch):
    monkeypatch.setattr("app.tiktok_connector.httpx.Client", FakeClient)
    client = TikTokClient("test-token")
    with pytest.raises(ValueError, match="privacy level"):
        client.initialize_video_direct_post("https://media.example/video.mp4", "caption", "PUBLIC_TO_EVERYONE", confirm_owner_consent=True)


def test_draft_upload_validates_video_size(monkeypatch):
    monkeypatch.setattr("app.tiktok_connector.httpx.Client", FakeClient)
    client = TikTokClient("test-token")
    with pytest.raises(ValueError):
        client.initialize_video_draft_upload(0)
