# GhostCorp Remote MCP Connector for Muse

**Status:** Design proposal; not implemented, deployed, or connected.
**Date:** 2026-12-29

## Goal

Let the user's existing Meta Muse assistant connect outward to GhostCorp through a public HTTPS Model Context Protocol (MCP) endpoint, so Muse can discover approved GhostCorp capabilities without browser automation.

## Existing-system constraints

- Extend the canonical FastAPI backend in this repository; do not create a competing GhostCorp backend.
- Preserve existing owner identity, audit, pause, and spend-governor controls.
- Existing integration documentation names `https://api.ghostcorpnet.com` as the intended API origin, but explicitly says its Render plan is not approved or deployed. Therefore `https://api.ghostcorpnet.com/mcp` is a proposed final URL only, not a live endpoint.
- The existing owner gate uses `FEDERATION_ADMIN_TOKEN`; do not reuse that broad admin secret for Muse.
- No new paid service, external account, deployment, DNS change, or secret value may be created without the required approval.

## Proposed protocol and authentication

- Remote MCP over **Streamable HTTP**, mounted at `/mcp` on the existing FastAPI application.
- Use the official Python MCP SDK and stateless HTTP mode, mounted with the required ASGI lifespan handling.
- Initial authentication: a dedicated, high-entropy, revocable `GHOSTCORP_MUSE_MCP_TOKEN`, accepted only as `Authorization: Bearer <token>`. Compare in constant time. Never accept credentials in query strings or tool arguments.
- Muse should enter the token only through its Secure Credentials Store prompt, never in chat text.
- Do not reuse `FEDERATION_ADMIN_TOKEN`, GitHub OAuth credentials, Supabase credentials, or any other existing secret.
- Fail closed when the dedicated token is absent or invalid. No unauthenticated fallback.

## Initial tool scope (read-only)

1. `ghostcorp_status`: return a minimal service/build/readiness summary, with no environment values or secret metadata.
2. `ghostcorp_capabilities`: list only capabilities explicitly marked available to the Muse connector, including lifecycle status and required approval class.
3. `ghostcorp_integration_guide`: return the public, non-secret connection and operating guide.

No tools that write files, create branches/issues, run commands, deploy, send messages, spend money, modify accounts, or trigger external side effects are included in phase one.

## Security requirements

- Separate Muse token from the existing owner/admin token; support rotation and revocation.
- Authenticate before MCP protocol handling; redact authorization headers and request bodies from logs.
- Bound request size, tool input sizes, execution time, and concurrent requests.
- Restrict CORS/Host/Origin behavior for the actual public hostname; do not treat CORS as authentication.
- Expose no filesystem, shell, arbitrary URL fetch, database query, environment dump, or arbitrary tool-dispatch capability.
- Keep the global pause and $0 spend defaults unchanged.
- Return stable, non-sensitive error messages. Do not reveal stack traces, credentials, or internal service configuration.
- Read-only tools remain read-only even if the caller asks for writes in natural language.

## Verification gates

1. Unit tests prove missing/wrong tokens are rejected and valid tokens reach the MCP handler.
2. MCP protocol tests prove initialize, tool listing, and each read-only tool behave correctly.
3. Security tests cover query-string token rejection, header redaction, oversized requests, malformed payloads, and paused/unconfigured service states.
4. Full repository tests, lint, dependency audit, and deployment smoke tests pass.
5. Deploy only to the already-authorized GhostCorp backend after the host and required secrets are configured. Verify TLS and `/mcp` from an external client.
6. Muse connects using the verified HTTPS URL and secure credential flow; run only read-only smoke tests first.

## Explicit non-goals

- Driving the Muse UI or reading Muse chats from GhostCorp. Meta Muse does not expose a documented public API for controlling the consumer assistant; this connector direction is Muse -> GhostCorp.
- Replacing the GhostCorp backend or the existing owner-auth system.
- Granting Muse general owner-admin access.
- Enabling autonomous write operations in phase one.
- Claiming 24/7 availability from a sleeping Codespace or an unapproved host.
