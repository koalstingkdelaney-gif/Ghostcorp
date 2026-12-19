# Status — 2026-11-27 (rolling engineering record)

## Repository work completed in this update

- Added `app/discovery.py`: provider-neutral ingestion boundary for structured
  business-search results. It makes no network requests and does not scrape
  search-engine result pages.
- Added guarded `POST /api/discovery/import` to the FastAPI app. It enforces
  the global pause switch, limits batches to 100, requires provider provenance,
  validates source URL shape, rejects local/private literal IPs and URLs with
  embedded credentials, and delegates deduplication/opt-out suppression to
  the existing store.
- Added `tests/test_discovery.py` for provenance, unsafe URLs, deduplication,
  suppression, invalid records, and batch limits.
- Updated README to distinguish the ingestion boundary from a live provider.

## Verification state

- GitHub accepted the commits for the new module, API integration, and tests.
- **Tests have not been executed in this environment.** Do not report them as
  passing until CI or a local test run confirms it.
- The discovery endpoint is not connected to a live search/business-data
  provider. It is ready to receive structured results from a separately
  approved adapter; that adapter remains future work.

## Existing Phase 0 + Phase 1 claims (historical, dated 2026-11-02)

The prior status reported 10/10 tests passing on 2026-11-02, a read-only import
of 6,748 leads, 12 opt-out suppressions, 10 audited prospects, and 10 proposal
drafts. Those are historical claims from the previous status report, not
freshly rerun or independently reverified in this update.

## Still blocked / not proven

- Cloud deployment: no production host or live URL verified.
- Payments: disabled; provider onboarding and test-mode integration remain.
- Calling/SMS: disabled; compliance and provider prerequisites remain.
- Live discovery provider: not connected.
- Revenue: no verified customer payment or revenue established.
- CI: must run the test suite and security checks before treating this update
  as verified.

## Operating constraints

- External paid API spend remains $0 before revenue.
- No outbound marketing messages, calls, or texts are enabled.
- No credentials or payment-card data belong in Git.
- Owner approval remains required for spending, paid-provider activation,
  payout changes, customer-facing publication, and production deployment.


## Backup and resilience work (2026-11-24)

- Added `scripts/backup_db.py`: consistent SQLite snapshot via the online backup API, age encryption, decryption/hash round-trip verification, and three-generation retention.
- Added `tests/test_backup.py` for the SQLite snapshot path.
- Added `backups/` to `.gitignore`; runtime backup artifacts must never enter the public repository.
- Tests have not been executed in this environment. No production database, age recipient, or off-host destination was available to verify a live backup.


## Identity-minimal federation foundation (2026-11-26)

- Added `app/federation.py` with SQLite division and machine-agent registries.
- Added `GET /api/federation/status`, plus admin-token-protected division and
  agent provisioning endpoints. The admin token must be configured as
  `FEDERATION_ADMIN_TOKEN` in the runtime environment; it is not stored in Git.
- Agent credentials are generated as machine tokens and only SHA-256 hashes
  are stored. A newly provisioned token is returned once by the provisioning
  endpoint. Provisioned agents are **not running agents**.
- Registry schema intentionally excludes personal names, personal email,
  birth dates, government IDs, addresses, and identity-document fields.
- Added `app/ledger.py` with a provider-neutral append-only event journal and
  an admin-protected simulation endpoint. It is explicitly
  `SIMULATED_ONLY`: it does not hold wallet keys, bank details, card data,
  convert assets, or move money.
- Added `tests/test_federation.py` and `tests/test_ledger.py`.
- GitHub accepted these commits, but tests have **not** been executed. Do not
  claim the new modules are passing until CI or a local test run verifies them.
- No always-on runtime, provider credentials, live wallet, fiat checkout,
  crypto conversion, or USD payout integration has been established.
- The public status endpoints report registry/ledger state only. All writes
  are denied unless the separate federation admin token is configured.


## Durable agent queue foundation (2026-11-26)

- Added `app/agent_runtime.py`: durable SQLite task queue with machine-token
  authentication, division-scoped claiming, role filtering, expiring leases,
  lease-token completion, and idempotent task keys.
- Added admin-token-protected task enqueue plus agent claim/complete/status
  endpoints under `/api/runtime`.
- Added `tests/test_agent_runtime.py` for task lifecycle, division isolation,
  and idempotent enqueue.
- GitHub accepted the source and test commits. Tests have **not** been run in
  this environment; runtime behavior remains unverified until a test run.
- This is queue infrastructure, not an autonomous AI worker. No model
  executor, scheduler, production host, or always-on process is configured.
- Existing machine agents remain provisioned identities; they are not
  automatically running or independently reasoning.


## Public process journal and always-on fleet architecture (2026-11-26)

- Added `app/build_journal.py` with an allowlisted, sanitized public milestone journal.
- Added public read endpoint `GET /api/public/build-journal` and admin-token-protected publish endpoint `POST /api/build-journal/publish`.
- Added `tests/test_build_journal.py` for publication, idempotency, and state validation.
- Added `docs/ALWAYS-ON-OPERATIONS.md` documenting the coordinated ephemeral-worker model, durable shared queue, staggered schedules, leases, recovery, resource limits, and truthful public progress.
- GitHub accepted the code and test commits. Tests have not been executed here.
- The public journal is an API foundation; no automatic scheduled publisher, website widget, or social account integration is active.
- No GitHub Actions workflow was deployed. The connected repository integration previously reported missing workflow permission. No 24/7 server or worker fleet is live.


## Worker queue hardening (2026-11-26)

- Serialized worker-runtime database access within the API process and used
  SQLite `BEGIN IMMEDIATE` around lease recovery and task claiming to prevent
  duplicate claims under concurrent workers.
- Added bounded task/result payload sizes, configurable bounded attempt counts,
  lease-expiry retries, and a terminal `dead_letter` state after retry
  exhaustion. Existing SQLite databases are upgraded additively.
- Added tests for payload-size rejection and retry exhaustion.
- Commits: `0cbfb865216795d435906f9442183c27ef81228e`,
  `e48e9858956d78f9e4423c389a702dee9c76e836`,
  `4a9671ffc65799b888ddfbaa5ee3d4e7dff99a19`.
- The repository contains `.github/workflows/tests.yml`, which is configured
  to run pytest on pushes affecting application, scripts, tests, requirements,
  or the workflow itself. The latest run result has not yet been retrieved.
- These controls harden queue coordination; they do not create a worker,
  connect an AI model, deploy a service, or establish 24/7 uptime.


## Local model gateway foundation (2026-11-26)

- Added `app/model_gateway.py`: an Ollama-compatible local inference adapter.
- The adapter is disabled by default, accepts only loopback HTTP endpoints,
  has no cloud fallback or paid API path, and restricts task types and privacy
  classes. Prompt/output sizes and request timeout are bounded.
- Added `tests/test_model_gateway.py` for disabled defaults, endpoint
  restrictions, privacy/task policy, bounded prompts, and mocked local calls.
