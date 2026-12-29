# GhostCorp Operating Foundation: Workflows, Business, Nexus and Public Access

Status: architecture contract and implementation sequence. This document does not claim planned services are deployed or connected.

## Purpose

Make GhostCorp a coherent operating platform: one governed workflow engine, one business integration boundary, one evidence-aware Nexus graph, and one safely separated public access surface. Existing FastAPI services, registries, jobs, spend governor, audit records, approval queues, repositories and website remain the foundation. Do not create a parallel orchestrator or replace existing stores without a migration plan.

## System planes

1. Control plane: owner identity, roles, policy decisions, approvals, global pause, feature flags, spend/resource limits and release controls.
2. Workflow plane: durable definitions, queues, leases, retries, deadlines, idempotency, cancellation, compensation and dead-letter handling.
3. Integration plane: provider adapters with explicit scopes, rate limits, health, credential references, terms/pricing review and revocation.
4. Evidence plane: immutable evidence records with source, timestamp, collector, method, scope, hash, confidence, freshness and review status.
5. Nexus plane: typed relationships across projects, services, accounts, capabilities, agents, workflows, evidence, decisions and business objects.
6. Experience plane: owner Action Center, Jarvis, public class access portal, Android/Spectre, web and VR clients.
7. Runtime plane: isolated workers, browser workers, Android test workers, scheduled jobs and approved external compute.

## Workflow engine contract

A workflow is a versioned declarative definition, not arbitrary code embedded in a database row.

Required fields:
- workflow ID/version, owner/tenant, name, purpose and status
- trigger type/source and schedule or event key
- typed input/output schemas and data classification
- ordered steps with stable IDs, adapter/capability references and bounded parameters
- timeout, retry policy, concurrency key, idempotency key and cancellation behavior
- required permissions, approval checkpoints, budget and resource profile
- evidence requirements, output retention and rollback/compensation strategy

Lifecycle:
DRAFT -> VALIDATED -> APPROVED -> QUEUED -> RUNNING -> SUCCEEDED, FAILED, CANCELLED or NEEDS_APPROVAL.

A failed or expired worker lease is recoverable; it must not silently duplicate external actions. Retry only transient failures and only where the step is idempotent or protected by a provider idempotency key. Consequential steps pause for owner approval. Global pause prevents new work and stops safe-to-stop work without corrupting transactions already in a critical commit phase.

Execution model:
- API requests validate and enqueue; they do not perform long-running work in request handlers.
- Workers claim jobs with expiring leases and heartbeat.
- Per-tenant and per-capability concurrency limits prevent noisy-neighbor behavior.
- Time, memory, CPU, output bytes, network egress and provider quotas are bounded.
- Untrusted artifacts and code execute in quarantine, not in the API process.
- Queue backends are adapters; start with existing durable job/store contracts and migrate only with measured need.
- Dead-letter records retain a redacted failure reason, attempt history and recovery action.
- Replay creates a new run linked to the original; it never erases original evidence.

## Business integration contract

Provider adapters implement a common interface:
- discover capabilities and version
- validate configuration without exposing secrets
- connect through an explicit owner-authorized OAuth/API grant
- report granted scopes, expiry, quotas, pricing and terms-review timestamp
- perform typed read operations
- stage writes as drafts where possible
- require an approval token for consequential writes
- emit normalized events and reconciliation evidence
- support health check, disconnect and credential revocation

Provider connection states:
DISCOVERED -> REVIEWED -> AUTHORIZATION_PENDING -> CONNECTED_READ_ONLY -> WRITE_ENABLED -> DEGRADED or REVOKED.

A bookmark, ChatGPT connector, API key in an unrelated environment or successful test mock is not a GhostCorp-native connection.

Business domains should be adapters over shared policy: customer/CRM and lead intake; proposals, products and fulfilment; payments, refunds and accounting; treasury and payout reconciliation; email, calendar, messaging and support; analytics, marketing and publishing; cloud, source control, hosting and deployment.

All money-moving, customer-facing, publishing, permission-changing, legal or irreversible actions require explicit approval and a recorded result. The $0 spend governor remains the default. Never evade provider quotas, free-tier terms, identity checks or billing controls.

## Nexus: evidence-aware operational graph

Nexus is the shared relationship and context layer, not a second source of truth for every domain database.

