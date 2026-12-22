# Status — 2026-12-21 (GHOSTMIND worker integration refinement)

## GHOSTMIND worker compatibility and lifecycle visibility

- Corrected dispatch to use the existing worker-approved `research_summary` task type and `researcher` role rather than an unsupported custom task type.
- Added the required `internal` privacy label, bounded output-token setting and constrained planning prompt expected by the existing worker/local-model gateway.
- Existing worker policy still prohibits tool execution and code execution; the local gateway is loopback-only, has no cloud fallback, and remains disabled by default.
- Restricted capture classification to `internal`, and added whitespace-only capture rejection.
- Private idea listing now reports the underlying queue status and completed worker result where available, using a synchronized task lookup.
- GHOSTMIND's shared SQLite connection now serializes concurrent capture, read, status and dispatch-state operations.
- Added tests for worker-compatible payload shape, privacy restrictions, blank input rejection and queue-state visibility.
- **Verification passed on the current backend PR revision:** GitHub Actions run 749 completed successfully, including the test job (Ruff undefined-name checks, pytest, backend container build and persistent-data smoke test), dependency audit and Meshtastic contract checks. Repository integrity run 82 also completed successfully. The exact pytest pass/skip count was not extracted from run 749 logs, so no count is claimed here. An earlier run found a test assertion using a non-exposed queue payload field; the test was corrected to inspect the persisted queue row, and later runs passed.
- No production deployment or live worker execution is claimed.
- Neural decoding, always-on microphone capture, BCI drivers, mobile/Quest UI and code-executing sandbox agents remain unimplemented.

---

# Status — 2026-12-21 (GHOSTMIND initial slice)

## GHOSTMIND thought capture and sandbox dispatch

- Added `app/ghostmind.py` with owner-authenticated endpoints under `/api/ghostmind`.
- Added explicit-consent capture for text, voice transcripts and already-decoded neural-event metadata.
- Persisted ideas in the existing GhostCorp SQLite database; no separate replacement service or database was introduced.
- Added lightweight intent classification and dispatch into the existing division-scoped `AgentRuntime` queue.
- Dispatch payloads carry sandbox-only intent and approval requirements. This flag is not a host/container isolation boundary.
- Added `tests/test_ghostmind.py` and `docs/GHOSTMIND.md`.
- Work is isolated in draft PR #92: https://github.com/koalstingkdelaney-gif/Ghostcorp/pull/92
- **Tests and CI have not yet been verified.** No deployment, model execution, live worker, mobile capture UI, microphone listener, EEG integration, or Quest integration is claimed.
- Arbitrary thought decoding is not available. Neural events are metadata supplied by a future separately tested BCI adapter; raw EEG is not stored by this API.
- Next gates: verify CI, add owner-facing web/mobile capture, enforce the existing sandbox in the worker, connect the local-only model gateway with explicit approval, and evaluate EEG hardware/SDKs.

---

# Status — 2026-12-21 (Muse connector update)

## Muse custom connector bridge

- Merged PR #89 to `main` as commit `eceef4c14851fa3df7e2c1b046b8dde350310800`.
- Added `app/muse_connector.py` and registered its routes in the existing FastAPI application.
- Added a dedicated `X-Muse-Connector-Key` server-side credential, separate from owner and machine credentials.
- Added a private OpenAPI schema at `/api/muse/openapi.json`, authenticated status and division reads, and a bounded internal research queue endpoint.
- Research queue writes remain disabled unless `MUSE_CONNECTOR_WRITE_ENABLED=1`; even when enabled, prompts are limited to existing provisioned divisions, researcher/analyst roles, no external tools, no external contact, and no spending.
- Added `tests/test_muse_connector.py` and `docs/MUSE-CONNECTOR.md`.
- The PR CI run passed the full Python test suite, Ruff undefined-name check, dependency audit, container build and persistent-volume container smoke test. Post-merge CI is running separately.
- **Not deployed or connected to Muse yet.** The connected Render workspace has no service linked to this GhostCorp repository. No production backend URL, persistent runtime storage, Muse connector secret, or Muse-side custom connector has been verified or configured.
- Do not enable task writes or describe the bridge as live until deployment, secret configuration, Muse schema import, and end-to-end checks pass.

