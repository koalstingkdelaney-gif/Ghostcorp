# GitHub read-only repository adapter

**Status: implemented on an isolated branch; not wired into the connector dispatcher or deployed.**

## Purpose

Provide one narrowly scoped provider adapter for the first GhostCorp connector execution milestone. It reads repository metadata from GitHub's fixed REST API origin and never performs writes.

## Contract

- Capability: `inventory_read` only.
- Operation: `GET /repos/{owner}/{repo}`.
- Origin is fixed to `https://api.github.com`; callers cannot supply a URL, host, query string or arbitrary path.
- Owner/repository path segments are validated before network access.
- Redirects are rejected.
- Request timeout is bounded to 0.2–15 seconds.
- Response streaming is capped at 64 KiB.
- Only a small allowlist of repository metadata is returned.
- Provider error bodies, response headers and credentials are never included in exceptions or observations.
- `account_identity_verified` is always `false`: repository metadata does not prove the authenticated account's identity.
- No OAuth flow, token refresh, write API, webhook, polling loop or scheduler is not included.

> GitHub REST API docs: https://docs.github.com/en/rest/repos/repos#get-a-repository