Core node types: Repository, Service, Provider, AccountConnection, Capability, Workflow, WorkflowRun, Agent, BusinessObject, Artifact, Evidence, Decision, Approval, Incident, Release and ComputeNode.

Core edge types: OWNS, DEPENDS_ON, CONNECTS_TO, IMPLEMENTS, EXECUTES, PRODUCED, SUPPORTED_BY, APPROVED_BY, SUPERSEDES, BLOCKED_BY, DEPLOYED_AS and OBSERVED_AT.

Every assertion that can affect an operational decision carries:
- stable evidence ID and evidence type
- source URI or internal record reference
- collection time and source publication/update time where known
- collector and collection method/version
- scope and authorization basis
- content hash or provider event ID when available
- confidence and freshness state
- verification state: UNVERIFIED, CORROBORATED, VERIFIED, DISPUTED, STALE or REVOKED
- reviewer and review time for human-reviewed claims

Nexus distinguishes a source statement from a verified fact. Conflicting observations are preserved, not overwritten. Freshness is domain-specific and computed from recorded timestamps and policy, not guessed. Sensitive account metadata and private business records remain owner/tenant scoped.

Initial implementation should be relational tables and indexed relationship queries using the existing database boundary. Add a graph database only after representative query benchmarks show relational traversal is insufficient. Search/vector indexes are derived, rebuildable projections and never replace canonical evidence.

## Public class access tool

The public class access tool is a separate opt-in gateway for curated public capabilities, learning resources, safe datasets, demos and community-contributed tools. It is not a public window into private GhostCorp operations.

Access classes:
- PUBLIC_READ: curated public documentation and public datasets
- PUBLIC_SANDBOX: isolated, non-production demos with synthetic data
- COMMUNITY_CONTRIBUTOR: submit proposals/artifacts for review, no direct production write
- OWNER_PRIVATE: private business, account, operational and administrative capabilities; never exposed by public routes

Gateway requirements:
- public capability catalogue with owner, purpose, version, license, provenance, supported inputs and data classification
- anonymous and authenticated rate limits, quotas, request-size caps and abuse throttles
- per-capability allowlists; deny by default
- isolated execution with CPU, memory, wall-clock, egress and output limits
- no access to internal metadata endpoints, private networks, cloud credentials or other tenants
- synthetic/sample data for public demos; redact personal/customer information
- moderation, abuse reporting, audit retention and emergency disable switch
- no public arbitrary shell, browser session, code execution, database query, account connector, payment or agent delegation
- community submissions enter quarantine and require license, security, provenance and test review

Public access uses a separate audience/role policy and API namespace. A UI hiding a button is not authorization. Enforce policy at the server and adapter boundary.

## Security and operational invariants

- Fail closed when identity, policy, quota, evidence or persistence checks are unavailable.
- No raw credentials, cookies, MFA codes or OAuth tokens in logs, prompts, evidence payloads or Nexus search.
- Secret values live in a managed secret store; workers receive short-lived scoped handles.
- Every external network request is subject to SSRF-safe URL validation and network-level egress restrictions; DNS resolution and connection must be bound to prevent rebinding.
- No arbitrary third-party code in the API process.
- Separate tenants, owner-only data and public sandbox data at storage and runtime layers.
- Record actor, authorization, approval, target, result and provider reference for consequential actions.
- Maintain backups, restore tests, schema migrations, rollback instructions and incident runbooks.

## Delivery sequence and acceptance evidence

### Phase 0: inventory and contract
Map existing job, audit, approval, store, provider and route implementations. Produce a code-to-contract matrix. Identify duplicate concepts before adding tables.

### Phase 1: workflow foundation
Add workflow definitions/versions, run records, step records, leases, idempotency, cancellation and bounded retry. Reuse existing jobs and audit infrastructure where possible. Add concurrency and failure-injection tests.

Acceptance: duplicate delivery, worker crash/lease recovery, retry exhaustion, cancellation, global pause, tenant isolation, spend-cap and audit completeness tests.

### Phase 2: provider capability gateway
Normalize provider capability manifests and read-only connections first. Add scope/expiry/health/revocation metadata. Keep writes disabled until provider-specific approval and reconciliation tests exist.

Acceptance: mock contract suite, expired-token behavior, scope mismatch denial, quota backoff, disconnect/revoke and no-secret logging tests.

