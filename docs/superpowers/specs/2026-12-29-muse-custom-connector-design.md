# Muse Custom Connector Gateway Design

Date: 2026-12-29
Status: PROPOSED FOR OWNER REVIEW

## Goal

Expose a small, private, read-only GhostCorp MCP endpoint that the user's existing Muse assistant can connect to through Muse Custom Connectors. This is the Muse-to-GhostCorp direction; it does not remotely control Muse or expose Muse chat to ChatGPT.

## Existing architecture

The canonical service is the existing FastAPI backend in `app/main.py`. The backend has an owner identity gate and deployment-only admin token, but no MCP endpoint. The integration map records `https://api.ghostcorpnet.com` as a planned private API origin and explicitly says live DNS, TLS, deployment and readiness are not verified. The repository already has an open draft PR #125; this work uses a separate branch based on main and must not modify or merge that PR.

## Initial connector scope

Expose only low-risk read-only tools:
- `ghostcorp_status`: return a minimal service and connector status, with no private configuration or secret values.
- `ghostcorp_capabilities`: return a versioned, allowlisted list of connector capabilities and their read-only scope.

Do not expose CRM/customer records, file access, arbitrary HTTP fetch, shell/terminal, repository writes, email, payments, account creation, or agent execution in this first slice. Future tools require separate threat review, explicit scopes and tests.

## Transport and authentication

- Use the official Model Context Protocol Python SDK with Streamable HTTP transport, mounted into the existing FastAPI application at `/mcp`, subject to current SDK compatibility and dependency audit.
- Keep the existing FastAPI service as the sole application runtime.
- Require a dedicated `GHOSTCORP_MUSE_CONNECTOR_TOKEN` bearer credential, distinct from `FEDERATION_ADMIN_TOKEN`, OAuth cookies, and all other credentials.
- Fail closed when the dedicated token is missing or malformed. Compare token values in constant time. Never return credentials in responses or logs.
- Bound request body size and tool input sizes; reject unknown tools and unexpected fields.
- Disable state-changing tools in this milestone.
- Add no wildcard CORS or public unauthenticated access.
- Avoid logging request bodies, authorization headers, cookies, or tool arguments that may contain personal data.

## Reliability and operations

- Provide a health/status result that clearly distinguishes app process health from Muse connectivity.
- Set bounded request timeouts and return stable, sanitized error codes.
- No automatic retry for non-idempotent operations; this first slice has no mutations.
- Add structured audit metadata for tool name, outcome, request correlation ID, and timestamp without secrets or prompt contents.
- The connector must not claim that Muse is connected until a real authenticated handshake has been observed.
- Codespaces may be used for development and temporary testing only; it is not a 24/7 host. Production connection requires a verified HTTPS deployment and DNS/TLS.

## Acceptance criteria

1. A missing or invalid Muse connector token is rejected.
2. A valid token can call only the two allowlisted read-only tools.
3. Status output contains no secrets or internal environment values.
4. Unknown tools and malformed/oversized requests fail safely.
5. MCP endpoint is mounted on the existing FastAPI app without changing unrelated routes.
6. Focused tests and the full existing suite pass; dependency audit and container smoke test pass in CI.
7. Documentation gives Muse the endpoint path, auth expectations and setup instructions, but does not invent a live endpoint or claim deployment.
8. No credentials, paid services, production configuration or existing PRs are modified.

## Explicitly out of scope

- Muse browser automation or control of Muse chat.
- Reverse connection from ChatGPT into Muse.
- Remote worker hosting, 24/7 guarantees, or paid infrastructure.
- Write-capable tools, arbitrary agent execution, or privileged business operations.
- Production deployment and DNS changes.
