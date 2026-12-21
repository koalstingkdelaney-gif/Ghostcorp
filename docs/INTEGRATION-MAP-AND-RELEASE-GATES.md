# GhostCorp integration map and release gates

Last reviewed: 2026-12-20

This document records verified integration boundaries. It deliberately distinguishes repository presence, code-level wiring, live connectivity, and production verification.

## Repository roles

| Repository | Verified role | Integration boundary |
|---|---|---|
| `koalstingkdelaney-gif/Ghostcorp` | FastAPI backend, CRM/discovery/proposal APIs, Supabase agency-store migration, Render Docker deployment definition | Private API at `https://api.ghostcorpnet.com`; owner OAuth and API routes |
| `koalstingkdelaney-gif/ghostcorpnet-site` | VR/site repository; contains `vr/action-center.html` | Action Center calls the API origin above with credentialed requests |
| `koalstingkdelaney-gif/Ghostcorpnet.com` | Public product/business website repository; README describes static GitHub Pages deployment | Public commerce/catalog content; do not assume it shares the Action Center backend or Android build |

The three repositories are distinct. A successful static-site deployment does not prove the private FastAPI backend, Action Center, Android client, or Quest environment is live.

## Verified backend persistence

The Supabase migration `supabase/migrations/20261220180412_create_ghostcorp_agency_store.sql` was applied to project `kzvqvdryhnshzfrqbhnz`. The agency CRM tables have RLS enabled and no anon/authenticated policies. The service-role key is intentionally not stored in this repository.

The backend supports a selectable SQLite/Supabase agency store. The Render definition selects Supabase, but other legacy SQLite subsystems remain under `/tmp/agency.db` and are not durable on a stateless free web service. Do not label the whole platform production-durable until those stores are migrated and tested.

## Website-to-API contract

The owner Action Center at `ghostcorpnet-site/vr/action-center.html` declares `https://api.ghostcorpnet.com` as its API base. It uses credentialed fetch requests and CSRF tokens for mutating calls. It expects owner OAuth/session routes and private APIs including:

- `/auth/me`, `/auth/github/start`, `/auth/logout`
- `/api/owner/action-center`
- `/api/leads`, `/api/leads/{id}/qualify`, `/api/leads/{id}/proposal`
- `/api/discovery/openstreetmap`

This is code-level wiring only. Live end-to-end connectivity remains unverified until the API domain resolves to the deployed Render service, `/ready` passes, OAuth succeeds, and authenticated Action Center reads and writes pass.

## Render deployment plan

A new Render Blueprint plan was created in the connected workspace, without changing any existing service:

- Blueprint: `exs-dck9e3t9el5s73bv3fdg`
- Planned free web service: `ghostcorp-api-d50i`
- Region: Ohio
- Runtime: Docker, repository `Ghostcorp`, branch `main`
- Health check: `/ready`
- Planned dashboard review: https://dashboard.render.com/blueprint/exs-dck9e3t9el5s73bv3fdg/sync/exe-dck9e4d9el5s73bv3gd0

The plan is not approved or deployed. Render requires these private values before approval:

- `SUPABASE_SERVICE_ROLE_KEY`
- `AGENCY_PAUSED` (first boot should remain paused)
- `FEDERATION_ADMIN_TOKEN`
- `GITHUB_OAUTH_CLIENT_ID`
- `GITHUB_OAUTH_CLIENT_SECRET`
- `GHOSTCORP_OWNER_EMAIL`
- `OWNER_SESSION_SECRET`

Do not commit these values, place them in issue/PR text, or paste them into public chat. Configure them in the Render service Environment page or secure approval flow. The attempted approval without values was rejected and no resources were applied.

After service creation, add `api.ghostcorpnet.com` as a Render custom domain and configure the exact DNS target Render provides. Then verify TLS, `/ready`, GitHub OAuth, CORS, CSRF, and CRM operations.

## Release gates, in order

1. **Backend deploy:** configure the required secrets securely, approve the reviewed free Blueprint, deploy, and verify `/ready`.
2. **Identity and API:** configure the GitHub OAuth app callback, verify owner-only sign-in, CSRF, exact-origin CORS, and private CRM routes.
3. **Persistence:** test Supabase-backed create/read/update/audit paths after service restart; migrate remaining business-critical SQLite stores before claiming durable production operation.
4. **Website integration:** verify Action Center login, dashboard read, discovery, qualification, proposal draft, logout, and failure states against the deployed API.
5. **Android/Spectre:** identify the authoritative Android source repository and build workflow; verify API base URL, auth/session handling, offline behavior, permissions, signed APK, install, and runtime tests. No Android source/build artifact has been verified in this review.
6. **Jarvis and Hive:** complete model/provider adapters, approved routing, task execution, policy enforcement, audit/cost reconciliation, scheduling, monitoring, and kill switch. Do not equate logical agent records with thousands of running agents.
7. **Maps and VR/Quest:** verify map provider/licensing, data provenance, route behavior, VR controls/events, Quest browser/runtime compatibility, and device testing. No Quest production test has been verified here.
8. **Business operations:** keep payments, outbound email/SMS/calls, and spend disabled until their separate credentials, consent controls, customer workflow, reconciliation, and owner approval are tested.
9. **Release:** run CI, dependency/security checks, backup/restore, load and failure tests, mobile/Quest smoke tests, and publish an evidence-backed status with deployed versions and rollback instructions.

## Operating constraints

- Free-first; no paid upgrade or personal spend without explicit approval.
- No outbound contact without documented permission and approved workflow.
- No live payment, contract, payout, or irreversible business action without required owner authorization.
- No unauthorized camera, device, vehicle, network, or third-party system access.
- Keep the service paused until owner authentication and persistence are verified.
- Report implemented, partially implemented, planned, blocked, and production-verified separately.
