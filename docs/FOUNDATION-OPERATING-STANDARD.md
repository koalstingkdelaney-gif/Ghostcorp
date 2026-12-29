# GhostCorp foundation operating standard

**Document class:** normative engineering and operations standard  
**Version:** 1.0  
**Status:** proposed for review  
**Applies to:** backend, Jarvis, AI Hive, Spectre, website, Quest/VR, connector gateway, business systems, data stores, model providers and contributor nodes.

This standard turns the existing foundation architecture into an enforceable operating model. It does not claim that planned controls are implemented, deployed or continuously monitored. Each service must publish evidence for the controls it actually satisfies.

## 1. Design principles

1. **One platform, many bounded services.** Services may deploy independently, but must share versioned identity, authorization, task, event, artifact and observability contracts.
2. **Secure by default.** Missing configuration, unknown identity, expired authorization, invalid signatures, unavailable policy checks and uncertain state must deny or safely defer the operation.
3. **Free-first, never hidden-spend.** The default paid-spend ceiling is $0. Quota exhaustion pauses eligible work; it never silently selects a paid fallback.
4. **Human authority remains explicit.** Identity verification, legal acceptance, payment authorization, external publication, sensitive communications, payout changes and irreversible production actions require the applicable human or provider authorization.
5. **Evidence beats ambition.** A feature is not operational because a document, UI tile, API route or agent profile exists.
6. **Least privilege everywhere.** Every principal receives only the minimum resource, action, data and duration needed for one purpose.
7. **Failure is a first-class state.** Every workflow defines timeout, retry, cancellation, partial failure, recovery and escalation behavior before production activation.

## 2. Canonical platform contracts

All cross-service integrations must use versioned contracts. Do not create a parallel identity or task model inside a client.

### 2.1 Identity and authorization

A principal is one of: verified owner, service identity, machine agent, contributor node, customer, or anonymous visitor. Authentication proves identity; authorization separately decides whether that principal may perform an action.

Every authorization decision must consider:
- principal ID and credential/session state;
- tenant, division and resource ownership;
- requested action and capability;
- data classification;
- policy version and current pause state;
- approval reference, if required;
- credential expiry and revocation state.

Tokens must be scoped, short-lived where practical, revocable, stored as hashes when they are bearer machine credentials, and excluded from logs and client bundles. Never use a user-supplied display name as proof of identity. Browser mutations require same-origin protections and CSRF controls.

### 2.2 Task lifecycle

Every durable task has a stable ID, idempotency key, owner, division, capability/version, bounded input reference, data classification, requested permissions, resource profile, deadline, retry policy and audit correlation ID.

Canonical states:
- `requested` — accepted for policy evaluation, not yet authorized;
- `queued` — authorized and waiting;
- `leased` — assigned to a worker with an expiring lease;
- `running` — execution has started;
- `succeeded` — validated result committed;
- `failed` — terminal failure after policy-defined handling;
- `cancelled` — stopped before successful completion;
- `dead_letter` — retry budget exhausted and awaiting review.

State transitions must be explicit and monotonic except for documented recovery transitions. Lease completion requires the current lease token and worker identity. A stale worker cannot overwrite a newer attempt. Retries must be bounded, idempotent and safe for the operation class. A task result is not trusted until schema, size, provenance and policy validation pass.

### 2.3 Event envelope

Cross-service events must carry:
- `event_id`, `event_type`, `schema_version`, `occurred_at`;
- `producer_id`, `tenant_id`/division where applicable;
- `correlation_id`, `causation_id`, and idempotency key where relevant;
- data classification and retention class;
- payload reference plus content hash for large artifacts.

Events are append-only facts, not mutable status snapshots. Consumers must tolerate duplicate delivery and preserve source timestamps. Never put credentials, full payment data, secrets or unnecessary personal data in events.

### 2.4 Capability manifest

Every capability must publish a machine-readable manifest containing:
- stable ID, semantic version, owner and responsible department;
- purpose, supported operations and explicit exclusions;
- input/output schemas and maximum payload sizes;
- permission class, data classifications and required approvals;
- execution location, resource profile and network policy;
- timeout, retry, idempotency and cancellation semantics;
- dependencies, health signals and degraded behavior;
- tests, threat model, evidence links and lifecycle state.

