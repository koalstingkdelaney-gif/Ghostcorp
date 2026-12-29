# Muse Custom Connector Gateway Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a private read-only MCP endpoint to the existing GhostCorp FastAPI service so Muse can connect to GhostCorp through a custom connector.

**Architecture:** Mount the official MCP Python SDK's Streamable HTTP ASGI application into the existing FastAPI service at `/mcp`. Protect every MCP request with a dedicated bearer token and expose only status and allowlisted capability metadata in the first milestone.

**Tech Stack:** Existing FastAPI/Pydantic application, official MCP Python SDK, pytest, Ruff and existing GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-29-muse-custom-connector-design.md`

## Global Constraints

- Preserve the existing FastAPI service and route architecture.
- Use a dedicated `GHOSTCORP_MUSE_CONNECTOR_TOKEN`; never reuse `FEDERATION_ADMIN_TOKEN`.
- Default closed when the dedicated token is missing.
- Initial tools are read-only: `ghostcorp_status` and `ghostcorp_capabilities`.
- No CRM, personal data, shell, arbitrary URL, writes, email, payments or agent execution.
- No secret values, authorization headers, cookies or prompt contents in logs or responses.
- Do not claim live deployment or Muse connectivity without evidence.
- No paid infrastructure or production changes without owner approval.

## Review Focus

- Missing or empty environment token: endpoint must fail closed and expose no tools.
- Incorrect bearer token: reject with a stable authorization error.
- Unexpected tool arguments or oversized requests: reject without execution.
- Status response: must not leak environment variables, credentials, filesystem paths or private data.
- MCP transport failure or malformed request: return sanitized protocol errors without crashing unrelated FastAPI routes.

---

### Task 1: Define the MCP authentication boundary

**Files:**
- Create: `app/muse_connector.py`
- Test: `tests/test_muse_connector.py`
- Modify: `requirements.txt`

**Interfaces:**
- Produces: `build_muse_mcp_app(token: str)` returning the MCP ASGI app, plus pure token-validation helpers used by tests.
- The MCP app exposes only `ghostcorp_status()` and `ghostcorp_capabilities()`.

- [ ] **Step 1: Write failing tests** for missing token, wrong token, correct token, and secret-free status output.
- [ ] **Step 2: Run the focused tests** and verify they fail because the connector module/contract is absent.
- [ ] **Step 3: Add the official MCP SDK dependency** with a compatible bounded version after checking the repository's Python floor and dependency audit constraints.
- [ ] **Step 4: Implement token validation** using constant-time comparison and fail-closed behavior.
- [ ] **Step 5: Implement the two read-only tools** with fixed schemas and minimal output.
- [ ] **Step 6: Run focused tests** and confirm they pass.

### Task 2: Mount the connector into the existing API

**Files:**
- Modify: `app/main.py`
- Test: `tests/test_muse_connector.py`

**Interfaces:**
- Consumes: `build_muse_mcp_app(token: str)`.
- Produces: the existing FastAPI app mounts MCP at `/mcp` only when the dedicated token is configured; otherwise the route fails closed with a safe unavailable response.

- [ ] **Step 1: Add a failing ASGI integration test** proving the existing app exposes the expected MCP route when configured and denies it when unconfigured.
- [ ] **Step 2: Run the test** and verify the expected missing-route/auth behavior.
- [ ] **Step 3: Mount the MCP ASGI app** without changing existing owner routes, CORS policy or global admin token semantics.
- [ ] **Step 4: Verify** the MCP handshake and both tools through an in-process ASGI client.

### Task 3: Document Muse connection setup

**Files:**
- Create: `docs/integrations/MUSE-CUSTOM-CONNECTOR.md`
- Modify: `docs/INTEGRATION-MAP-AND-RELEASE-GATES.md`

**Interfaces:**
- Documents endpoint path `/mcp`, bearer authentication, the two read-only tools, required environment variable name, and the distinction between development and deployed endpoints.
- Does not contain a token or claim a production URL is live.

- [ ] **Step 1: Document the exact Muse custom connector fields** and owner-side secret setup.
- [ ] **Step 2: Add release gates** for HTTPS, DNS, token provisioning, authenticated handshake and revoke/rotate procedures.
- [ ] **Step 3: Verify** all URLs are grounded and all claims distinguish code, deployment and live connection.

### Task 4: Full verification and review

**Files:**
- Modify: `.github/workflows/tests.yml` only if dependency/test paths require it.

- [ ] **Step 1: Run** `python -m pytest -q tests/test_muse_connector.py`.
- [ ] **Step 2: Run** `python -m pytest -q`.
- [ ] **Step 3: Run** `python -m ruff check --select F821,F822,F823 app tests scripts`.
- [ ] **Step 4: Run dependency audit and container smoke test** through CI.
- [ ] **Step 5: Review the diff** for secret leakage, auth bypass, unexpected tools and unrelated changes.
- [ ] **Step 6: Report** the PR URL, CI state, exact endpoint path and any remaining deployment requirements. Do not merge or deploy.