### Phase 3: Nexus evidence registry
Implement evidence records and typed links to existing objects. Add provenance/freshness queries and conflict preservation. Keep the graph relational until benchmark evidence supports a graph engine.

Acceptance: source traceability, immutable event linkage, stale evidence behavior, tenant filtering, hash integrity and conflicting-claim tests.

### Phase 4: public class gateway
Expose only selected PUBLIC_READ and PUBLIC_SANDBOX capabilities. Start with curated docs, public status and synthetic examples. Keep all owner operations private.

Acceptance: anonymous abuse limits, cross-tenant denial, SSRF denial, egress denial, sandbox escape tests, redaction checks and emergency disable test.

### Phase 5: client and business integration
Connect owner Action Center, Jarvis, Android/Spectre and VR clients to the same versioned APIs. Verify each client against the live deployed backend independently.

Acceptance: end-to-end workflow with traceable evidence, explicit approval, reconciled result, restart recovery and rollback.

## Status vocabulary

- IMPLEMENTED: code exists and local tests pass.
- CI_VERIFIED: current commit passes required CI.
- INTEGRATED: connected through a real configured provider or service.
- DEPLOYED: identified version is running in a named environment.
- LIVE_VERIFIED: an end-to-end test against that deployment succeeded.
- PLANNED, BLOCKED, QUARANTINED: not operational.

Never infer one status from another. Existing experimental status remains in force until release gates are independently satisfied.


## Candidate implementation references discovered

These projects are research inputs, not dependencies selected for installation. Keep the existing GhostCorp architecture authoritative and benchmark before adopting a runtime.

### Durable workflow execution
- Temporal: https://docs.temporal.io/ — durable workflow history, replay after worker/process failure, retry policies and long-running business workflow semantics. Evaluate as a reference or optional external workflow service; compare operational overhead and migration cost against GhostCorp's existing jobs before adopting.
- Hatchet: https://github.com/hatchet-dev/hatchet — durable tasks, DAGs, retries, schedules, event triggers, rate limits, concurrency policies and worker slots. Evaluate as an alternative candidate, not alongside Temporal by default. Choose one orchestration substrate only after a small failure-recovery benchmark.

### Nexus and evidence provenance
- Graphiti: https://github.com/getzep/graphiti — temporal context graph framework with entity/relationship history and source episodes. Candidate for derived temporal context, not the canonical evidence ledger.
- W3C PROV-DM: https://www.w3.org/TR/prov-dm/ — domain-neutral provenance model for entities, activities, agents, derivations and responsibility. Use its concepts to normalize evidence provenance without requiring a specific graph database.
- OpenTelemetry: https://opentelemetry.io/docs/ — candidate standard for traces, spans and cross-service execution observability. Operational telemetry must link to evidence records but must not be mistaken for factual source evidence.

### Public class execution isolation
- byggflow/sandbox: https://github.com/byggflow/sandbox — candidate sandbox daemon with Docker/runc, gVisor and Firecracker runtime options, per-identity resources, resource caps and signed identity propagation. Review code, license, maintenance, host privileges and threat model before use.
- Katakate/k7: https://github.com/Katakate/k7 — candidate self-hosted microVM sandbox infrastructure for untrusted code. Requires real host compute and operations; not a free cloud service.
- Kong Gateway rate limiting: https://developer.konghq.com/gateway/rate-limiting/ — reference for consumer/route quotas and shared rate-limit storage.
- Envoy Gateway global rate limiting: https://gateway.envoyproxy.io/docs/tasks/traffic/global-rate-limit/ — reference for layered global and route-specific limits.

## Candidate selection rules

- Do not add Temporal and Hatchet simultaneously. Compare one representative workflow: a long-running approval, a worker crash, a rate-limited provider, idempotent retry and operator replay.
- Do not adopt Graphiti as the only evidence store. Preserve raw source evidence and immutable provenance independently of graph-derived summaries.
- Do not expose sandbox daemons or Docker sockets directly to the public internet. Put an authenticated gateway in front, use tenant-bound identities, enforce egress deny-by-default, and use gVisor or microVM isolation for untrusted code where the host supports it.
- Keep the first public capabilities read-only and synthetic. Promote any execution capability only after a threat model, resource tests, tenant isolation tests and emergency disable path pass.
