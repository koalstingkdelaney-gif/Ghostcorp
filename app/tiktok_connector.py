"""GhostCorp TikTok Content Posting API adapter.

Uses TikTok Login Kit and Content Posting API v2 only. Tokens are injected
from a server-side vault by the caller; this module never persists secrets.
Publishing is disabled until TikTok approves the app and the owner explicitly
confirms each post. See docs/TIKTOK-CONNECTOR.md.
"""
from __future__ import annotations

import secrets
from typing import Any
from urllib.parse import urlencode

import httpx

API_BASE = "https://open.tiktokapis.com/v2"
AUTH_URL = "https://www.tiktok.com/v2/auth/authorize/"
TOKEN_URL = API_BASE + "/oauth/token/"


class TikTokAPIError(RuntimeError):
    pass


def build_authorization_url(client_key: str, redirect_uri: str, scopes: list[str], state: str | None = None) -> tuple[str, str]:
    """Build Login Kit URL. Caller must bind state to an owner session and verify it on callback."""
    if not client_key or not redirect_uri.startswith("https://") or not scopes:
        raise ValueError("TikTok client key, HTTPS redirect URI, and scopes are required")
    chosen_state = state or secrets.token_urlsafe(32)
    params = {"client_key": client_key, "response_type": "code", "scope": ",".join(scopes),
              "redirect_uri": redirect_uri, "state": chosen_state}
    return AUTH_URL + "?" + urlencode(params), chosen_state


class TikTokOAuth:
    """Server-side OAuth token exchange and refresh. Store returned tokens in a vault."""
    def __init__(self, client_key: str, client_secret: str, redirect_uri: str, transport: Any = None):
        if not client_key or not client_secret or not redirect_uri.startswith("https://"):
            raise ValueError("TikTok OAuth requires credentials and an HTTPS redirect URI")
        self.client_key = client_key
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri
        self.transport = transport

    def _post(self, data: dict) -> dict:
        with httpx.Client(timeout=15.0, follow_redirects=False, trust_env=False, transport=self.transport) as client:
            response = client.post(TOKEN_URL, data=data, headers={"Content-Type": "application/x-www-form-urlencoded"})
            response.raise_for_status()
            payload = response.json()
        if not isinstance(payload, dict) or payload.get("error") not in (None, "", "ok"):
            raise TikTokAPIError("TikTok OAuth token request failed")
        if not payload.get("access_token") or not payload.get("refresh_token") or not payload.get("open_id"):
            raise TikTokAPIError("TikTok OAuth response omitted required token fields")
        return payload

    def exchange_code(self, code: str) -> dict:
        if not code or len(code) > 4096:
            raise ValueError("invalid TikTok authorization code")
        return self._post({"client_key": self.client_key, "client_secret": self.client_secret,
                           "code": code, "grant_type": "authorization_code",
                           "redirect_uri": self.redirect_uri})

    def refresh(self, refresh_token: str) -> dict:
        if not refresh_token or len(refresh_token) > 4096:
            raise ValueError("invalid TikTok refresh token")
        return self._post({"client_key": self.client_key, "client_secret": self.client_secret,
                           "grant_type": "refresh_token", "refresh_token": refresh_token})


class TikTokClient:
    def __init__(self, access_token: str, transport: Any = None):
        if not access_token or len(access_token) > 8192:
            raise ValueError("TikTok access token is required")
        self.access_token = access_token
        self.transport = transport

    def _post(self, path: str, body: dict | None = None) -> dict:
        with httpx.Client(timeout=25.0, follow_redirects=False, trust_env=False, transport=self.transport) as client:
            response = client.post(API_BASE + path, json=body or {}, headers={
                "Authorization": "Bearer " + self.access_token,
                "Content-Type": "application/json; charset=UTF-8",
            })
            response.raise_for_status()
            payload = response.json()
        if not isinstance(payload, dict):
            raise TikTokAPIError("TikTok returned an invalid response")
        error = payload.get("error")
        if isinstance(error, dict) and error.get("code") not in (None, "", "ok"):
            raise TikTokAPIError("TikTok API rejected the request: " + str(error.get("code"))[:100])
        return payload.get("data") or {}

    def creator_info(self) -> dict:
        return self._post("/post/publish/creator_info/query/")

    def initialize_video_direct_post(self, video_url: str, caption: str, privacy_level: str,
                                     *, disable_comment: bool = False, disable_duet: bool = False,
                                     disable_stitch: bool = False, is_aigc: bool = False, confirm_owner_consent: bool = False) -> dict:
        """Start a direct post only after the UI has shown creator info and captured explicit consent."""
        if not confirm_owner_consent:
            raise PermissionError("explicit owner consent is required before publishing")
        if not video_url.startswith("https://") or len(caption) > 2200:
            raise ValueError("video URL must be HTTPS and caption must be at most 2,200 characters")
        creator = self.creator_info()
        allowed = creator.get("privacy_level_options") or []
        if privacy_level not in allowed:
            raise ValueError("privacy level is not currently allowed for this creator")
        if creator.get("can_post") is False:
            raise TikTokAPIError("creator cannot publish at this time")
        post_info = {"privacy_level": privacy_level, "title": caption,
                     "disable_comment": bool(disable_comment), "disable_duet": bool(disable_duet),
                     "disable_stitch": bool(disable_stitch),
                     "brand_content_toggle": False, "brand_organic_toggle": False, "is_aigc": bool(is_aigc)}
        return self._post("/post/publish/video/init/", {
            "post_info": post_info,
            "source_info": {"source": "PULL_FROM_URL", "video_url": video_url},
        })

    def initialize_video_draft_upload(self, video_size: int) -> dict:
        """Create a TikTok inbox draft upload; user must finish publishing in TikTok."""
        if type(video_size) is not int or not 1 <= video_size <= 4 * 1024 * 1024 * 1024:
            raise ValueError("video size must be between 1 byte and 4 GB")
        return self._post("/post/publish/inbox/video/init/", {
            "source_info": {"source": "FILE_UPLOAD", "video_size": video_size,
                            "chunk_size": video_size, "total_chunk_count": 1},
        })

    def post_status(self, publish_id: str) -> dict:
        if not publish_id or len(publish_id) > 512:
            raise ValueError("invalid TikTok publish ID")
        return self._post("/post/publish/status/fetch/", {"publish_id": publish_id})
