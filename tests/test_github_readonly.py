import httpx
import pytest

from app.github_readonly import (
    GitHubReadOnlyAdapter,
    GitHubReadOnlyError,
    MAX_RESPONSE_BYTES,
    TOKEN_ENV,
)


def repository_payload():
    return {
        "id": 123,
        "full_name": "octocat/Hello-World",
        "private": False,
        "archived": False,
        "default_branch": "main",
        "visibility": "public",
        "updated_at": "2026-12-28T12:00:00Z",
        "description": "This field must not escape the adapter.",
        "owner": {"login": "octocat", "email": "private@example.invalid"},
    }


def test_reads_fixed_origin_get_and_returns_only_allowlisted_fields(monkeypatch):
    monkeypatch.delenv(TOKEN_ENV, raising=False)
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json=repository_payload())

    with GitHubReadOnlyAdapter(transport=httpx.MockTransport(handler)) as adapter:
        result = adapter.get_repository("octocat", "Hello-World")

    assert len(requests) == 1
    assert requests[0].method == "GET"
    assert str(requests[0].url) == "https://api.github.com/repos/octocat/Hello-World"
    assert "Authorization" not in requests[0].headers
    assert result["state"] == "reachable"
    assert result["capability"] == "inventory_read"
    assert result["account_identity_verified"] is False
    assert result["repository"] == "octocat/Hello-World"
    assert "description" not in result
    assert "owner" not in result
    assert "private@example.invalid" not in repr(result)


def test_uses_optional_read_token_without_returning_it(monkeypatch):
    secret = "read-only-test-token"
    monkeypatch.setenv(TOKEN_ENV, secret)
    captured = []

    def handler(request):
        captured.append(request.headers.get("Authorization"))
        return httpx.Response(200, json=repository_payload())

    with GitHubReadOnlyAdapter(transport=httpx.MockTransport(handler)) as adapter:
        result = adapter.get_repository("octocat", "Hello-World")

    assert captured == [f"Bearer {secret}"]
    assert result["authentication_mode"] == "token"
    assert secret not in repr(result)


@pytest.mark.parametrize("owner,repo", [
    ("../octocat", "Hello-World"),
    ("octocat", "../private"),
    ("octocat/other", "repo"),
    ("octocat", "repo?per_page=100"),
    ("", "repo"),
])
def test_rejects_path_injection_before_network(owner, repo, monkeypatch):
    monkeypatch.delenv(TOKEN_ENV, raising=False)
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=repository_payload())

    with GitHubReadOnlyAdapter(transport=httpx.MockTransport(handler)) as adapter:
        with pytest.raises(ValueError):
            adapter.get_repository(owner, repo)

    assert calls == []


def test_rejects_redirect_without_following_it(monkeypatch):
    monkeypatch.delenv(TOKEN_ENV, raising=False)
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(302, headers={"Location": "https://example.invalid/"})

    with GitHubReadOnlyAdapter(transport=httpx.MockTransport(handler)) as adapter:
        with pytest.raises(GitHubReadOnlyError, match="github_redirect_rejected"):
            adapter.get_repository("octocat", "Hello-World")

    assert len(calls) == 1


def test_http_error_does_not_expose_provider_body(monkeypatch):
    monkeypatch.delenv(TOKEN_ENV, raising=False)

    def handler(request):
        return httpx.Response(404, json={"message": "private detail secret-value"})

    with GitHubReadOnlyAdapter(transport=httpx.MockTransport(handler)) as adapter:
        with pytest.raises(GitHubReadOnlyError, match="github_api_http_404") as error:
            adapter.get_repository("octocat", "Hello-World")

    assert "secret-value" not in str(error.value)
    assert "private detail" not in str(error.value)


def test_rejects_oversized_response(monkeypatch):
    monkeypatch.delenv(TOKEN_ENV, raising=False)

    def handler(request):
        return httpx.Response(200, content=b"x" * (MAX_RESPONSE_BYTES + 1))

    with GitHubReadOnlyAdapter(transport=httpx.MockTransport(handler)) as adapter:
        with pytest.raises(GitHubReadOnlyError, match="github_response_too_large"):
            adapter.get_repository("octocat", "Hello-World")


def test_rejects_mismatched_provider_payload(monkeypatch):
    monkeypatch.delenv(TOKEN_ENV, raising=False)

    def handler(request):
        payload = repository_payload()
        payload["full_name"] = "someone-else/repository"
        return httpx.Response(200, json=payload)

    with GitHubReadOnlyAdapter(transport=httpx.MockTransport(handler)) as adapter:
        with pytest.raises(GitHubReadOnlyError, match="github_response_schema_invalid"):
            adapter.get_repository("octocat", "Hello-World")


def test_timeout_is_sanitized(monkeypatch):
    monkeypatch.delenv(TOKEN_ENV, raising=False)

    def handler(request):
        raise httpx.ReadTimeout("sensitive request details")

    with GitHubReadOnlyAdapter(transport=httpx.MockTransport(handler)) as adapter:
        with pytest.raises(GitHubReadOnlyError, match="github_request_timeout") as error:
            adapter.get_repository("octocat", "Hello-World")

    assert "sensitive request details" not in str(error.value)
    assert error.value.__cause__ is None


def test_rejects_token_with_whitespace(monkeypatch):
    monkeypatch.setenv(TOKEN_ENV, "token with spaces")
    with pytest.raises(ValueError, match="github_read_token_invalid"):
        GitHubReadOnlyAdapter()


def test_timeout_range_is_bounded():
    with pytest.raises(ValueError, match="timeout_seconds_out_of_range"):
        GitHubReadOnlyAdapter(timeout_seconds=30)
