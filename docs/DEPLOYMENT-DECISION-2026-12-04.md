# GhostCorp deployment decision — 2026-12-04

## Verified repository state

- Backend repository: `koalstingkdelaney-gif/Ghostcorp` (default branch `main`).
- Website repository: `koalstingkdelaney-gif/ghostcorpnet-site` (default branch `main`).
- The website must remain on its existing deployment. Do not replace it or change DNS as part of backend hosting.
- The backend is a FastAPI application whose current persistence layer is SQLite.
- The Docker image expects a durable writable volume mounted at `/data`; `AGENCY_DB_PATH=/data/agency.db`.
- The Cloudflare Worker in `infra/cloudflare/ghostcorp-api-proxy.js` is a narrow reverse proxy. It is not the FastAPI application host and does not provide database persistence.
- The proxy must only receive the documented API/auth/webhook/health routes. Static VR and website routes must remain on the existing website host.

## Deployment constraint

Do not deploy the existing SQLite backend to an ephemeral filesystem. A restart, redeploy, or instance replacement could lose customer submissions, audit records, approvals, queue state, agent lifecycle state, and sales records.

The free-first spend cap remains **$0 before revenue**. Do not create a paid service, upgrade a plan, attach a payment method, or enable automatic paid scaling without explicit owner approval.

## Viable deployment paths

### Path A — durable-volume container host

Keep the existing FastAPI + SQLite + Docker architecture. Select a host that explicitly provides a persistent writable volume mounted at `/data`, HTTPS, private environment secrets, and a supported deploy from the existing GitHub repository.

This is the least disruptive architecture. If the only suitable volume is paid, deployment remains blocked until the owner explicitly approves the exact plan and cost. Sleeping free instances are not equivalent to an always-on service.

### Path B — Cloudflare-native application and storage migration

Use Cloudflare Workers for the application only after validating FastAPI/ASGI compatibility and porting persistence away from local SQLite to a supported durable service such as D1 or Durable Objects. This is a code migration, not a simple upload of the existing Docker image. Audit every SQLite call, transaction, migration, locking assumption, and background-worker path before selecting this route.

Cloudflare Workers can still provide the narrow same-origin proxy after a separate HTTPS backend origin exists. Do not confuse proxy deployment with backend deployment.

## Required owner-controlled setup

1. Owner creates and verifies the Cloudflare account, if that is the chosen proxy/DNS account.
2. Owner confirms which existing GhostCorp zone and resources are present. Never duplicate or overwrite existing resources.
3. The deployment engineer confirms the hosting target and persistence model before creating production resources.
4. Owner enters provider credentials only into the provider's secret manager or the exact GitHub Actions secret form. Never paste secrets into chat, issues, commits, or browser code.
5. Owner completes any required account verification, terms acceptance, OAuth app ownership, or payment authorization.

## Production acceptance checks

- [ ] Deployment is connected to the correct backend repository and pinned to the intended branch.
- [ ] `/health` and `/ready` return expected results over HTTPS.
- [ ] A test record survives a controlled restart and redeploy.
- [ ] Backups are encrypted, restored to a clean test database, and stored off-host.
- [ ] Owner OAuth allowlist and exact callback are configured.
- [ ] Signed-out requests cannot read private business records or mutate private state.
- [ ] CSRF and same-origin protections pass.
- [ ] Worker routes are limited to `/auth/*`, `/api/*`, `/webhooks/*`, `/health`, and `/ready`.
- [ ] Existing static website and VR routes continue to load unchanged.
- [ ] Webhook signature verification, idempotency, refunds, and reconciliation are tested before checkout is enabled.
- [ ] Quest 3 browser, WebXR session, controllers, performance, and reconnect behavior are physically tested.

## Current truthful status

As of this document, no production backend host, persistent production volume, Cloudflare Worker route, production database, owner OAuth configuration, or Quest 3 end-to-end session has been verified. The existing Worker source is committed but not deployed. No customer-facing payment flow or autonomous worker fleet is claimed live.

Continue safe repository preparation while owner-controlled account setup is pending. Do not mark any item complete without a live check and recorded evidence.