- Added `docs/LOCAL-MODEL-GATEWAY.md` and linked it from the README.
- The code is **not connected to the agent queue**, Ollama is not installed or
  configured on a host, and no model is running. Tests have not been confirmed
  green. No always-on inference service is claimed.


## Persistent VR agent-world foundation (2026-11-27)

- Added app/agent_world.py to mirror provisioned machine agents into persistent world profiles with role-based daily routines, allowed workspace zones, authenticated heartbeats, and bounded event history.
- Added admin-protected GET /api/world/snapshot and GET /api/world/events; added machine-token-authenticated POST /api/world/heartbeat.
- Added tests/test_agent_world.py for registry sync, live presence, routine selection, zone validation, and event history.
- Added docs/AGENT-WORLD.md describing presence semantics, deployment stages, privacy boundaries and the distinction between simulated routine and actual live work.
- GitHub accepted the commits. Tests have not been run in this environment.
- No API host, scheduler, model worker, agent heartbeat process, VR-to-API session bridge, or actual live AI population is deployed. Agents without a recent heartbeat are reported as SIMULATED, not LIVE. This work does not create or prove sentience.


## Agent business mission and owner sign-in specification (2026-11-27)

- Added role-specific long-term business missions and a world policy reporting a $0 default paid-spend cap, private sandbox preference, controlled external gateways and owner override.
- Added tests for the world mission and free-first policy. Tests have not been run here.
- Added docs/OWNER-SIGN-IN.md. The requested owner mailbox must remain a private deployment setting and be verified by a real authentication provider; it has not been configured or activated.
- Documented that the static public website does not currently provide verified owner email login or a session bridge to the backend.
- No live AI workers, autonomous business creation, email login, always-on hosting or revenue generation are established by these commits.


## Agent-specific workspace allocation (2026-11-27)

- Added `app/agent_workspaces.py`: empty per-agent directories with random IDs,
  mode-0700 permissions, SQLite metadata, bounded expiry, marker-checked
  release, and explicit expired-workspace cleanup.
- Added owner-admin API routes under `/api/workspaces`; allocation is disabled
  unless `GHOSTCORP_WORKSPACE_ROOT` is configured.
- Added `tests/test_agent_workspaces.py` for separation, disabled defaults,
  invalid identities, expiry cleanup, and marker validation.
- This is directory lifecycle bookkeeping only, not container/OS isolation,
  code execution, artifact quarantine, or a deployed workspace service.
- Tests have not been executed in this environment.


## CI repair and artifact quarantine increment (2026-11-27)

- Fixed the researcher mission text so the research role explicitly includes lawful net-revenue outcomes.
- Corrected a contradictory contributor-approval test: unknown contributor IDs are rejected, a pending contributor can be approved once, and duplicate approval is rejected. The registry's existing owner-review model was preserved.
- Added strict artifact path validation for dot components, repeated separators and trailing separators.
- Added app/artifact_quarantine.py: bounded 1 MiB default intake (10 MiB hard ceiling), active/non-expired workspace verification, no-follow path traversal, symlink/hard-link/special-file rejection, private 0700 roots, 0600 quarantine objects, SHA-256 hashing, source-mutation detection, atomic .part-to-.bin finalization, and basic content classification.
- Added owner-admin API routes POST /api/artifacts/quarantine and GET /api/artifacts/quarantine plus public configuration-only GET /api/artifacts/status; readiness now includes the owner-admin gate.
- Added tests/test_artifact_quarantine.py and API default-deny tests. Latest successful GitHub Actions run: 46085467468 on commit 4029d30babb3c5f7b940c5b3caa4540cee881dc3; **96 passed, 1 warning**.
- The earlier CI run on commit 6b8959df failed with two test failures; both were addressed, and the latest run is green. The Starlette/httpx deprecation warning remains non-fatal.

## Current lifecycle status

- **IMPLEMENTED IN CODE:** agent-specific empty workspaces; signed workload manifests and quota ledger; artifact quarantine copy/hash/metadata/content classification; owner-admin route guards; automated tests.
- **PARTIAL / DISABLED BY DEFAULT:** workspace and quarantine storage. Both private host roots and the owner-admin secret must be configured before intake can run.
- **PLANNED:** malware scanning, owner review decisions, safe export/promotion, quarantine retention and orphan recovery, cleanup reference protection, contributor consent portal, remote job execution, per-job rootless isolation, and VR-to-backend owner session.
- **NOT VERIFIED DEPLOYED:** backend hosting, production API, worker processes, contributor execution, malware scanner, owner sign-in, or VR business-system integration.
- **Website / VR repository:** existing Three.js/WebXR page and in-headset developer workbench are present in the repository. The live cache-busted page previously showed the workbench control; headset entry, controller operation, and direct GitHub publishing from inside Quest are not verified.
- **No production deployment, DNS change, paid service, contributor execution, customer-data access, or financial action was performed in this increment.**


## Department-scoped adaptive VR world learning (2026-11-27)

- Extended `app/agent_world.py` with persistent `world_adaptations` records. Authenticated machine agents can record bounded learning outcomes as declarative changes attached to their own current world zone and registered division.
- Added idempotency keys scoped to each machine identity, supported adaptation types (knowledge clusters, workspace layout, ambient state, workstation upgrades, display panels), bounded configuration fields, and rejection of arbitrary script/HTML properties.
- Added machine-authenticated `POST /api/world/learn`; added owner-admin `GET /api/world/adaptations`; the owner world snapshot now includes recent adaptations.
- Added `tests/test_world_adaptations.py` for zone scoping, idempotency, per-agent event keys, unknown agents, and config bounds.
- Added the adaptive-world contract and current integration limitations to `docs/AGENT-WORLD.md`.
- **Not yet connected:** there is no deployed AI worker fleet, production API host, authenticated VR owner session, or Quest-side adaptation renderer. This increment records and exposes real agent-reported changes; it does not yet make the VR scene automatically evolve or imply bots are already learning.
- Tests have not been run in this environment. A workflow run has not been returned for the test commit; do not treat the tests as passing until CI confirms them.


## Agent lifecycle foundation (2026-11-27)

- Added `app/agent_lifecycle.py` with persistent INITIALIZING / WORKING / SLEEPING / DREAMING / WAKING / PAUSED states and explicit legal transitions.
- Added authenticated agent endpoints for lifecycle state, transitions, and bounded dream-artifact submissions; owner-admin endpoints expose lifecycle status and review inbox.
- Dream artifacts remain AWAITING_REVIEW. The dream system cannot self-approve production changes.
- Updated task claiming so agents with a registered non-WORKING lifecycle state cannot claim ordinary business tasks.
- Added `tests/test_agent_lifecycle.py` for the lifecycle cycle, invalid transitions, dream-only artifact submission, payload limits, and owner-review queue.
- This is coordination and persistence only: no deployed AI workers, autonomous model self-training, dream-realm renderer, isolated dream execution host, or production deployment has been verified. Tests have not been run here.


