# GhostCorp Bot Hub and Workflow Journal

Status: design and operating standard drafted; backend persistence and bot enrollment API are not yet implemented.

## Purpose

Give every current and future GhostCorp bot a consistent, permission-bounded way to connect to approved services and inherit verified workflows. Extend the existing FastAPI backend, worker queue, owner authentication, spend governor, pause switch, and audit logging. Do not create a second agent registry or competing queue.

## Workflow journal schema

Every meaningful run should append one record containing:

- `workflow_id`, `workflow_name`, `workflow_version`
- `status`: `planned`, `running`, `blocked`, `failed`, or `verified`
- `actor_id`, `actor_type`, `task_id`, `started_at`, `finished_at`
- `goal`, `non_secret_inputs`, ordered `steps`, `tool_names`
- `artifact_refs`, `verification_checks`, `evidence_refs`
- `error_class`, `retry_count`, `next_safe_action`
- `approval_required`, `approval_ref`, `spend_allowed`, `external_contact_allowed`

Records are append-only. Corrections create a new event referencing the prior record. Redact passwords, API keys, OAuth codes, access/refresh tokens, cookies, browser profiles, SSNs, ID numbers, and payment credentials. Store secret-manager references only, never secret values.

## Bot registry record

Minimum registration fields:

- `bot_id`, `display_name`, `provider`, `provider_account_label`
- `integration_type`: `mcp`, `openapi`, `oauth`, `local_worker`, `browser_worker`, or `manual`
- `status`: `pending`, `pending_owner_action`, `active`, `blocked`, `revoked`, or `failed`
- `endpoint_origin`, `capabilities`, `scopes`, `data_access`
- `spend_limit_usd` (default 0), `external_contact_allowed` (default false)
- `owner_approval_required`, `approved_by`, `approved_at`
- `credential_reference` (secret-manager key name only)
- `terms_reviewed_at`, `connected_at`, `last_health_check_at`, `health_status`

## Bot onboarding workflow

1. Identify the provider and its official API, MCP, OAuth, or browser integration path.
2. Record documented scopes, terms, data access, rate limits, pricing, and signup requirements.
3. Create a pending registration. Do not call it connected.
4. Apply least privilege: read-only, no external contact, no publishing, and zero spend by default.
5. Pause for owner approval for account creation, OAuth consent, identity verification, paid plans, billing, external messages, publishing, or private data access.
6. Complete sign-in only through the provider's official flow. Never collect passwords or bypass CAPTCHA, MFA, identity checks, age checks, or terms.
7. Run a harmless read-only health check.
8. Set status to active only after verified connectivity. Otherwise record the exact blocked reason and next safe action.
9. Append audit events for capability changes, token rotations, failures, disconnections, and revocations.

## Existing connector and browser worker

The existing backend has a private Muse connector in `app/muse_connector.py` with:

- `GET /api/muse/openapi.json`
- `GET /api/muse/v1/status`
- `GET /api/muse/v1/divisions`
- `POST /api/muse/v1/tasks`

The connector uses `X-Muse-Connector-Key`; `MUSE_CONNECTOR_TOKEN` must be configured as a private deployment secret. `MUSE_CONNECTOR_WRITE_ENABLED` defaults to `0`. Research tasks are bounded and forced to disable external tools, external contact, and spend. HTTP 202 means queued, not completed.

The native Muse website worker is in `browser_worker/muse_worker.py`. It uses Playwright locally, keeps the browser profile on the owner-controlled machine, and supports a watched task folder. It is not a paid remote browser service. It still needs an available host with Chromium, owner sign-in, and verified Muse selectors. Do not upload browser profiles or cookies to GitHub.

Do not assume `https://ghostcorpnet.com` is the deployed API origin. Verify the real backend host and route before configuring any bot connector.

## Current implementation log

| Work item | Status | Evidence / limitation |
|---|---|---|
| Existing Muse API bridge | Implemented in repository | `app/muse_connector.py`, `docs/MUSE-CONNECTOR.md`; deployment still needs verification |
| Native Muse browser worker | Draft implementation | `browser_worker/muse_worker.py`; local Playwright runtime and Muse selectors still need owner-side verification |
| Watched task-folder queue | Implemented in worker draft | `--watch-dir` and `--results-dir`; not yet wired into the server's durable queue |
| GhostCorp Bot Hub plugin | Private plugin package created | Current release is a workflow/onboarding skill; it is not yet a live MCP server or verified API connector |
| Durable workflow journal | Specification only | Backend append-only storage and API routes remain to be implemented |
| Bot registry and enrollment | Specification only | Registration, health checks, permissions, revocation, and multi-provider signup automation remain to be implemented |

## Required next engineering steps

1. Inspect current queue/store/agent registry before adding persistence; reuse existing primitives.
2. Implement append-only workflow events with redaction and owner-only read access.
3. Implement bot registry and enrollment state machine with zero-spend, least-privilege defaults.
4. Add owner approval gates for OAuth consent, identity checks, account creation, payments, external contact, and publishing.
5. Add a health-check adapter interface for MCP, OpenAPI, OAuth, local workers, and browser workers.
6. Connect the browser worker to the existing durable task queue without introducing a competing queue.
7. Add tests for redaction, authorization, duplicate registrations, revocation, audit ordering, spend gates, and failed provider onboarding.
8. Verify CI, deployment, health checks, and one harmless end-to-end connection before describing the system as operational.

## Standard handoff for future bots

Every handoff must include: objective, current state, exact next action, repository/file references, required capability, permission limits, verification criteria, and stop conditions. The receiving bot appends its own events and evidence rather than rewriting history.
