# GhostCorp: 30 Pillar Integrations

**Status:** architecture and implementation backlog. This document adds 30 concrete integration targets to the six GhostCorp pillars. A listed integration is **planned**, not connected, tested, deployed, or authorized unless a later status entry supplies evidence.

## Integration contract

Every integration must be implemented as a bounded adapter behind the GhostCorp backend or an explicitly local browser capability. Each adapter must declare:

- stable integration ID, pillar, owner, purpose, provider and supported operations;
- execution mode: `local`, `read_only`, `owner_approved_write`, or `simulation_only`;
- data classification, scopes, input/output schema and retention policy;
- authentication method and secret source (environment/secret manager only; never browser code or Git);
- timeout, rate limit, payload limit, retry/idempotency behavior and spend ceiling;
- audit event for every consequential operation;
- health/readiness state and a truthful UI state: `planned`, `needs_configuration`, `ready`, `degraded`, `offline`, `paused`, or `blocked`;
- unit, integration, permission-boundary and failure-mode tests.

The VR client is a control surface, not a trust boundary. Private operations must be authorized server-side. Public visitors must never receive private business data, credentials, agent memories, financial records or owner controls. No adapter may bypass provider terms, consent, identity verification, payment authorization or device-owner permission.

## Pillar 1 — World and environment

| ID | Integration | Concrete capability | Initial mode | Acceptance evidence |
|---|---|---|---|---|
| WORLD-01 | World map | District, building, portal and route registry shared by VR navigation and backend metadata | local | Stable IDs resolve to valid world locations; broken links are tested |
| WORLD-02 | Weather | Display current conditions and forecast from a configured weather provider | read_only | Provider attribution, timestamp, units and stale/offline state are visible |
| WORLD-03 | Time and sky | Synchronize local time, sunrise/sunset and day/night lighting | local + read_only | Time-zone handling and deterministic day/night transitions pass tests |
| WORLD-04 | Geospatial data | Optional maps/geocoding for owner-approved locations | read_only | Location precision is minimized; no exact owner location is exposed publicly |
| WORLD-05 | 3D asset pipeline | Import reviewed models, materials and animations from Customuse or compatible exporters | local | Format, polygon, texture, license and Quest performance checks pass |

## Pillar 2 — Physical interaction

| ID | Integration | Concrete capability | Initial mode | Acceptance evidence |
|---|---|---|---|---|
| PHYS-01 | Flight controller | First-class walk/hover/fly controls, collision, landing and vehicle state | local | Quest controller and desktop tests cover acceleration, braking, ascent, descent and landing |
| PHYS-02 | Authorized device bridge | Discover and control explicitly paired devices through supported APIs | owner_approved_write | Pairing, revocation, per-device scopes and action audit are verified |
| PHYS-03 | Home automation | Read status and optionally control compatible lights/switches | read_only, then owner_approved_write | Read-only works first; each write requires explicit device and action permission |
| PHYS-04 | Voice command | Speech-to-text command input routed through Jarvis intent validation | local | Push-to-talk, transcript review, confirmation for consequential actions and no hidden recording |
| PHYS-05 | Notification bridge | Deliver real task, deployment, security and service alerts into VR | read_only | Deduplication, delivery status, mute controls and privacy filtering pass |

## Pillar 3 — Internet and infrastructure

| ID | Integration | Concrete capability | Initial mode | Acceptance evidence |
|---|---|---|---|---|
| INFRA-01 | GitHub | Read repository status and create reviewed issues/branches/commits through authorized GitHub access | read_only, then owner_approved_write | Repository allowlist, least-privilege scopes and commit audit are verified |
| INFRA-02 | Cloudflare | Inspect DNS, zones and service configuration; apply only explicitly approved changes | read_only, then owner_approved_write | Zone allowlist, change preview, confirmation and rollback plan pass |
| INFRA-03 | Hosting monitor | Query configured host health, deployment state, uptime and latency | read_only | Measurements include source and observation time; no invented uptime |
| INFRA-04 | Database and backup | Connect approved database storage, backup snapshots and restore verification | owner_approved_write | Encryption, retention, restore drill and access isolation pass |
| INFRA-05 | Network observability | Aggregate authorized service/network health and security events | read_only | Redaction, source provenance, alert thresholds and access boundaries pass |

## Pillar 4 — Jarvis and AI workforce