A capability is not callable merely because it appears in a catalogue. The runtime must verify that its manifest is approved, current and compatible with the active policy.

## 3. Trust, data and artifact boundaries

Use a documented classification for public, internal, confidential, restricted and secret data. Classification follows data through prompts, model providers, logs, caches, vector indexes, exports, backups and artifacts.

- Secrets never enter prompts, public indexes, source control, browser storage or diagnostic output.
- Customer data is isolated by tenant and purpose; synthetic fixtures are used in tests.
- Model providers receive only the minimum permitted data and only after provider, retention and jurisdiction review.
- Memory stores preserve provenance, source timestamp, confidence, access scope, retention and deletion lineage.
- Vector search is a derived index. It cannot replace the source-of-truth record or override access control.
- Deletion requests must cover primary records, derived indexes, caches and scheduled backup expiry, with an auditable completion state.
- Untrusted artifacts remain quarantined, non-executable and non-public until independent checks and an authorized decision permit the next stage.
- A malware scan is one signal, not proof of safety. Unknown scanner state, timeout or malformed output must fail closed.

## 4. AI and agent governance

Every agent is a bounded service principal, not an owner. Its role description does not grant permissions.

Required controls:
- allowlisted tools and operations per role;
- policy checks before every external side effect;
- per-task, per-agent and per-division CPU, memory, time, storage, network and spend ceilings;
- independent validation for consequential outputs;
- prompt-injection and untrusted-content handling;
- immutable action and approval records;
- stop, revoke and global-pause propagation;
- evaluation suites for task quality, refusal correctness, data leakage, tool misuse, latency and cost.

Agent-to-agent messages are untrusted inputs. An agent cannot grant another agent permissions, approve its own work, alter its own limits or waive owner controls. Model-generated code must pass the same quarantine, review and sandbox path as other untrusted code.

## 5. Security engineering baseline

Each service must maintain:
- threat model and data-flow diagram;
- dependency inventory and pinned production dependencies;
- software bill of materials for releasable artifacts;
- secret scanning, static checks, dependency vulnerability checks and tests in CI;
- authentication, authorization, input validation, rate and payload limits;
- SSRF-safe egress policy and redirect/DNS protections;
- encryption in transit and at rest, with documented key rotation;
- structured, redacted security logs and audit events;
- vulnerability intake, severity triage, patch deadlines and disclosure path;
- incident response, credential revocation and recovery procedures.

Production deployment is blocked by unresolved critical/high findings unless a documented, time-limited exception is approved by the owner with compensating controls. Exceptions never override law, provider terms or third-party consent.

## 6. Reliability and continuity

Every production service declares an owner, criticality tier, availability target, recovery time objective (RTO), recovery point objective (RPO), dependencies, capacity envelope and support path. Targets are planning values until measured by independent monitoring.

Minimum practices:
- readiness is distinct from liveness; readiness includes required dependencies;
- health endpoints disclose no secrets or sensitive topology;
- backups are encrypted, access-controlled and restore-tested;
- database migrations are additive, reversible where feasible, and tested against realistic upgrade paths;
- queues expose age, depth, lease expiry, retry and dead-letter metrics;
- deployments support staged rollout, rollback and compatibility checks;
- degraded modes are explicit and never fabricate live data;
- external provider failure cannot silently trigger paid fallback or weaker security;
- disaster recovery is demonstrated with timed restore exercises, not inferred from backup creation.

## 7. Observability and operational truth

Each request/task carries a correlation ID across API, queue, worker, provider adapter, storage and audit trail. Logs are structured and redacted. Metrics must include service health, request latency/error rate, queue age/depth, worker saturation, task outcomes, provider failures, quota consumption, cost and security events.

