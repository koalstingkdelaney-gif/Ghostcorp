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