| ID | Integration | Concrete capability | Initial mode | Acceptance evidence |
|---|---|---|---|---|
| AI-01 | Agent registry | Register agent identity, role, allowed tools, workspace and lifecycle state | owner_approved_write | Disabled-by-default provisioning, scoped tokens and revocation tests pass |
| AI-02 | Task orchestration | Assign, lease, retry and complete durable tasks with idempotency | owner_approved_write | Duplicate, expired-lease, retry-exhaustion and division-isolation tests pass |
| AI-03 | Model gateway | Route tasks to compatible local/open models with license and resource checks | local | No silent paid/cloud fallback; real inference self-test required for ready status |
| AI-04 | Knowledge retrieval | Index approved project docs and retrieve source-linked passages | local | Source citations, deletion propagation and private/public index separation pass |
| AI-05 | Quality assurance | Run tests, inspect artifacts, dependency checks and code review workflows | owner_approved_write | Sandboxed execution, artifact quarantine and signed evidence are required |

## Pillar 5 — Business and revenue

| ID | Integration | Concrete capability | Initial mode | Acceptance evidence |
|---|---|---|---|---|
| BIZ-01 | Storefront | Sync approved products, prices and listing state from the selected commerce provider | read_only | Provider is configured; product and price provenance is displayed |
| BIZ-02 | Payment processor | Create/verify provider-hosted checkout and reconcile signed payment events | owner_approved_write | Test-mode checkout, webhook signature, idempotency and refund tests pass |
| BIZ-03 | Treasury and ledger | Reconcile provider balances and record append-only financial events | read_only initially | Ledger reconciles to provider statements; no simulated balance shown as real money |
| BIZ-04 | Customer relationship management | Manage consent-based customer/account records and support history | owner_approved_write | Data minimization, consent, export/deletion and role tests pass |
| BIZ-05 | Business analytics | Calculate sales, costs, conversion and retention from verified source records | read_only | Metric definitions, date windows and source reconciliation are documented |

## Pillar 6 — Simulation, security and expansion

| ID | Integration | Concrete capability | Initial mode | Acceptance evidence |
|---|---|---|---|---|
| SIM-01 | Digital twin registry | Model authorized services/devices with live-vs-simulated state labels | simulation_only initially | Simulated telemetry cannot be mistaken for live telemetry |
| SIM-02 | Agent sandbox | Run reviewed workloads in isolated, resource-bounded environments | simulation_only | Network/filesystem isolation, quotas, timeouts and artifact quarantine pass |
| SIM-03 | Security operations | Ingest authorized findings, access events and incident playbooks | read_only | Severity, provenance, redaction and incident audit are verified |
| SIM-04 | Federated node network | Enroll independently operated nodes only after explicit contributor consent | owner_approved_write | Signed enrollment, scoped capabilities, revocation and resource caps pass |
| SIM-05 | Disaster recovery | Coordinate encrypted backups, restore drills and documented failover | owner_approved_write | Restore evidence, RPO/RTO measurements and off-host backup checks pass |

## Delivery order

1. **Foundation:** WORLD-01, WORLD-03, PHYS-01, INFRA-01 read-only, INFRA-03, AI-01, AI-02 and SIM-03 read-only.
2. **Secure operations:** INFRA-04, AI-04, AI-05, SIM-02 and SIM-05.
3. **Real-world interaction:** WORLD-02, WORLD-04, PHYS-02 through PHYS-05 and SIM-01.
4. **Business connections:** BIZ-01 through BIZ-05, beginning in provider test mode and read-only reconciliation.
5. **Federation and scale:** INFRA-02, INFRA-05, AI-03 and SIM-04, subject to provider access, contributor consent and verified resource limits.

## Current implementation boundary

This addition is a design and backlog artifact only. It does not itself create provider accounts, obtain credentials, connect services, deploy workers, control physical devices, move money, or make the VR world operational. Existing GhostCorp modules may already cover parts of these areas; implementation must reuse and extend them rather than create duplicate systems. Before coding each adapter, inspect its current module, tests, status entry and deployment prerequisites. Mark it operational only after live end-to-end evidence exists.


## External technology adoption queue — 2026-12-05

This queue adds specific external projects to the existing GhostCorp architecture. It is an evaluation and integration plan, not a claim that these dependencies are installed or deployed. Preserve the current FastAPI service, SQLite/Supabase adapters, task runtime, model gateway, agent-world API, website and VR routes. Integrate behind existing contracts; do not create a parallel platform.