---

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



## System Hub concurrency and revocation hardening — 2026-12-07

- Updated `app/system_hub.py` to serialize writes with a per-instance re-entrant lock and SQLite `BEGIN IMMEDIATE` transactions. SQLite now serializes competing writers across separate connections/processes; the lock protects the shared connection within one process.
- Registration, heartbeat, owner revocation, and self-removal now commit or roll back as atomic write units. Heartbeat authorization and update occur inside the same write transaction, and the update also requires `revoked_at IS NULL`.
- Added tests for a heartbeat/revocation race across two independent SQLite connections and for rollback/recovery after an injected SQLite write failure.
- Code commit: `ba622bb07e1850a2cc24fc9b31e9153002bca038`; final test commit: `bfa0e9b807a14c865e43307819fcc40c03fac0f6`.
- **CI NOT YET REPORTED** for the new head at the time this entry was written. Do not treat these new tests as passing until the exact PR head has a successful workflow.
- Scope remains registry bookkeeping only. No production backend, device enrollment, native companion, model inference, or automatic updater is verified.
- No live device records, customer data, secrets, or external compute were accessed.


## System Hub concurrency regression coverage — 2026-12-08

- Rechecked the System Hub transaction/locking implementation already present on the governed-inventory feature branch. The default branch does not yet contain that implementation; it remains part of PR #21.
- Added a synthetic regression test using two independent SQLite connections and concurrent registration calls. It asserts both installations persist and are visible from either connection.
- The existing branch tests also cover concurrent heartbeat/revocation ordering and rollback after a simulated failed write.
- New test commit: `204392459c6b576ad535c0269eed509cf6687f3d`.
- **Verification pending:** no workflow run or status check was returned for this exact commit at the time of this update. The prior successful workflow run 47943735226 applies to the preceding PR head, not this new test commit.
- No live installations, device telemetry, production deployment, or customer/device contents were accessed.


## System Hub credential lifecycle hardening — 2026-12-10

