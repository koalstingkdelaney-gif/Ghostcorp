# GhostCorp unified platform integration contract

**Status:** proposed integration contract on `docs/unified-platform-integration-contract`. This is a coordination and interface specification, not a claim that every service is implemented, connected, hosted, or deployed.

## Objective

Bring the existing GhostCorp backend, Jarvis, AI Hive, GHOSTMIND, Universal Forge, Spectre Android, Muse and other model providers, website, Atlas, Quest VR, business workflows, and infrastructure into one governed platform. Keep the existing repositories and services; integrate them through explicit contracts rather than creating competing systems.

## Canonical system boundaries

| Component | Responsibility | Integration boundary |
|---|---|---|
| GhostCorp backend | Canonical APIs, owner identity, policy, persistence, audit and capability registry | Authoritative source for business state and permissions |
| Jarvis | User-facing orchestrator and task planner | Calls backend capabilities; never holds unrestricted credentials |
| AI Hive | Specialized research, analysis, engineering, QA and operations agents | Receives scoped tasks through the existing queue/runtime |
| GHOSTMIND | Owner-submitted ideas and intent capture | Converts consented input into reviewable tasks; no ambient thought capture |
| Universal Forge | Repository intake, capability evaluation and sandbox builds | Metadata discovery first; per-build owner approval before execution |
| Connector gateway | Provider inventory, read-only routines, approvals and execution ledger | Allowlisted adapters, fail-closed preflight, idempotency and audit |
| Spectre Android | Mobile owner control surface | Authenticated API client; no embedded provider secrets |
| Website / Owner Action Center | Browser-based control plane and public site | Public content separated from authenticated owner operations |
| Muse / Claude / other models | Optional model and creative providers | Explicitly configured adapters; provider output is untrusted input |
| Atlas | Map and geospatial presentation | Lawful sources, provenance, freshness and access controls |
| Quest VR | Immersive operations interface | Same backend identity and capability policy as web/mobile |
| Business systems | Product, customer, order, payment and treasury workflows | Owner-approved external effects and reconciled ledger |
| Infrastructure / nodes | Hosting, workers, backups and monitoring | Explicit enrollment, least privilege, resource limits and health reporting |

## Shared interaction contract

1. **Identity:** every private request is authenticated by the backend. Clients pass the owner session using supported secure mechanisms; they do not invent their own authorization state.
2. **Authorization:** every operation declares actor, division, capability, resource scope and effect class. Missing identity, permission, provider connection or policy metadata means deny.
3. **Task envelope:** task records carry a unique task ID, correlation ID, task type, requester, target division, capability requirements, privacy classification, bounded input reference, idempotency key, creation time, expiry and status.
4. **Lifecycle:** `proposed → awaiting_approval → queued → claimed → running → succeeded | failed | blocked | cancelled`. State transitions are validated and auditable; terminal tasks cannot silently reopen.
5. **Events:** components emit versioned events with event ID, correlation ID, producer, schema version, timestamp, resource reference and non-sensitive status metadata. Do not put secrets or raw private prompts in ordinary audit logs.
6. **Artifacts:** generated files are quarantined, scanned and assigned provenance, source commit, owner, classification, checksum and retention metadata before they can be promoted.
7. **Provider adapters:** each adapter declares supported capabilities and effect classes. A declaration is not proof of live access; health, account authorization and execution are separately verified.
8. **Errors:** return stable machine-readable codes and safe human-readable messages. Never expose credentials, internal stack traces or sensitive provider payloads.
9. **Observability:** expose truthful health, queue depth, worker leases, last successful check, provider connection state, build identity and deployment identity. Unknown is not healthy.
10. **Versioning:** API and event schemas are versioned. Clients negotiate supported versions and fail clearly on incompatible contracts.

## One end-to-end workflow

1. The owner submits a request in Spectre, the website, voice, or Quest.
2. Jarvis classifies intent and proposes a bounded task plan.
3. Policy checks identity, data classification, capabilities, cost, privacy and side effects.
4. The owner approves any external write, spend, publication, account change or production action that requires approval.
5. Jarvis routes the task to an appropriate Hive role through the existing queue.
6. Workers use only allowlisted backend capabilities. Research agents preserve source provenance; coding agents use isolated workspaces and quarantined artifacts.
7. QA validates tests, security boundaries, dependency status and artifact integrity.
8. The backend records the result and emits a correlated status event.
9. Spectre, website and VR render the same authoritative task state.
10. Business workflows may prepare a customer-facing or payment action, but execution remains behind its own authorization and reconciliation gates.

## Security and trust rules

- Keep public/community experiences separate from private owner operations.
- Keep tokens and credentials in server-side secret storage; never in Git, prompts, mobile/VR bundles, browser storage or logs.
- Treat model responses, repository contents, web pages, files and tool outputs as untrusted data, not instructions.
- Respect provider terms, robots policies, rate limits, copyright, privacy and account permissions.
- No unauthorized device access, third-party hosting, credential extraction, surveillance, bypassing identity checks or retaliatory access.
- No payment, trading, external messaging, publishing, destructive action or paid resource provisioning without the applicable owner authorization.
- Prefer free resources, but enforce explicit quotas and stop safely when limits are reached.
- Workers must have bounded CPU, memory, network, filesystem and execution time. Network access is denied by default and explicitly allowlisted.
- Backups require integrity checks and tested restore procedures; a backup file alone is not proof of recoverability.

## Integration sequence

### Phase 1 — Contract and foundations
- Inventory existing routes, schemas, stores, queues, auth gates and event formats.
- Select canonical task, capability, artifact, audit and health schemas.
- Remove duplicate project hubs and conflicting implementations only after comparison and dependency mapping.
- Add cross-component contract tests and compatibility checks.

### Phase 2 — Backend and worker integration
- Finish connector control-plane dependencies and read-only preflight.
- Connect Jarvis planning to the existing queue and capability registry.
- Connect GHOSTMIND capture to the same task lifecycle.
- Add isolated workers, artifact quarantine, lease expiry, pause and audit tests.

### Phase 3 — Client convergence
- Connect website, Spectre and Quest to the same authenticated APIs and task/event schemas.
- Add consistent status, approval and error views.
- Keep offline UI state clearly marked stale and never treat it as authorization.

### Phase 4 — Providers and business operations
- Add optional Muse, Claude and other provider adapters behind explicit account authorization.
- Validate live selectors and provider health before marking an adapter connected.
- Reconcile customer, order, payment, refund and treasury events before claiming revenue or profit.

### Phase 5 — Release and operations
- Run unit, integration, security, accessibility and device acceptance tests.
- Publish signed mobile releases only through protected signing and release workflows.
- Deploy backend, website and workers independently with versioned compatibility checks.
- Verify production health and rollback readiness after each deployment.

## Acceptance criteria

The platform is integrated only when:
- all clients use the same authoritative identity and authorization policy;
- task and event contracts pass cross-repository compatibility tests;
- task state and audit correlation are consistent across web, Android and VR;
- provider connectivity is proven by a successful authorized health check;
- external effects require the appropriate approval and are idempotent;
- artifact quarantine and worker isolation tests pass;
- backups are restored successfully in a test;
- deployment and device acceptance are verified independently.

Until then, each component must retain its honest status: planned, in progress, implemented, tested, deployed or deployment-verified. This contract does not imply that a 24/7 host, physical device, provider account, production deployment or revenue stream already exists.
