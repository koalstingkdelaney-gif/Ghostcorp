"""Bounded, read-only GitHub repository metadata adapter.

This adapter never writes to GitHub and never accepts a caller-supplied URL.
A dedicated read-only token is optional for public repositories and, when
configured, is read from GHOSTCORP_GITHUB_READ_TOKEN.
"""
from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from typing import Any

import httpx

API_BASE = "https://api.github.com"
TOKEN_ENV = "GHOSTCORP_GITHUB_READ_TOKEN"
MAX_RESPONSE_BYTES = 64 * 1024
SUPPORTED_CAPABILITIES = frozenset({"inventory_read"})
_OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
_REPO_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._-]{0,98}[A-Za-z0-9])?$")


class GitHubReadOnlyError(RuntimeError):
    """Sanitized failure from the GitHub read-only adapter."""


class GitHubReadOnlyAdapter:
    """Read repository metadata from the fixed GitHub REST API origin."""

    def __init__(
        self,
        *,
        timeout_seconds: float = 5.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not 0.2 <= float(timeout_seconds) <= 15.0:
            raise ValueError("timeout_seconds_out_of_range")

        token = os.environ.get(TOKEN_ENV, "")
        if token and (
            token != token.strip()
            or len(token) > 512
            or any(ch.isspace() for ch in token)
        ):
            raise ValueError("github_read_token_invalid")

        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2026-03-10",
            "User-Agent": "GhostCorp-ReadOnly-Adapter/0.1",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"

        self._client = httpx.Client(
            base_url=API_BASE,
            headers=headers,
            timeout=httpx.Timeout(float(timeout_seconds)),
            follow_redirects=False,
            trust_env=False,
            transport=transport,
        )
        self._authenticated = bool(token)

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "GitHubReadOnlyAdapter":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    @staticmethod
    def _validate_segment(value: str, pattern: re.Pattern[str], field: str) -> str:
        if not isinstance(value, str) or not pattern.fullmatch(value) or value in {".", ".."}:
            raise ValueError(f"github_{field}_invalid")
        return value

    def get_repository(self, owner: str, repo: str) -> dict[str, Any]:
        """Return a small allowlisted metadata observation; never return raw JSON."""
        owner = self._validate_segment(owner, _OWNER_RE, "owner")
        repo = self._validate_segment(repo, _REPO_RE, "repository")
        expected_name = f"{owner}/{repo}"

        try:
            with self._client.stream("GET", f"/repos/{owner}/{repo}") as response:
                if response.is_redirect:
                    raise GitHubReadOnlyError("github_redirect_rejected")
                if response.status_code != 200:
                    # Do not read or expose provider error bodies or request headers.
                    raise GitHubReadOnlyError(f"github_api_http_{response.status_code}")

                body = bytearray()
                for chunk in response.iter_bytes(chunk_size=8192):
                    body.extend(chunk)
                    if len(body) > MAX_RESPONSE_BYTES:
                        raise GitHubReadOnlyError("github_response_too_large")
        except httpx.TimeoutException:
            raise GitHubReadOnlyError("github_request_timeout") from None
        except httpx.RequestError:
            raise GitHubReadOnlyError("github_request_failed") from None

        try:
            payload = httpx.Response(200, content=bytes(body)).json()
        except ValueError:
            raise GitHubReadOnlyError("github_response_not_json") from None

        if not isinstance(payload, dict):
            raise GitHubReadOnlyError("github_response_schema_invalid")

        full_name = payload.get("full_name")
        repo_id = payload.get("id")
        private = payload.get("private")
        archived = payload.get("archived")
        default_branch = payload.get("default_branch")
        visibility = payload.get("visibility")
        updated_at = payload.get("updated_at")

        if (
            not isinstance(full_name, str)
            or full_name.casefold() != expected_name.casefold()
            or type(repo_id) is not int
            or repo_id <= 0
            or type(private) is not bool
            or type(archived) is not bool
            or not isinstance(default_branch, str)
            or not default_branch
            or len(default_branch) > 255
            or not isinstance(visibility, str)
            or visibility not in {"public", "private", "internal"}
            or not isinstance(updated_at, str)
            or len(updated_at) > 64
        ):
            raise GitHubReadOnlyError("github_response_schema_invalid")

        checked_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        return {
            "connector_id": "github",
            "operation": "repository_metadata_read",
            "capability": "inventory_read",
            "state": "reachable",
            "repository": full_name,
            "repository_id": repo_id,
            "visibility": visibility,
            "private": private,
            "archived": archived,
            "default_branch": default_branch,
            "provider_updated_at": updated_at,
            "http_status": response.status_code,
            "authentication_mode": "token" if self._authenticated else "anonymous",
            "account_identity_verified": False,
            "checked_at": checked_at,
            "evidence_ref": f"github-rest://repos/{owner}/{repo}",
        }