Every public or owner-facing status must distinguish:
- **PLANNED** — documented, not implemented;
- **IMPLEMENTED** — code exists, not necessarily tested;
- **TESTED** — named tests passed at a recorded commit;
- **CONFIGURED** — required settings and credentials are present;
- **DEPLOYED** — a specific artifact is running at a known target;
- **LIVE-VERIFIED** — an end-to-end check succeeded against the deployed service;
- **MONITORED** — ongoing independent health and alerting are active;
- **BLOCKED** — a named dependency or approval prevents progress;
- **RETIRED** — intentionally disabled or superseded.

Evidence must include commit SHA, test/workflow run, environment and timestamp. A passing unit test does not prove deployment; a successful deployment does not prove end-to-end functionality; a heartbeat does not prove useful work. Stale evidence expires according to the service's risk and change rate.

## 8. Change and release governance

Changes should be small, reviewable and tied to a capability or risk. Each pull request must state:
1. problem and user/business outcome;
2. exact scope and non-goals;
3. architecture and data impact;
4. security/privacy and abuse analysis;
5. migration and rollback behavior;
6. tests run and exact results;
7. deployment/configuration prerequisites;
8. known gaps and evidence that would close them.

Do not merge overlapping branches until their file and dependency conflicts are reconciled. Do not label a feature complete when a critical integration, migration, permission, test or deployment gate remains open. Do not publish, spend, send, sign, transfer, or change production infrastructure as a side effect of a code change without separate authorization.

## 9. Performance and cost discipline

Define budgets before scaling:
- API latency and request-size budgets;
- worker concurrency and queue-age budgets;
- per-model context, token, timeout and throughput budgets;
- storage, index growth and retention budgets;
- bandwidth and egress budgets;
- per-tenant and global spend ceilings.

Use workload classes and priority-aware scheduling. Interactive website/VR traffic must not compete with unbounded inference. Shed or defer low-priority work when limits are reached. Prefer open-source and local models only where hardware, license, security and measured quality support them; "free" is not a substitute for capacity or reliability analysis.

## 10. Architecture decision records

Material decisions require short ADRs with: context, options considered, decision, rejected alternatives, consequences, security/privacy impact, cost, migration plan, owner and review date. Revisit decisions when assumptions change. Avoid introducing a new database, queue, identity provider, orchestration framework or model runtime without documenting why existing components cannot meet the requirement.

## 11. Foundation acceptance gates

A service may advance only when the applicable gates are evidenced:

| Gate | Required evidence |
|---|---|
| G0 — Defined | Owner, purpose, contract, data class, threat model, acceptance tests |
| G1 — Built | Implementation, schema validation, bounded resources, safe defaults |
| G2 — Verified | Unit/integration/security tests, migration checks, reproducible CI |
| G3 — Authorized | Identity, least-privilege policy, consent and approval paths |
| G4 — Deployable | Pinned artifact, secrets/configuration plan, rollback and backup plan |
| G5 — Live | Deployed target, end-to-end checks, independent health signals |
| G6 — Operable | Alerts, runbooks, incident response, restore test, cost/quota controls |
| G7 — Scalable | Load, isolation, recovery and cost tests at declared target scale |

Passing a gate is specific to a version and environment. It does not automatically certify other services or the whole platform.

## 12. Immediate implementation order

This standard should be applied to existing systems rather than used to justify a rewrite. Recommended order:

1. Build a machine-readable service/capability inventory from the existing repository and its actual routes, workers, stores and configuration.
2. Reconcile the canonical identity, task, event and capability contracts with existing implementations; record compatibility gaps instead of duplicating systems.
3. Add evidence-backed readiness/status reporting that distinguishes code, CI, configuration, deployment and live verification.
4. Close the highest-risk execution gaps: rootless per-job isolation, artifact review/scanning, revocation during work, and cross-agent race tests.
5. Establish backup restore exercises, migration rehearsals, independent monitoring and incident runbooks.
6. Connect clients and model providers only through the shared contracts and scoped adapters.
7. Load-test each tier separately before increasing agent counts or enabling contributor compute.

## 13. Current implementation boundary

This document is a proposed normative standard. It does not itself implement new runtime controls, certify current services, activate integrations, provision infrastructure or change production settings. Existing code and PRs remain authoritative for their own verified scope. Where this standard is stricter than current code, the stricter requirement is a gap to close, not a claim that the control already exists.