- Added a 90-day installation credential lifetime to the existing System Hub registry on the PR #21 feature branch.
- Added a backwards-compatible SQLite schema extension for credential creation, expiry and last-rotation timestamps. Existing rows receive an expiry based on their original enrollment timestamp.
- Added an owner-admin-gated credential rotation endpoint. A successful rotation returns the replacement token once, invalidates the previous token, and records the rotation in the existing owner event log. Revoked installations cannot be rotated.
- Added tests for replacement-token behavior, expiry rejection/recovery, and refusal to rotate revoked installations.
- **Status: IMPLEMENTED ON FEATURE BRANCH; CI VERIFIED.** GitHub Actions run [48540427379](https://github.com/koalstingkdelaney-gif/Ghostcorp/actions/runs/48540427379) passed the full Python test suite (including the legacy-schema migration regression), Ruff undefined-name checks, backend container build, persistent-data smoke test, dependency audit, and mocked Meshtastic contract. This is not merged to main or production-deployed. The existing System Hub owner/account association, complete immutable lifecycle audit history, signed release manifests, staged update/rollback verification, and deployed end-to-end installation flow remain open gates.
- Keep the P0 order: (1) finish installation security, (2) finish Jarvis mission-to-execution pipeline and sandbox, (3) establish persistent backend/worker hosting and owner routing, then expand agent count.


## System Hub credential audit trail (2026-12-10)

- Added a dedicated SQLite credential-lifecycle event table for installation registration, credential rotation, owner revocation, and self-removal. Events contain installation identifiers and bounded non-secret details only; raw installation tokens are never recorded.
- Added database triggers that reject updates and deletes to the event table, plus an owner-admin-only, bounded audit-history API at `GET /api/system-hub/credential-events`.
- Applied `Cache-Control: no-store, private`, `Pragma: no-cache`, and `Vary: Cookie` to System Hub API responses.
- Added regression tests for event ordering, secret exclusion, append-only enforcement, and preserving self-removal history.
- **Status: IMPLEMENTED ON FEATURE BRANCH; CI VERIFIED.** GitHub Actions run [48542005693](https://github.com/koalstingkdelaney-gif/Ghostcorp/actions/runs/48542005693) passed Ruff, the full Python test suite, backend container build, persistent-data smoke test, dependency advisory audit, and mocked Meshtastic contract. This is not merged or deployed. SQLite triggers provide an application-level append-only guard, not protection against a database administrator or host operator who can alter the database schema. Production-grade tamper evidence, actor attribution, retention policy, and off-host audit export remain future gates.


## Commerce foundation and ledger hardening (2026-12-21)

- Merged PR #82: fail-closed provider capability contracts, order state machine, and sales-channel listing contract. Provider operations default to disabled; this is interface code, not a connected processor or listing channel.
- Merged PR #85: the simulation ledger now treats identical event retries as duplicates but rejects reuse of an event ID with conflicting payment, division, event type, amount, currency, or details.
- Merged PR #84: generic timestamped HMAC-SHA256 verification, verified webhook inbox with duplicate/payload-conflict rejection, and a balanced USD double-entry ledger with source-reference idempotency.
- Verification: GitHub Actions run 50740269161 on merge commit 38b913917329b548d16f74a5082e20de733ceffb completed successfully. The test, dependency-audit, and Meshtastic-contract jobs all passed. PR-specific runs for #82, #84, and #85 also completed successfully.
- Integration status: the new provider contract, order state machine, webhook inbox, and double-entry ledger are not yet wired into the existing Gumroad Ping handler or a live checkout provider. Gumroad remains the existing read-only sale verifier; its raw amount unit is intentionally not converted or summed.
- Runtime status: no production deployment, live provider credentials, real checkout, automatic fulfillment, refund execution, payout, Cash App transfer, or always-on worker has been verified. CI passing proves the tested code path, not production operation.
- Next engineering gate: define an explicit product-permalink-to-internal-product mapping and a verified amount/currency contract, then build a reconciliation service with atomic failure handling before connecting the existing Gumroad sale verifier to the new order and ledger records.


# Status — 2026-12-22 (Skiv media vault adapter)

## Skiv (formerly Muse.ai) owner-library integration

- Added a separate read-only adapter under `/api/skiv`; the existing `/api/muse` custom-connector bridge is unchanged.
- Owner-authenticated endpoints expose video metadata, collection summaries, and owned-library search results with timestamps.
- Skiv credentials are read only from the backend environment variable `SKIV_API_KEY`; no key is accepted from or returned to browser code.
- No upload, edit, delete, share, visibility change, publishing, or automatic GHOSTMIND ingestion is enabled.
- Added unit tests for unconfigured state, invalid credentials, metadata minimization, collection summaries, search timestamp parsing, and query validation.
- **Verification passed:** backend PR workflow run 844 completed with 487 tests passed, 2 skipped, and 1 warning; Ruff checks passed; backend container build and persistent-data smoke test passed; dependency audit and Meshtastic contract passed. Repository integrity run 124 also passed. The verified revision includes read-only video/collection/search access, on-demand transcript viewing, safe video-page links, and no-store headers on private Skiv responses. These checks validate the code revision, not a production deployment or live Skiv account connection.
- **Not deployed or connected:** `SKIV_API_KEY` has not been configured in a deployment secret manager. The website panel cannot display the user's actual library until the backend is deployed and the key is configured.
- Next gate: verify CI, configure the key privately, then test read-only access against the owner's own library. A later phase may add owner-selected transcript ingestion with provenance and retention controls.