## Dream-realm business research and product pipeline (2026-11-27)

- Expanded allowed dream artifact types to include customer research, customer-acquisition plans, business models, workflow improvements, product opportunities, and product-release plans.
- Added an owner-admin approve/reject endpoint for dream artifacts. A decision is recorded as APPROVED or REJECTED; approval does not automatically publish, deploy, contact customers, spend money, or promote code.
- Newly provisioned agents are registered in INITIALIZING. The normal-work task queue now fails closed when lifecycle coordination exists: missing lifecycle state or any non-WORKING state prevents new task claims.
- Added tests for dream business artifacts, immutable review decisions, and the lifecycle task-claim gate.
- GitHub Actions run 46095779065 completed successfully on commit 01c3d59cd2c46e20e39e1b9cd6a68594bf3664bf: **110 passed, 1 warning**. The warning is a Starlette/httpx TestClient deprecation notice.
- This is still coordination and review infrastructure, not an AI workforce: no deployed model workers, dream scheduler, actual sleep/dream compute, or automatic research provider is active.

## Dream Realm visual preview (2026-11-27)

- Added a distinct Dream Realm portal and navigable sandbox district to the existing website VR scene in the existing ghostcorpnet-site repository.
- Added a separate visual environment with a floating crystalline core, orbital rings, energy pillars, and ambient particles. The scene is explicitly labelled as a preview, not live agent activity.
- JavaScript module syntax was checked after the update. No Quest 3 headset session, frame-rate benchmark, live backend connection, or authenticated artifact rendering was tested.
- The preview has no live AI, customer data, business credentials, or executable dream workloads connected.


## Private business API access hardening (2026-11-27)

- Fixed an exposed-data risk: prospect records and business pipeline mutations
  previously lacked the owner-admin dependency used by other private platform
  routes.
- Applied the existing `FEDERATION_ADMIN_TOKEN` gate to lead intake, lead
  listing, discovery import, website audits, proposal drafting, job execution,
  and dashboard summary. The secret is supplied only through the backend
  environment and sent as `X-Federation-Admin`; it is not embedded in the site.
- Missing server configuration fails closed with HTTP 503; missing or incorrect
  credentials return HTTP 403. Public health, package catalogue and sanitized
  public build journal remain public.
- Added `tests/test_owner_api_auth.py` for locked, rejected and authorized
  access paths, and updated the existing API smoke test to use the owner gate.
- GitHub Actions run `46096281167` on code commit
  `bc8df36f466ed55e1f05aa24fbe551234d0e83f2` passed:
  **113 passed, 1 warning**. The warning is the Starlette/httpx TestClient
  deprecation notice; no test failures remain on that commit.
- This is an API admin gate, not the finished owner email sign-in or browser
  session bridge. A backend deployment must configure the secret privately
  before private admin routes can be used.


## Customer, commerce, owner and VR integration increment (2026-11-28)

### Owner access and security
- Added GitHub OAuth owner sign-in with an exact account allowlist and a
  separately verified owner email using the `user:email` scope.
- Added signed eight-hour HttpOnly/Secure/SameSite session cookies, CSRF
  protection, exact Origin checks, and server-side session revocation on
  logout. OAuth client values, owner email and HMAC secret remain private
  deployment settings.
- Added owner-authenticated local agent provisioning, lifecycle transitions,
  task claim/completion, task-result listing, and dream-artifact submission.
  The browser worker does not store machine tokens.

### Customer workflow and product discovery
- Added privacy-minimal public problem suggestions with optional contact
  permission, HMAC-keyed rate limiting, and no raw IP storage.
- Added owner review states and a research-task queue. Customer email is
  excluded from researcher task payloads. The current task creates a
  validation brief from supplied context and general knowledge; no live web
  research provider is connected.
- Added a public HTTPS website-audit request flow, owner-triggered
  SSRF-hardened/robots-aware audit, fixed-rate proposal draft, single-use
  customer approval link, and a delivery gate requiring a matching
  provider-verified Gumroad sale and configured package permalink.
- Added owner product drafts, evidence-recorded validation checks, and
  approval gating. Product artifact generation and automatic publication
  remain future work.

### Gumroad
- Added a read-only Gumroad sale verifier that checks Ping sale IDs against
  Gumroad's authenticated sales API, enforces a product permalink allowlist,
  records idempotent sale/refund events, and avoids storing buyer email or
  card data.
- Raw provider amount values are stored without currency-unit conversion.
  Live API credentials, Ping secret, allowlist, service-package mappings,
  payouts and live reconciliation remain unconfigured.

### VR and local inference
- Added standalone local WebGPU chat and a dedicated Web Worker using a
  pinned WebLLM runtime and the SmolLM2 360M Q4F32 model.
- Added an owner-authenticated browser researcher that can process queued
  `research_summary` tasks while the page remains open, then sleep.
- Added a bounded manual dream session: SLEEPING -> DREAMING -> WAKING ->
  WORKING, producing a reviewable product-opportunity artifact. It does not
  self-train, execute code, publish or contact customers.
- Added a private VR agent-presence check and links to the owner Action Center,
  local AI chat, customer request and approval pages.

### Verification
- GitHub Actions run `46098972785` on repository commit
  `3cda5c55a07e46c47cc6118b2fac1ebadb4ff749` passed **148 tests**, built the
  backend Docker image, and started it successfully with a writable
  persistent `/data` mount; the container's `/health` endpoint responded.
  One non-fatal Starlette/httpx TestClient deprecation warning remains.
- The VR/static-site JavaScript modules were syntax-checked in this update.
  GitHub Pages build/deployment run `46098839777` completed successfully on
  site commit `adcbf297581cb905df97d812df2d0fe4ca6d9191`, including the
  customer problem, product-draft and service-request Action Center controls.
  The local dream-session controls are also included. This verifies the
  static Pages build, not Quest 3 hardware operation or backend connectivity.
- No Quest 3 hardware run, WebGPU model initialization, OAuth login, live
  Gumroad Ping, production backend deployment, persistent-volume restore,
  or customer payment/delivery has been performed.

### Deployment state
- The backend Dockerfile now uses `/data/agency.db` and declares `/data` as
  a volume. CI builds the image successfully.
- No backend hosting provider, persistent volume, production secrets,
  reverse proxy, DNS/TLS route, or live API URL has been configured.
- Static GitHub Pages deployment is separate from backend deployment.
  Relative `/api` and `/auth` browser calls require the same-origin proxy
  described in `docs/DEPLOYMENT-AND-INTEGRATION.md`.
- Paid spend remains $0 by default. Do not deploy to ephemeral storage or
  enable paid hosting without explicit owner approval.


## Backend, proxy, and worker integration increment (2026-11-28)

