# GhostCorp Free Agent Connector

**Status: first API-connector milestone implemented on feature branch. Not deployed.**

This is GhostCorp's free-first, Skydive-style connector foundation. It extends the existing persistent agent registry, lifecycle, durable queue, connector operations ledger and owner authentication. It does not create a replacement project.

## What Skydive does

Skydive describes a team of persistent AI agents with their own browser/computer, shared memory, integrations through OAuth/API/MCP, and browser-based operation in sites without APIs. Its migration notice says its current platform is scheduled to wind down on January 4, 2027. This project is an independent implementation, not Skydive software or an official Skydive integration.

## Implemented in this milestone

### Scoped HTTP API gateway
- Owner registers an HTTPS API origin, safe path prefixes and an optional server environment-variable name containing a provider credential.
- Raw credentials are never accepted by the API, written to SQLite, returned to agents or written to audit records.
- Credentials are injected by the backend into outbound requests.
- Owner grants a specific provisioned machine agent read access to a specific connection.
- Agents can list only their own grants and make GET requests only within the configured path prefixes.
- Redirects are rejected; non-HTTPS origins, IP-literal hosts, non-public DNS results, traversal paths and oversized responses are rejected.
- Request timeouts, query-size limits and response-size limits are bounded.
- Connection and grant state is persistent in the existing GhostCorp SQLite database. Configuration, grant, revocation and request outcomes are written to an append-only event journal.
- Gateway access is serialized through a process lock and events are recorded in an append-only table.

### Owner routes
- `GET /api/owner/agent-connections/events` — append-only connector configuration, grant, revocation and request events.\n- `GET /api/owner/agent-connections`
- `POST /api/owner/agent-connections`
- `POST /api/owner/agent-connections/{connection_id}/grant`
- `DELETE /api/owner/agent-connections/{connection_id}/grant/{machine_id}`

### Agent routes
- `GET /api/runtime/connections`
- `POST /api/runtime/connections/{connection_id}/read`

Owner routes use the existing GitHub OAuth/admin gate and global pause switch. Agent routes require the existing machine bearer identity. The existing queue, division boundaries and lifecycle state are retained.

## Registering a connection

Example owner payload (use a server-side environment variable name, never paste the secret value into this request):

```json
{
  "connection_id": "github-read",
  "provider": "GitHub",
  "base_url": "https://api.github.com",
  "allowed_path_prefixes": ["/user", "/repos/koalstingkdelaney-gif/Ghostcorp"],
  "secret_env_name": "GHOSTCORP_GITHUB_READ_TOKEN",
  "auth_header": "Authorization",
  "auth_prefix": "Bearer ",
  "description": "Read-only GhostCorp repository metadata"
}
```

Then grant a provisioned machine agent `["read"]`. The provider token itself must be provisioned through the hosting platform's secret manager/environment settings. The owner endpoint reports whether the named environment variable is configured, but never returns its value.

## Free-first operating model

- No paid proxy, browser service, agent sandbox, model API, subscription or infrastructure is enabled by this module.
- The gateway uses the existing Python, FastAPI, SQLite and HTTPX dependencies.
- A connection can use a provider's free API allowance if the provider offers one; rate limits and terms still apply.
- A server-side secret is only a credential reference. It does not make the provider API or hosting free.
- No paid usage is initiated automatically.

## Safety boundaries

- Current API execution is GET-only. No POST, PUT, PATCH, DELETE, public posting, messaging, payment or trading capability is exposed to agents.
- Provider hosts and paths are selected by the owner, not by the agent.
- OAuth refresh, provider-specific signing, MCP protocol transport and interactive browser automation are not implemented in this first milestone.
- Do not point this gateway at private networks, local services, metadata endpoints, or arbitrary user-supplied URLs.
- Outbound requests fail closed unless a transport is explicitly injected. A normal HTTP client following a separate DNS preflight is not safe because DNS can change between validation and connection. Production network access remains blocked until a reviewed transport pins the validated IP to the actual TLS connection or an enforced egress proxy provides equivalent DNS/IP pinning.
- Sensitive operations remain behind the existing approval ledger and are not executed by this gateway.

## Next milestones

1. Add provider-native OAuth adapters with refresh, revocation, scope inspection and secret-manager references.
2. Add an MCP client transport with server allowlisting, tool manifests and per-agent tool grants.
3. Reuse the existing Playwright browser worker as an isolated browser adapter, with explicit domain allowlists and human handoff for login/2FA/CAPTCHA.
4. Add per-connection rate limits, circuit breakers, provider health checks and egress proxy enforcement.
5. Add a website/VR control panel for connection setup, agent grants, logs and revocation.
6. Add worker lease heartbeats and task dispatch so agents can actually run persistently when a suitable host is available.

## Verification

Focused tests cover grant enforcement, secret injection without disclosure, path boundaries, grant revocation, HTTPS origin validation and fail-closed behavior when no pinned outbound transport is configured. CI and live provider tests are still pending. No production deployment or persistent hosted worker is claimed.
