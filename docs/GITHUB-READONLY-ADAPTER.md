# GitHub read-only repository adapter

**Status: implemented on an isolated branch; not wired into the connector dispatcher or deployed.**

## Purpose

Provide one narrowly scoped provider adapter for the first GhostCorp connector execution milestone. It reads repository metadata from GitHub's fixed REST API origin and never performs writes.

## Contract

- Capability: inventory_read only.
- Operation: GET /repos/{owner}/{repo}.
- Origin is fixed to https://api.github.com; callers cannot supply a URL, host, query string or arbitrary path.
- Owner/repository path segments are validated before network access.
- Redirects are rejected.
- Request timeout is bounded to 0.2-15 seconds.
- Response streaming is capped at 64 KiB.
- Only a small allowlist of repository metadata is returned.
- Provider error bodies, response headers and credentials are never included in observations or sanitized exception messages.
- account_identity_verified is always false: repository metadata does not prove the authenticated account's identity.
- No OAuth flow, token refresh, write API, webhook, polling loop or scheduler is included.

## Optional credential

For a public repository, the endpoint can be called without a token. For private repository metadata, configure GHOSTCORP_GITHUB_READ_TOKEN outside source control with only the GitHub repository Metadata: read permission. Never copy a ChatGPT connector token into this setting. Never log or return the token.

Official endpoint and permission references:

- https://docs.github.com/en/rest/repos/repos#get-a-repository
- https://docs.github.com/en/rest/authentication/permissions-required-for-fine-grained-personal-access-tokens

## Verification

The focused tests use httpx.MockTransport; they do not contact GitHub or require credentials. They cover fixed-origin GET behavior, optional token handling, path injection rejection, redirect rejection, sanitized HTTP errors, response-size limits, schema validation and timeouts. CI on this branch must independently verify the committed code.

## Integration boundary

The GitHub-only inventory routine is now present in the routine catalogue and the preflight allowlist. The adapter is not yet invoked by an execution dispatcher or durable queue worker, and it is not connected to the connector run ledger. It is a provider adapter implementation candidate only. The next integration step must:

1. Call the existing fail-closed preflight first.
2. Add an explicit runtime adapter-registry mapping from github/inventory_read to this adapter; preflight capability metadata alone does not invoke it.
3. Re-check owner authorization and global pause immediately before the provider request.
4. Record a bounded, sanitized observation in the existing connector run/event ledger.
5. Complete the existing queue lease only after the result is validated and recorded.

No backend credential is provisioned by this change. No production deployment or live backend execution is claimed.