### VR-to-backend contract repair
- The website VR bridge previously requested non-existent `/api/vr/*` paths and expected a snapshot schema that did not match the FastAPI backend.
- Updated the bridge in the existing `ghostcorpnet-site` repository to check `/auth/status`, then `/auth/me`, then fetch `/api/world/snapshot` only for an authenticated owner session.
- The bridge validates the `agents` array and `counts` object, clears private snapshot UI state on an unauthenticated session, avoids localStorage/private snapshot caching, and displays a distinct state when OAuth is not configured.
- Updated VR smoke checks for the actual API contract and the private-cache guard. GitHub Pages deployment run 46177046670 and VR smoke run 46177047638 completed successfully on site commit `b142f3cd144a02688e0e1c56308977bfaebed412`. Run 46177041203 also passed on the preceding commit.
- These are source/CI checks; no actual Quest headset session or live same-origin backend route has been verified.

### Durable Jarvis handoff
- Added `docs/JARVIS-MASTER-HANDOFF.md` as a persistent mission, architecture, owner-constraint, security, product, revenue, investor-readiness, and continuity directive.

### Same-origin API proxy
- Added `infra/cloudflare/ghostcorp-api-proxy.js` and `docs/CLOUDFLARE-API-PROXY.md`.
- The Worker forwards only `/auth/*`, `/api/*`, `/webhooks/*`, `/health`, and `/ready`; static Pages paths remain untouched. It requires an HTTPS `BACKEND_ORIGIN`, preserves same-origin cookies, adds no permissive CORS policy, and marks responses no-store.
- The Worker source is committed but not deployed. The Cloudflare zone, Worker binding, backend origin, route patterns, DNS, and TLS behavior have not been verified.

### Bounded queue worker runner
- Added `scripts/run_worker_loop.py` with bounded task count/runtime, HTTPS enforcement for remote API origins, bounded idle polling, exponential error backoff, graceful SIGTERM/SIGINT handling, and metadata-only logs.
- Added `tests/test_worker_loop.py` for safe limits and API origin validation.
- Documented host setup in `docs/LOCAL-MODEL-GATEWAY.md`. The worker still requires a real backend, provisioned machine token, local Ollama service/model, and a supervisor. No worker is running or deployed.
- GitHub Actions run 46178109512 completed successfully on final worker-runner commit `a51c2428665cbf50d63125a1c2b7800cdbff59e4`: **158 passed, 1 warning**; the backend Docker image built and the container smoke test passed with a writable `/data` mount and successful `/health` response. Run 46177770963 also passed on the prior worker-runner version. These are CI container checks, not a production deployment.

### Hosting discovery and hard blockers
- Inspected the connected Render workspace. It contains several free services, but none is connected to the existing `koalstingkdelaney-gif/Ghostcorp` repository; the listed services belong to unrelated repositories.
- No Render service was created or repurposed. The current free-service options do not establish the durable writable `/data` volume required for this SQLite application. Do not deploy to ephemeral storage and risk loss of owner sessions, approvals, queue state, customer submissions, and audit records.
- The connected Supabase account has an organization but no existing project. No database project was created. Creating a new project requires the owner to select/confirm the organization and the backend would still need a durable host plus a reviewed database migration; the current backend uses SQLite.
- Backend hosting, durable storage, Cloudflare deployment, OAuth secrets, live owner login, Quest hardware testing, and active model compute remain external prerequisites. Paid spend remains $0.


### Oracle deployment kit prepared (2026-11-28)
- Added `infra/oracle/compose.yaml` for the existing FastAPI image with a non-root API container, read-only root filesystem, internal-only API port, persistent host data mount, health check, and Caddy HTTPS origin.
- Added `infra/oracle/Caddyfile`, placeholder-only `backend.env.example`, and `infra/oracle/README.md` with Oracle Always Free account/VM/volume, firewall, DNS, permissions, secret, proxy, and verification steps.
- This prepares the deployment artifact only. No Oracle account, VM, volume, DNS record, private secret, Cloudflare Worker, or live backend has been created.


## Artifact binary-signature inspection correction (2026-11-28)

- Code review found that several magic-byte constants in the quarantine inspector were represented as literal backslash text rather than Python byte escapes. Real ELF/PE executables, ZIP/gzip/7z/RAR/tar archives, PNG/JPEG/GIF/WebP images, and NUL-bearing binary files could therefore be misclassified.
- Corrected the byte signatures and NUL detection in `app/artifact_quarantine.py`.
- Corrected the ZIP and ELF fixtures and added 14 parameterized signature/negative-case checks in `tests/test_artifact_quarantine.py`.
- Commits: `ed299ac1f6eadd8fa7b5218b132756c8ac4bae5c` (inspector), `6c53a5967e7f964a7585b780087b1f921f8d801a` (tests), `9cfff29422b45bfe1a0313917b684f3c05b41d11` (backlog sequence).
- **Verification:** initial run 46203192548 (run 155) caught a test-fixture issue: the synthetic tar header was only 262 bytes, shorter than the inspector's existing minimum header check. The fixture was corrected to a complete 512-byte header in commit `e39678a8d5c0a43237d15129f4583f5a3a01d9d5`. Final run 46203465446 (run 156) completed successfully: **172 passed, 1 warning**; Docker image build and the container smoke test with a writable persistent `/data` mount and successful `/health` response also passed. The non-fatal Starlette/httpx TestClient deprecation warning remains. This is CI/container verification, not production deployment.
- This remains heuristic content classification, not antivirus scanning. No configured production quarantine store or deployed artifacts were available for a live recovery test.
- **Next priority:** GC-OPS-REC-02 — implement a bounded, read-only quarantine reconciliation report for stale partial files and metadata/file mismatches. Keep repair/deletion disabled until findings can be reviewed and any destructive action is explicitly owner-authorized.


## Supabase cloud database foundation (2026-11-30)

- Created the `GhostCorp` Supabase project in the existing organization, US East region; project ref `kzvqvdryhnshzfrqbhnz`.
- Applied the first additive migration: `gc_divisions`, `gc_agents`, `gc_tasks`, and `gc_audit_events`, including bounded states, foreign keys, and lookup indexes.
- Verified all four tables exist, have row-level security enabled, and currently contain zero rows.
- Browser roles `anon` and `authenticated` have no table privileges or RLS policies; direct browser access is denied by default. The private `service_role` is the only granted application role and must never be exposed client-side.
- Added the reproducible migration at `supabase/migrations/20261130090000_ghostcorp_core_foundation.sql` and the operational guide at `docs/SUPABASE-FOUNDATION.md`.
- **Not yet integrated:** FastAPI modules still use SQLite; no runtime adapter, data backfill, production secret, host connection, or cutover has been configured. Existing SQLite data remains untouched.
- The security advisor reports an informational RLS-enabled/no-policy finding on the four tables. This is intentional deny-by-default for browser roles; introduce explicit least-privilege policies only if a future use case requires browser access.
- No paid services were enabled and no credentials were committed.


## Supabase adapter increment (2026-11-30)