| ID | Candidate | Existing GhostCorp seam | Decision / first safe step | Promotion gate |
|---|---|---|---|---|
| GOV-06 | Open Policy Agent (OPA) | `app/governor.py`, `app/workload_governance.py`, `app/owner_auth.py` | Prototype a policy adapter for centralized allow/deny decisions; keep current local guards fail-closed until parity tests pass | Policy tests cover owner/public/agent roles, divisions, data classes, spend cap, approvals, pause state and denial-by-default |
| OBS-06 | OpenTelemetry | FastAPI middleware, `app/agent_runtime.py`, `app/worker.py`, model gateway and deployment health | Add request/task trace IDs and privacy-filtered metrics/log correlation; never export prompts, secrets, tokens or customer payloads by default | Trace continuity across API -> queue -> worker; redaction tests; overhead and retention limits documented |
| EXEC-06 | OpenSandbox | `app/sandbox.py`, `app/agent_workspaces.py`, artifact quarantine | Compare its isolation model with the existing sandbox and run a disposable synthetic-code proof of concept; do not grant host, repository-secret or customer-data access | Non-root execution, network egress policy, CPU/RAM/time/disk limits, filesystem isolation, artifact quarantine and escape tests |
| WORLD-06 | Meta Immersive Web SDK | Existing `vr/index.html`, `vr/world-connection.js`, `vr/world-addresses.js` | Build a separate compatibility spike against a copy/isolated route; preserve the current Quest-accessible world until input, rendering and bundle compatibility are proven | Quest 3 browser test, desktop fallback, controller mapping, reconnect, performance budget, accessibility and rollback |
| AI-06 | LangGraph | `app/agent_runtime.py`, `app/agent_lifecycle.py`, `app/model_gateway.py` | Evaluate for stateful reasoning subflows only; existing queue remains the durable job authority | Checkpoint/recovery, deterministic approval pauses, tool allowlists, model-provider neutrality and no duplicate scheduler |
| AI-07 | Microsoft Agent Framework | Same agent-runtime seam | Compare against LangGraph using the same task scenarios; select at most one orchestration layer for a given workflow | Published benchmark and maintenance decision; no competing agent runtimes in production without a documented boundary |
| MEM-06 | pgvector (first) / Qdrant (conditional) | `app/store.py`, `app/supabase_store.py`, knowledge retrieval adapter | Prototype pgvector where PostgreSQL/Supabase is already available; consider Qdrant only if measured retrieval scale or isolation needs justify another service | Tenant/division isolation, source provenance, retention/deletion propagation, backup/restore, retrieval quality and hosting cost tests |

### Integration rules

1. **One source of truth:** structured operational records remain in the existing authoritative store. Vector indexes and graph projections are rebuildable derived data, not the only copy of a memory or financial record.
2. **No framework pile-up:** LangGraph and Microsoft Agent Framework are alternatives to benchmark, not a mandate to install both. Existing task leases, idempotency, retry and dead-letter behavior remain authoritative unless a measured migration is approved.
3. **No trust by branding:** third-party agent output, model output, imported code, remote memory and public feeds are untrusted inputs. They cannot modify policy, grant permissions or execute themselves.
4. **Fail closed, degrade gracefully:** security and authorization dependencies fail closed. Optional telemetry, model discovery and VR enhancements may degrade without taking down the core API.
5. **Free-first, not free-fiction:** record license, hosting requirements, compute, storage, egress, maintenance and identity requirements. Paid usage stays disabled unless the owner explicitly authorizes a specific cost.
6. **Evidence before status changes:** every candidate starts as `planned`; only passing tests move it to `verified`. A GitHub commit does not mean deployed, and a local prototype does not mean Quest-tested.

### Recommended sequence

1. OpenTelemetry instrumentation and redaction tests (visibility before adding more moving parts).
2. OPA policy parity prototype (centralize policy only after matching existing guards).
3. OpenSandbox isolation proof (strengthen the existing sandbox boundary).
4. Meta Immersive Web SDK compatibility spike (separate route; no replacement of current VR).
5. LangGraph versus Microsoft Agent Framework benchmark (choose one only if it adds value beyond the current queue).
6. pgvector prototype against the current data model; Qdrant remains conditional.

