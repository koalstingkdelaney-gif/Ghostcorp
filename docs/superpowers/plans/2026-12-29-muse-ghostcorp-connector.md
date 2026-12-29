# GhostCorp Muse Connector Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Expose a narrow, authenticated, read-only Streamable HTTP MCP endpoint from the existing GhostCorp FastAPI backend for Meta Muse to connect to.

**Architecture:** Mount the official Python MCP SDK server into the existing FastAPI application at `/mcp`. A dedicated Muse-only bearer token authenticates the endpoint before MCP handling; initial tools expose only approved status, capability, and integration-guide information.

**Tech Stack:** Existing FastAPI/Pydantic backend, official MCP Python SDK, pytest, existing CI.

**Spec:** `docs/superpowers/specs/2026-12-29-muse-ghostcorp-connector.md`

## Global Constraints

- Preserve the existing FastAPI application and owner-authentication boundary.
- Never reuse `FEDERATION_ADMIN_TOKEN` as the Muse credential.
- No secrets in Git, chat, query strings, tool arguments, or logs.
- Initial MCP tools are read-only; no shell, arbitrary URL, file, deployment, messaging, payment, or account-management tools.
- Free-first; no infrastructure creation or paid spend without explicit approval.
- Do not claim deployment or availability until externally verified.

## Review Focus

- Missing or invalid bearer token must fail closed before MCP processing.
- Query-string or tool-argument credentials must never authenticate.
- Token must never appear in logs or error responses.
- MCP initialization and tool discovery must work over Streamable HTTP.
- Host/origin, body-size, timeout, and concurrency limits must not weaken existing API protections.

---

### Task 1: Add dedicated Muse credential configuration and authentication tests

**Files:**
- Create: `app/muse_connector_auth.py`
- Modify: `app/config.py` only if existing configuration conventions require it
- Test: `tests/test_muse_connector_auth.py`

**Interfaces:**
- Produces `authenticate_muse_request(authorization: str) -> bool`.
- Reads only `GHOSTCORP_MUSE_MCP_TOKEN`.
- Rejects missing configuration and malformed/non-bearer credentials; compare secrets using `hmac.compare_digest`.

- [ ] Write tests for valid, missing, malformed, wrong, and unconfigured tokens.
- [ ] Run the focused tests and verify they fail because the module/function is absent.
- [ ] Implement the minimal authentication helper.
- [ ] Run the focused tests and verify they pass.
- [ ] Review that neither token values nor authorization headers enter logs/errors.

### Task 2: Add a read-only MCP server and mount it into FastAPI

**Files:**
- Create: `app/muse_connector.py`
- Modify: `app/main.py`
- Modify: `requirements.txt`
- Test: `tests/test_muse_connector.py`

**Interfaces:**
- MCP endpoint: `POST/GET/DELETE /mcp` as required by Streamable HTTP.
- Tools: `ghostcorp_status()`, `ghostcorp_capabilities()`, `ghostcorp_integration_guide()`.
- Server is stateless; FastAPI lifespan must initialize the MCP session manager.
- Authentication middleware applies only to `/mcp` and does not alter existing routes.

- [ ] Write protocol and route tests for unauthenticated denial, authenticated initialize, tool discovery, and each tool's read-only output.
- [ ] Run focused tests and verify expected failures.
- [ ] Add the official MCP SDK dependency using a compatible, pinned range selected from current SDK guidance.
- [ ] Implement the MCP tools and mount with lifespan handling.
- [ ] Run focused tests and verify they pass.
- [ ] Verify all returned data is allowlisted and contains no secrets or private customer records.

### Task 3: Document operations and deployment gates

**Files:**
- Create: `docs/MUSE-CONNECTOR-SETUP.md`
- Modify: `README.md`
- Modify: `docs/INTEGRATION-MAP-AND-RELEASE-GATES.md`
- Test: documentation link and configuration checks in existing CI where appropriate.

- [ ] Document the proposed endpoint URL, token provisioning/rotation, Muse Secure Credentials Store flow, read-only tool inventory, and disconnect procedure.
- [ ] Explicitly label the endpoint unavailable until deployment and external MCP smoke tests pass.
- [ ] Verify docs link to the existing backend deployment gate and do not claim a live service.

### Task 4: Full verification and review

- [ ] Run focused connector tests.
- [ ] Run the full repository test suite.
- [ ] Run Ruff, dependency audit, and existing CI checks.
- [ ] Inspect the final diff for secret leakage, widened privileges, and unrelated changes.
- [ ] Keep the pull request draft until CI is green and the endpoint is externally verified.