- Added `app/supabase_store.py`, an opt-in server-only PostgREST adapter for the initial core schema: bounded health probe, division creation, and bounded task enqueue.
- Added private environment configuration for `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`; both are required together. The adapter rejects non-HTTPS URLs and does not make network calls at application startup.
- Added owner-admin-protected `GET /api/integrations/supabase/status`; it reports configuration/reachability only and suppresses provider error details.
- Added mocked adapter tests for fail-closed defaults, HTTPS enforcement, private headers, and task input bounds.
- Added `docs/SUPABASE-ADAPTER.md`.
- **Not yet live-connected:** no service-role key has been placed in a backend host, no production probe has run, and no existing SQLite federation or task-queue data has been mirrored or migrated. SQLite remains the source of truth. GitHub Actions run [46390266207](https://github.com/koalstingkdelaney-gif/Ghostcorp/actions/runs/46390266207) completed successfully on commit `0ba0e7c4f59b8634b052ca1f8139b3396b5ca8ef`: test step, backend container build, and persistent-data `/health` smoke test all passed. The job-level run is green; no production Supabase credentials or host connection were involved.


## Read-only migration preflight (2026-11-30)

- Added `SupabaseCoreStore.migration_preflight()`: issues GET-only exact-count requests against all four namespaced core tables and returns counts only. It does not read row contents or write to Supabase.
- Added owner-admin-protected `GET /api/integrations/supabase/preflight`: compares SQLite division, agent, and task counts with destination table counts.
- The endpoint always reports `migration_ready: false`. Counts alone cannot validate schema semantics, machine-token conversion, lifecycle/audit preservation, backup integrity, or safe cutover.
- Added tests verifying four GET-only requests, exact-count headers, no writes, and fail-closed handling of missing count metadata.
- Production credentials are still not configured in the backend host; therefore the live preflight has not been run against the project. SQLite remains the active source of truth.


## Supabase migration mapping design (2026-11-30)

- Verified the latest CI run [46390603117](https://github.com/koalstingkdelaney-gif/Ghostcorp/actions/runs/46390603117): test job, Python tests, backend container build, and persistent-data health smoke test all completed successfully.
- Inspected the current SQLite federation, agent task queue, lifecycle, business store and simulation ledger alongside the applied Supabase core schema.
- Added `docs/SUPABASE-MIGRATION-MAPPING.md` with source-to-destination mapping, UUID resolution by division slug, explicit status handling, lifecycle preservation, task lease reset policy, audit-event mapping, exclusions, idempotency and rollback requirements.
- Identified schema gaps that must be addressed before an importer: division purpose; source status preservation; lifecycle cycle/goal/timestamps; task required role and last error; and a stable source event key for idempotent audit import.
- Agent credential hashes and active lease-token hashes are explicitly excluded from migration. Existing live leases must be cleared or quarantined, not silently recreated.
- Updated README to link the mapping document. Commits: mapping `0f790434b50ef97133e569ff2b8bcbc464d28212`; README `529210e3c83467cb3868cff6eccc759d3af1275b`.
- **Design only:** no records were exported or written; no importer, dual-write, credential rotation, production connection, or cutover was performed. SQLite remains the active source of truth. The next safe step is an additive schema migration that preserves the missing fields, followed by migration-tool tests using synthetic fixtures only.


## Supabase migration schema extension (2026-11-30)

- Added additive migration `supabase/migrations/20261130120000_ghostcorp_migration_metadata.sql` (commit `1aff5475eb3de2a50e6d1e8d39fba9cbeb886044`) and applied it successfully to the existing GhostCorp Supabase project.
- Verified with the Supabase table inspector that all four core tables remain empty and RLS-enabled, and that the new fields are present: division `purpose/source_status`; agent `source_status` and lifecycle cycle/transition/goal/reason/timestamp; task `required_role/last_error/source_status/source_task_id`; audit source event key/table/primary key.
- Made `gc_agents.token_hash` nullable so identity metadata can be represented without importing old bearer credentials. No token hashes or live records were copied.
- Added partial unique indexes for task source identity and audit source-event idempotency.
- Security advisor still reports only the four informational RLS-enabled/no-policy findings. This is intentional deny-by-default; browser roles remain without policies or table grants. No new security finding was observed.
- **No data migration occurred:** all four destination tables still contain zero rows; SQLite remains the active source. The extension is schema preparation only. CI for the migration commit is pending verification.


## Supabase migration planner and synthetic tests (2026-11-30)

- Added `app/supabase_migration.py`: pure, no-network row planners for divisions, agents, tasks and legacy audit events. It is not an importer and cannot access either database.
- Added fail-closed handling for unknown statuses, division `PROVISIONED -> paused`, explicit claimed-task requeue/quarantine policy, cleared old task lease/assignment fields, bounded JSON validation, and exclusion of machine-agent token hashes.
- Added recursive redaction for common identity/credential JSON fields plus email, bearer and secret-assignment patterns in task payloads/results/errors and audit details. This is a guardrail, not a replacement for source-field allowlisting or data classification.
- Added synthetic tests in `tests/test_supabase_migration.py` for mapping, invalid states, credential exclusion, claimed-task safety, payload limits, and redaction.
- Two intermediate CI attempts failed while the recursive redaction helper was incomplete. The defect was corrected, then GitHub Actions run [46391658014](https://github.com/koalstingkdelaney-gif/Ghostcorp/actions/runs/46391658014) completed successfully: tests, backend container build, and persistent-data smoke test all passed.
- Updated `docs/SUPABASE-MIGRATION-MAPPING.md` with the planner's actual boundaries. Code commit `10373364e471ed9edf3c18f11796ad00f2c620b8`; test commit `1fe8ad6c132bbe386b915cb008357a0b2c42ff21`; mapping documentation commit `f64aa95ddd2aa98fe4915e22f429df8bc5c4b700`.
- **Still no data migration:** no SQLite rows have been exported or inserted; no destination UUID mapping, batch importer, live Supabase connection, dual-write or cutover exists. Supabase's four core tables remain empty and RLS-enabled. SQLite remains active.
- Next: implement a read-only source inventory and dry-run manifest over synthetic fixtures, then a consistent-backup verifier and reconciliation checks. Do not add live data export/write capability until these gates are tested and separately approved.


## Read-only SQLite inventory increment (2026-11-30)

- Inspected the current application wiring: the FastAPI app passes the
  configured `AGENCY_DB_PATH` to its primary store and the registered
  feedback, product, sales, service, federation, ledger, agent runtime,
  lifecycle, world, quota, workspace, and quarantine stores. Owner sessions
  also use that setting. These are separate tables/components in one
  configured database file, not evidence that the live host database has
  been inventoried.
- Added `app/sqlite_inventory.py`, a read-only inventory command:
  `python -m app.sqlite_inventory`.
- It opens only an existing regular SQLite file with URI `mode=ro`, enables
  `query_only`, runs `quick_check`, and reports schema objects, table
  columns, indexes, foreign keys, aggregate row counts, SQLite metadata, and
  a deterministic schema/count fingerprint. It does not return row values
  or the filesystem path and rejects missing, memory, and symbolic-link paths.
- Added `tests/test_sqlite_inventory.py` for schema/count discovery,
  foreign keys/indexes, deterministic and count-sensitive fingerprints,
  path redaction, missing-file behavior, symlink rejection, and unchanged
  source-file bytes.
- Added `docs/SQLITE-INVENTORY.md` with the operator command, scope,
  limitations and safety boundaries.
- **LIVE HOST INVENTORY NOT RUN:** no authorized backend-host filesystem
  access or actual configured database file was available in this run.
  The tests use synthetic databases only. No live database was read, copied,
  exported, modified, or migrated.
- Next: retrieve CI for this commit; fix any failures, then prepare the
  synthetic migration manifest and isolated backup/restore verification.
  Do not import rows, dual-write, change the production database, or cut over
  without separate explicit owner approval.


### Inventory privacy test correction

- The first CI run for the inventory tests exposed that a schema column's
  literal SQL default was included in the inventory output. This was schema
  metadata, not a row value, but retaining it was unnecessary and could expose
  sensitive literals in a custom schema.
- Updated the inventory to return only a SHA-256 hash of each non-null column
  default definition. The raw default is no longer returned.
- Initial test run `46393115847`: **195 passed, 1 failed**; failure correctly
  caught the raw default value. Fix committed as
  `0ba8860f956641cff2b2d5ac6de8d61edc555ac6`. Re-verification is pending CI.


### Read-only SQLite inventory verification

- GitHub Actions run `46393330872` completed successfully on commit
  `4543a26a9d0c3a4d063a008ec4dec5e7e82185f6`:
  **196 passed, 1 non-fatal Starlette/httpx deprecation warning**;
  backend container build passed; persistent-data `/health` smoke test passed.
- Two earlier inventory CI attempts failed: the first exposed an unredacted
  schema default; the next caught a syntax error in the hash-only correction.
  Both were corrected before the successful run. The final run above is the
  verified result; no failed run is represented as passing.
- The inventory implementation and synthetic tests are now green. The actual
  host-side inventory remains **NOT RUN** until the command is executed on
  the host against its configured `AGENCY_DB_PATH`.


## Parallel migration-manifest and backup/restore work (2026-11-30)

- Created branch `safety/migration-manifest-backup-restore` from `main`.
- Added `scripts/migration_manifest.py`, which consumes the existing read-only
  inventory JSON and produces a redacted table/count manifest. It does not open
  SQLite, read row values, contact Supabase, or import records.
- Added `tests/test_migration_manifest.py` for mapping coverage, fail-closed
  safety markers, invalid counts, and duplicate-table rejection.
- Added `docs/MIGRATION-DRY-RUN-BACKUP-RESTORE.md` with invocation steps,
  manifest interpretation, and a disposable-database restore-verification
  procedure for the existing age-encrypted backup script.
- Commits on this branch: `efd15e9` (manifest), `5966478` (tests),
  `41ca84c` (verification guide).
- These new tests have **not yet been run**. No CI result is claimed.
- No live SQLite file was accessed; actual table counts remain unknown.
- No production backup, off-host copy, independent application restore,
  Supabase import, dual-write, or cutover has occurred.
- Next: run CI on this branch, correct any failures, then exercise backup and
  restore using disposable synthetic data. Obtain authorized backend-host
  access before reporting live inventory results.

## VR world track

- Existing repository status describes persistent VR-agent/world API
  foundations, but no verified current build/deployment of the full
  Meta Quest 3 world is established by this update.
- The VR build has not been changed in this parallel work increment.
- Next VR work remains to inspect the current website/VR repository state,
  verify the current Quest entry point and build pipeline, then implement
  the next isolated visual/interaction increment without claiming a headset
  deployment until tested on the device.


### Migration manifest and backup hardening verification (2026-11-30)

- Hardened `scripts/migration_manifest.py`: requires the inventory's valid
  lowercase SHA-256 fingerprint; rejects boolean/negative row counts, duplicate
  names, empty/oversized table names, and control characters; emits a
  deterministic manifest fingerprint. It remains a pure transformation of
  inventory JSON and has no database or network client.
- Hardened `scripts/backup_db.py`: publishes encrypted backup objects and
  manifests through same-directory atomic renames, applies private 0600
  permissions, uses microsecond timestamp names to avoid same-second
  collisions, publishes the manifest only after the encrypted object, and
  rejects invalid retention values.
- Expanded synthetic tests for deterministic fingerprints, malformed inputs,
  atomic publication, permissions, and mocked age command orchestration.
  The age executable itself and a real age keypair were not exercised by the
  mocked orchestration test.
- An intermediate CI run on commit `5ea119e` found one test-fixture defect:
  the supposed control character was represented as a literal backslash-n.
  Corrected the fixture in commit `d98ae7d`.
- GitHub Actions run
  [46467158541](https://github.com/koalstingkdelaney-gif/Ghostcorp/actions/runs/46467158541)
  completed successfully on `d98ae7d89d92124d133aeab9b44b2855d123100d`:
  **208 passed, 1 non-fatal Starlette/httpx deprecation warning**; backend
  container build and persistent-data `/health` smoke test passed.
- The backup tests use disposable synthetic SQLite files. They do not prove
  an independently restored production backup or a real encrypted backup
  with the owner's recipient.
- No live SQLite host access, real inventory, production backup, off-host
  copy, Supabase data import, dual-write, or cutover occurred. SQLite remains
  the active source of truth.

### Parallel VR flight-control increment (2026-11-30)

- In `koalstingkdelaney-gif/ghostcorpnet-site`, added a visible flight-mode
  toggle to the existing Three.js/WebXR scene, with desktop F-key toggle and
  Space/Ctrl vertical controls, plus Quest right-stick ascent/descent while
  preserving snap turning and grounded movement.
- Updated the static smoke checker to assert the current public live-feed
  contract and the new flight-control input markers. This also addresses the
  existing main-branch smoke failure caused by obsolete private-auth markers.
- Site PR
  [#11](https://github.com/koalstingkdelaney-gif/ghostcorpnet-site/pull/11)
  remains draft and unmerged. VR smoke run
  [46467070249](https://github.com/koalstingkdelaney-gif/ghostcorpnet-site/actions/runs/46467070249)
  passed on the flight-control branch. A subsequent checker-only assertion
  run is recorded separately; no headset test or production deployment is
  claimed.
- The initial flight PR based on an earlier main commit was closed as obsolete;
  the current PR is based on the latest main commit.


## Synthetic migration preflight and bounded status inventory (2026-11-30)

- Extended `app/sqlite_inventory.py` to report bounded aggregate counts for
  SQLite columns named `status` or `mode`. Short enum-like strings are shown
  with counts; nulls are counted; unusual, long, and non-text values are
  represented by a redaction marker and SHA-256 digest. At most 64 distinct
  values are emitted per column. No customer, task, agent, ledger, or audit
  payloads are returned.
- Extended `scripts/migration_manifest.py` with explicit source-column
  policies, intentionally excluded credential/lease columns, unmapped and
  missing expected columns, observed status enum findings, and missing source
  foreign-key declaration checks.
- Added fixed synthetic fixtures for division, agent/lifecycle, task, and audit
  mapping. They exercise unknown statuses, claimed-task quarantine, malformed
  JSON, oversized payloads, and orphan references. The manifest emits aggregate
  counts and deterministic canonical SHA-256 checksums of the redacted
  synthetic mappings only. It reports zero live source rows read and no row
  payloads emitted.
- GitHub Actions run
  [46540388912](https://github.com/koalstingkdelaney-gif/Ghostcorp/actions/runs/46540388912)
  completed successfully on code/test commit
  `1a9ca7df6573e9213a73b9c8e226de5fb73ab3ca`: **211 tests passed, 1
  non-fatal Starlette/httpx deprecation warning**; backend container build
  passed; persistent-data `/health` smoke test passed.
- The first inventory test run after adding status summaries failed because a
  prior privacy assertion expected all status values to be absent. The test was
  corrected to allow only the bounded enum-like status value and verify that
  unusual strings remain redacted. The subsequent full run above passed.
- Current work remains on draft PR
  [#6](https://github.com/koalstingkdelaney-gif/Ghostcorp/pull/6); it has not
  been merged or deployed.
- **LIVE HOST INVENTORY NOT RUN:** no authorized backend-host filesystem access
  or configured database file was available. All row validation uses synthetic
  fixtures. No production backup, independent restore, Supabase import,
  dual-write, or cutover occurred. SQLite remains the active source of truth.
- Next: perform the independent restore test against a disposable SQLite
  database with a test-only age keypair, then add deterministic idempotency and
  reconciliation checks. Real host inventory and any destination write remain
  blocked pending access and separate explicit owner approval.


## Isolated encrypted SQLite restore verification (2026-11-30)

- Added `restore_backup` to `scripts/backup_db.py` and the
  `scripts/restore_db.py` operator command. Restore requires an existing
  encrypted backup and age identity, validates the decrypted SQLite file,
  writes to a new destination using a same-directory temporary file and
  no-overwrite atomic hard-link publication, applies mode 0600, and verifies
  the published destination again. Existing destinations are rejected.
- Hardened snapshot path handling: source files must be regular non-symlinks,
  snapshot destinations must be new, and SQLite read-only URIs safely encode
  paths. The active source database is never a restore target because any
  existing destination is refused.
- Added optional explicit `AGE_IDENTITY_FILE` support to backup round-trip
  verification. The private identity remains outside Git and is never printed.
- Added CI installation of the open-source `age` utility and real integration
  tests that generate an ephemeral CI-only keypair with `age-keygen`, create
  a backup from synthetic SQLite data, restore to a separate path, verify
  integrity and record content, confirm source bytes/hash remain unchanged,
  reject attempts to overwrite either an existing restore destination or the
  active source, and reject invalid encrypted input without creating a target.
- GitHub Actions run
  [46540965021](https://github.com/koalstingkdelaney-gif/Ghostcorp/actions/runs/46540965021)
  completed successfully on commit
  `86ae8b9059af4aa5b9a05763be03c5a65df2eaf3`: **215 tests passed, 1
  non-fatal Starlette/httpx deprecation warning**; backend container build
  and persistent-data `/health` smoke test passed.
- Two intermediate CI attempts failed because the real backup integration
  test had not yet supplied the newly supported identity file to the backup
  verifier. The test now passes the generated ephemeral identity explicitly;
  the full run above is the verified result.
- The restore test is synthetic CI verification only. No production backup,
  production restore, off-host copy, live SQLite inventory, Supabase import,
  dual-write, or cutover occurred. SQLite remains the active source of truth.
- Next: add deterministic idempotency/reconciliation checks across divisions,
  agents/lifecycle, tasks and audit events. Real host inventory and any
  destination writes remain blocked pending authorized host access and
  separate explicit owner approval.


## Synthetic idempotency and reconciliation-key checks (2026-11-30)

- Extended the synthetic migration preflight with source-key uniqueness and
  completeness checks for division slugs, agent machine IDs, lifecycle machine
  IDs, task source IDs/task keys, and audit event IDs.
- The report exposes only missing-key counts, duplicate-key counts, unique-key
  counts, and READY/BLOCKED state; it does not emit the key values. Any missing
  or duplicate source identity blocks synthetic idempotency readiness.
- Existing aggregate row counts, missing-reference counts, invalid status/JSON
  counts, payload-size violations, claimed-task quarantine counts, and
  canonical synthetic checksums remain in the same manifest.
- GitHub Actions run
  [46541251312](https://github.com/koalstingkdelaney-gif/Ghostcorp/actions/runs/46541251312)
  completed successfully on commit
  `eb181ea4676cd87a033758a8cca0b07117253e16`: **216 tests passed, 1
  non-fatal Starlette/httpx deprecation warning**; backend container build and
  persistent-data `/health` smoke test passed. The workflow also installed
  `age` and ran the disposable real-key backup/restore integration tests.
- **Scope remains synthetic:** this verifies deterministic source-key rules,
  not parity against an actual Supabase destination. Destination-side
  reconciliation and idempotent import behavior remain unimplemented because
  no live import is authorized or configured.
- Next: add destination-schema contract checks and table-by-table count/checksum
  reconciliation using synthetic destination fixtures, then prepare a manual
  approval checklist. No live data migration or database switch is authorized.


## Website/VR CI cross-check (2026-11-30)

- Latest inspected website/VR main commit: `488cb79999dc44dde0452ecd82e2769e4ac284e3`.
- Main-branch VR static smoke run
  [46537786866](https://github.com/koalstingkdelaney-gif/ghostcorpnet-site/actions/runs/46537786866)
  failed because the checker still requires obsolete owner-session/private
  snapshot markers (`/auth/me`, `OWNER_SESSION_REQUIRED`, and the old
  backend agent snapshot contract), while the current public VR bridge consumes
  the sanitized public live-feed contract.
- The separate GitHub Pages build/deployment workflow
  [46537786332](https://github.com/koalstingkdelaney-gif/ghostcorpnet-site/actions/runs/46537786332)
  succeeded. This automation run made no website changes and did not trigger a
  deployment.
- Existing draft PR
  [#11](https://github.com/koalstingkdelaney-gif/ghostcorpnet-site/pull/11)
  contains the flight controls and updated smoke assertions; its recorded VR
  smoke run [46467070249](https://github.com/koalstingkdelaney-gif/ghostcorpnet-site/actions/runs/46467070249)
  passed on its branch. That PR is based on an older main commit and must be
  refreshed and reverified before it can resolve the current main check.
- No website/VR files were changed in this run. Quest 3 device testing,
  authenticated private owner operations, and production VR integration remain
  unverified.

## Synthetic destination schema and parity reconciliation (2026-12-01)

- Extended the existing scripts/migration_manifest.py with an offline
  destination-schema contract mirrored from the two checked-in Supabase SQL
  migrations. It validates required columns, types, nullability, natural-key
  constraints, partial unique indexes, foreign keys, enum values, text bounds,
  numeric ranges, RLS enablement, zero browser-role privileges/policies, and
  service_role-only server access. Unknown tables/columns and schema drift block readiness.
- Added deterministic UUIDv5 synthetic destination fixtures and
  reconcile_synthetic_destination() for divisions, agents, lifecycle,
  tasks, and audit events. It compares aggregate counts and canonical
  checksums and reports duplicate/missing keys, orphan foreign keys,
  credential hashes, and active leases without emitting row payloads.
- The manifest always keeps migration_ready=false. The normal CLI does not
  contact Supabase; destination schema validation is NOT_RUN unless an
  offline schema descriptor is explicitly supplied.
- Implemented in code; CI verified on draft PR #6. GitHub Actions run
  [46769871834](https://github.com/koalstingkdelaney-gif/Ghostcorp/actions/runs/46769871834)
  passed on 7b10e201244fe83c90bf257e09ccabfdbd58ca68: 223 tests passed,
  backend container build passed, and persistent-data /data smoke test
  passed. One non-fatal warning remains.
- Partially implemented: synthetic destination parity and schema-drift
  detection are covered. A schema descriptor from the actual Supabase
  project and a live configured-host inventory have not been verified.
- Blocked: authorized backend-host filesystem access and verified
  production Supabase server credentials are unavailable. No live schema
  introspection, source row export, destination import, dual write, database
  switch, or cutover was performed. SQLite remains the active source of truth;
  the four Supabase core tables remain empty per the last verified inspection.
- Next: obtain an authorized offline destination-schema descriptor and
  run the inventory on the configured host. Only after all offline gates pass
  should the manual owner-approval checklist be prepared. Live writes and
  cutover still require a separate explicit owner approval in chat.

## Public website identity cleanup (2026-11-30)

- Updated the existing `ghostcorpnet-site/index.html` homepage metadata to use the GhostCorpNet organization name consistently in the document title, Open Graph site name, and Schema.org organization name.
- Removed the personal LinkedIn profile URL from the public organization `sameAs` metadata.
- Removed a third-party Cloudflare Worker page-view beacon whose hostname contained a personal-name-derived slug. This also disables that specific page-view beacon; no replacement analytics endpoint was configured because no GhostCorp-branded endpoint was verified.
- GitHub accepted the website commit. The updated homepage was fetched again and verified to contain none of the removed Worker slug or personal LinkedIn URL.
- Remaining identity exposure: the GitHub repository owner URL still uses the existing personal-account login. Moving repositories to a GhostCorp organization requires an organization destination and owner-controlled transfer; no transfer or repository rename has been performed.
- This is a website identity/privacy cleanup, not completion of the full GhostCorp platform. Production backend hosting, live integrations, Quest 3 validation, and end-to-end business automation remain subject to the existing blocked/not-verified status above.



## Current verification and cross-project reconciliation (2026-11-30)

- Retrieved the latest scheduled GitHub Actions run for this backend: run [46473155258](https://github.com/koalstingkdelaney-gif/Ghostcorp/actions/runs/46473155258), commit `f4f14d1512d31c562f41e7b1236bafb836b0f236`, completed successfully on 2026-11-30. The workflow's test step, backend container build, and persistent-data `/health` smoke test all passed. This verifies the repository build and test environment, not a production host deployment.
- Reconciled the separate public VR repository `ghostcorpnet-site`: the existing `/vr/` experience includes a Three.js headquarters scene, immersive WebXR entry, controller rays, left-stick locomotion, right-stick snap turns, teleport interaction, department navigation, a local developer workbench, and a browser task-submission UI. The page also loads `vr/world-connection.js` for live-data polling.
- Updated `vr/README.md` in `ghostcorpnet-site` (commit `b571f3e65920c3932b961e03e6f1f64c9f280811`) to correct its stale "live feed offline" section and document the current snapshot/fallback behavior, task-inbox limits, private Command Center gate, and Quest 3 validation gaps.
- The checked-in `vr/live-data.json` snapshot generated at 2026-11-30 17:46 UTC reports 24,629 leads, 23 leads today, 203 of 298 ideas built, 1,190 outreach events sent, and 1,374 micro-drafts. These are publisher-supplied counters from the snapshot, not independently reconciled customer or accounting records. The same snapshot reports two orders and $0 gross verified revenue as of 2026-11-29.
- The VR Worker `/vr-task` endpoint accepts and stores bounded task submissions in KV; it does not execute them or prove that a bot replied. A private fleet consumer remains necessary.
- **Still not verified deployed:** the FastAPI business backend, private owner session bridge from VR, persistent autonomous worker fleet, production database cutover, real Quest 3 device performance, native Quest package, fiat/crypto settlement, and owner payout workflow.
- **Next implementation gates:** (1) connect the deployed owner-authenticated backend to the VR Action Center; (2) add a private, durable consumer for the Worker VR task inbox with idempotent handoff to the existing governed queue; (3) run a real Quest 3 test matrix; (4) finish the synthetic migration manifest and backup/restore checks before any separately approved data migration. Keep paid spend at $0 and retain approval gates for external actions and money movement.


## GhostCorp System Hub foundation — 2026-12-05

- Added app/system_hub.py: consent-gated installation registration, one-time random installation credentials (SHA-256 hashes stored), authenticated heartbeats, activity/offline classification, self-removal and owner revocation.
- Added API routes under /api/system-hub: public service status, opt-in registration, authenticated heartbeat and self-removal; owner-admin-only installation inventory and revocation.
- Added tests/test_system_hub.py covering consent, token hashing, heartbeat authentication, activity reporting, revocation, self-removal and input validation.
- Added the first browser System Hub PWA to the website repository: local JavaScript benchmark, browser capability checks, storage quota estimate, API latency check, opt-in device enrollment, active/idle heartbeat, offline app shell and service-worker update checks.
- The PWA service worker checks for updates on launch and every 30 minutes while open, installs the new worker, removes old caches and refreshes the controlled page. This is automatic web-app updating, not a native desktop updater.
- Current limitations: browser edition cannot inspect hardware temperatures, GPU utilization, OS processes, startup apps, drivers, fan curves or power plans. A signed native desktop companion is still planned. Device enrollment and fleet reporting require the backend to be deployed and reachable at the same origin/API route.
- Verification: source and tests are committed to feature branches and awaiting pull-request CI. Tests have not yet been run in this authoring environment. No production deployment, live installation, live device heartbeat, or automatic update has been verified.
- Security boundary: installation telemetry is opt-in and limited to installation metadata and active/idle heartbeats. Owner fleet endpoints use the existing owner-admin gate. Credentials are never returned again after enrollment; the user can remove their own record.
