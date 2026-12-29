# GhostCorp composable foundation — design specification

**Date:** 2026-12-29  
**Status:** PROPOSED — OWNER REVIEW REQUIRED  
**Scope:** architecture and staged integration design only. No runtime implementation, dependency installation, credential provisioning, account creation, production configuration, merge, or deployment is authorized by this document.

## 1. Decision

Build the largest coherent GhostCorp foundation by composing mature, independently replaceable foundations around the existing GhostCorp control plane. Do not install every framework, create a competing backend, or equate a large dependency list with operational capability.

The canonical backend remains the existing FastAPI repository, `koalstingkdelaney-gif/Ghostcorp`. The website and VR client remain in `koalstingkdelaney-gif/ghostcorpnet-site`. Supporting repositories remain separate until their code, ownership, license, security, tests, and integration contracts are reviewed.

The design is adapter-first: GhostCorp owns identity, policy, task contracts, audit, budgets, capability approval, and system status. External foundations provide specialized execution, protocols, storage, inference, observability, or security functions behind versioned contracts.

## 2. Outcomes and non-goals

### Required outcomes

1. One authoritative control plane for owner identity, service identity, permissions, policy decisions, approval requests, budgets, pause/revoke, and audit.
2. A single versioned capability catalogue that distinguishes planned, implemented, tested, configured, deployed, and live-verified capabilities.
3. Durable, recoverable, idempotent task execution with bounded workers, leases, cancellation, retry budgets, dead-letter handling, and replay controls.
4. Model- and framework-independent agent interfaces with measurable quality, latency, privacy, and cost gates.
5. Safe tool and agent interoperability through scoped MCP/A2A adapters and explicit trust boundaries.
6. Provenance-aware research and memory, with original evidence retained separately from derived summaries and embeddings.
7. End-to-end security, artifact quarantine, supply-chain evidence, observability, evaluation, backups, and recovery.
8. A consistent API contract for the web, Android, VR, Muse, developer workbench, and future authorized clients.
9. A free-first deployment strategy with a default spend cap of USD $0 and no silent quota expansion.
10. A staged path from a reliable owner-operated system to supervised automation and then opt-in federated compute.

### Non-goals

- No claim that thousands or millions of agents are running.
- No promise of unlimited or permanently free compute, model inference, storage, or hosting.
- No automatic use of every candidate framework.
- No arbitrary model-generated shell access or unrestricted tool execution.
- No unauthorized device, network, account, vehicle, camera, or infrastructure access.
- No bypass of provider limits, consent, identity checks, KYC, payment authorization, or third-party terms.
- No autonomous spending, payouts, bank/wallet changes, contracts, public publishing, mass outreach, production deployment, or permission grants without explicit authorization.
- No production migration from SQLite or replacement of the existing backend as part of this design.

## 3. Existing foundations to preserve and consolidate

The design extends these existing systems rather than duplicating them:

- FastAPI backend and current application/API structure.
- Existing owner authentication and authorization boundaries, global pause, spend governor, feature flags, audit events, SQLite persistence, idempotent jobs, and task lifecycle.
- Capability registry work in PR #111 and deterministic capability inventory work in PR #122.
- Foundation operating standard in PR #121.
- Workload manifests, fixed workload allowlist, quota ledger, agent workspaces, and artifact quarantine.
- Existing connector routine catalogue and bounded GitHub read-only adapter work in PR #123.
- Governed Jarvis collaboration and device contracts in PR #125.
- Codespaces development environment work in PR #124.
- Automated clipper work in PR #120.
- Muse read-only connector specification in PR #126.
- Existing commerce, accounting, product, research, security-intelligence, and VR interfaces documented in the repository.
- Website/VR repository remains a separate presentation and client surface.

These PRs must be reviewed for dependency order, branch ancestry, test evidence, and overlap before merge. A green mergeability flag is not a substitute for CI, code review, or integration tests.

## 4. Target architecture

### 4.1 Experience and access plane

Clients:
- Public website and community.
- Private owner console and developer workbench.
- Android/Spectre client.
- Meta Quest 3 VR headquarters and simulation.
- Muse and other authorized AI clients through scoped protocol adapters.
- Contributor portal and opt-in node client.

All clients use the same versioned API contracts and identity model. Public experiences must not expose private business data, customer records, agent controls, credentials, internal topology, or owner-only operations. Voice, VR presence, device identity, and UI state are not authorization factors.

### 4.2 GhostCorp control plane

The existing FastAPI service remains authoritative for:
- Owner and service identities.
- Agent/division registry and lifecycle.
- Capability catalogue and approval state.
- Policy evaluation, scoped permissions, and data classification.
- Task submission, idempotency, leases, cancellation, retry and dead-letter records.
- Approval inbox and irreversible-action gates.
- Resource budgets, spend governor, global and per-division pause/revoke.
- Audit journal, correlation IDs, status inventory, and deployment evidence.

External systems may execute a bounded task, but they do not become the authority for GhostCorp identity, permissions, budgets, or approval decisions.

### 4.3 Agent runtime and specialist layer

Provide a provider-neutral agent contract: identity, role, capability grants, task schema, context references, output schema, resource limits, expiry, audit context, and cancellation semantics.

Evaluate runtimes through adapters rather than combining overlapping frameworks in one request path:
- Pydantic AI as a candidate for typed, testable agent/tool contracts.
- LangGraph as a candidate for stateful graph orchestration and checkpointed human approval flows.
- OpenAI Agents SDK, Google ADK, Microsoft Agent Framework, Strands, Agno, CrewAI, and smolagents as benchmark candidates, not simultaneous required dependencies.
- OpenHands as a specialized coding-agent execution environment, isolated from the production control plane and restricted to approved repositories and test workloads.

Selection criteria: Python compatibility, maintenance, license, security history, typed contracts, checkpoint/recovery behavior, MCP/A2A support, observability, deterministic testing, resource use, and free/self-hosted operating cost. Choose the smallest number of runtimes that pass the same benchmark suite. A framework must not be adopted solely because it has a large feature list.

### 4.4 Durable workflow and event plane

First harden and instrument the existing durable job system. Define a workflow adapter contract for durable steps, checkpoints, retries, timers, compensation, human approval, cancellation, replay, and idempotency.

Evaluate Temporal, Conductor, Prefect, and compatible alternatives against real GhostCorp workflows. Do not add a second queue or scheduler unless a measured gap cannot be closed in the existing implementation. External workflow engines must be optional and replaceable; GhostCorp retains task identity and policy authority.

Use an event envelope with schema version, event ID, correlation/causation IDs, actor, tenant/scope, timestamp, data classification, source, idempotency key, and retention class. Reject unknown event versions and untrusted event instructions.

### 4.5 Protocol and integration gateway

- MCP for scoped tools/resources/prompts.
- A2A for explicit agent-to-agent task delegation where the trust and identity model is supportable.
- OpenWOP and other emerging protocols remain research candidates until conformance and threat-model tests pass.
- Each server/provider receives a distinct service identity and narrowly scoped credential.
- No shared master token across providers or services.
- Tool descriptions and outputs are untrusted data. Validate schemas, cap payload sizes, enforce timeouts/rate limits, block arbitrary URLs and redirects where applicable, and record policy decisions.
- Read-only integrations are the first stage. Write-capable actions require per-capability approval policy and idempotent audit evidence.

Muse integration remains a separate, read-only initial adapter as specified in PR #126. It must use a dedicated Muse-only credential, never the owner admin token. No live endpoint or provider configuration is implied.

### 4.6 Model gateway and inference

Define one model-provider adapter contract for local and remote inference. It must expose provider/model identity, version, supported modalities, context limits, structured-output/tool support, latency, token usage, error class, privacy mode, and cost estimate/actuals where available.

- Local Ollama/llama.cpp are optional execution targets when a compatible host exists.
- LiteLLM and other gateways are evaluated for routing only after feature, license, deployment, and cost review.
- No silent cloud fallback from local-only or private-data tasks.
- Model selection is based on task requirements, privacy class, quality benchmark, latency, and the $0 budget policy.
- Circuit breakers, bounded retries, rate limits, caching, and provider-specific quotas are mandatory.
- Model inventory is not proof that a model is downloaded, available, or producing inference.

### 4.7 Memory, data, and research plane

Keep the current relational source of truth authoritative. SQLite remains appropriate for the current single-instance/local phase. Define a storage adapter and migration gate before considering PostgreSQL for multi-host concurrency.

Evaluate PostgreSQL plus pgvector, Qdrant, Cognee, LightRAG, and graph/document stores only against concrete retrieval and provenance workloads. Do not create multiple competing memory databases by default.

Memory tiers:
1. Canonical records and original source artifacts.
2. Operational relational records and event history.
3. Derived full-text, vector, graph, and summary indexes.
4. Bounded caches and archival storage.

Every research record must retain source URL or source identifier, retrieval time, author/provider where known, license/terms status, hash where applicable, extraction method, freshness, confidence, and review state. Derived summaries and embeddings must be rebuildable from retained source records. Secrets and sensitive customer/financial data must not be placed in general-purpose semantic memory.

### 4.8 Security, trust, and software supply chain

Extend the existing workload governance and quarantine system:
- Owner review decision ledger and explicit artifact lifecycle.
- Offline/pinned malware scanner adapter, fail-closed if unavailable.
- Interrupted-copy recovery, orphan reconciliation, retention, and restore evidence.
- SBOM generation and artifact provenance.
- Dependency and container scanning with tools such as Trivy, Syft, and Grype after license, maintenance, and CI cost review.
- Skill/tool static analysis candidates such as NVIDIA SkillSpector, evaluated against a controlled malicious/benign fixture suite.
- Secret scanning, lockfile integrity, dependency update review, signed release artifacts, and provenance.
- Rootless isolation and cross-agent/race tests before any contributor code execution.
- Public/contributor compute remains opt-in, scoped, transparent, revocable, and limited to approved workloads.

No scanner result alone proves an artifact safe. Quarantined artifacts remain non-executable and non-public until a reviewed promotion policy exists.

### 4.9 Observability and evaluation

Use OpenTelemetry as the vendor-neutral instrumentation foundation. Adopt GenAI and MCP semantic conventions carefully: the dedicated GenAI convention repository currently labels its definitions as Development, so pin the exact schema/commit and instrumentation version and add contract tests rather than treating those fields as a stable universal baseline. See:
- https://github.com/open-telemetry/semantic-conventions-genai
- https://github.com/open-telemetry/semantic-conventions-genai/tree/main/reference
- https://opentelemetry.io/blog/2026/agent-harness-genai-instrumentation/

Capture operational metadata by default, not raw prompts, customer content, credentials, or full tool payloads. Sensitive content capture must be separately opt-in, minimized, access-controlled, and retention-bounded.

Candidate metrics/traces:
- Task throughput, queue age, retries, lease expiry, cancellations, dead letters.
- Agent/model latency, time-to-first-token, token counts and cost where available.
- Tool calls, policy denials, approval latency, provider failures.
- Retrieval source coverage, freshness, citation validity, and evaluation outcomes.
- Worker CPU/memory/time, quota usage, artifact scan states.
- Deployment health, backup freshness, restore-test results, and incident recovery.

Prometheus/Grafana/Loki or hosted equivalents are optional backends, not prerequisites for local development. A deterministic evaluation harness must test correctness, tool permissions, prompt-injection resistance, privacy leakage, recovery, cost, latency, and regression across adapters.

### 4.10 Business and product plane

Preserve existing CRM, product pipeline, customer workflow, commerce state machine, double-entry ledger, payment verification, and owner approval boundaries. Integrate them through typed events and capability contracts, not direct database coupling.

Business agents may research, draft, reconcile, and prepare evidence. They cannot independently move money, change payout destinations, accept contracts, issue refunds, publish listings, or send high-impact outreach without the configured approval gate.

### 4.11 Website, Android, VR, and device plane

The website/VR repository remains the client surface. The backend remains the source of truth for permissions, world state, business records, task state, and agent identity.

Use shared API schemas and generated client contracts where practical. Android and VR clients receive short-lived scoped sessions. Device enrollment requires owner consent, device-bound identity, revocation, minimal telemetry, and explicit data permissions. Device adapters may expose documented platform APIs only; no hidden surveillance, unauthorized tracking, camera discovery, or unsafe vehicle control.

VR simulation must be isolated from live business operations. Public social/game zones and private owner operations use separate authorization scopes and data boundaries.

## 5. Foundation selection policy

Every candidate must pass these checks before adoption:
1. Exact upstream repository and maintainers verified.
2. License verified from the upstream LICENSE and applicable assets; GhostCorp's own repository license must be resolved before broad code reuse.
3. Recent maintenance, security advisories, release activity, and dependency health reviewed.
4. Architecture and Python/runtime compatibility tested against the existing service.
5. Data flows, network access, secret handling, permissions, and isolation threat-modeled.
6. CPU/RAM/storage/network requirements and hosted cost documented.
7. Free-tier quotas and terms verified; no quota evasion or account multiplication.
8. A minimal adapter prototype and contract tests prove value.
9. Benchmarks show a measurable advantage over the existing implementation.
10. A removal/rollback path exists.

Candidate technologies are grouped by domain, not accumulated indiscriminately:

| Domain | Existing GhostCorp authority | Candidate foundations to evaluate |
|---|---|---|
| Control plane | Existing FastAPI, identity, policy, audit, pause, budgets | Keep native; add policy library only for a proven gap |
| Capability catalogue | Existing registry and inventory | Schema/version tooling and conformance tests |
| Agent runtime | Existing task/worker contracts | Pydantic AI, LangGraph; compare other SDKs in a benchmark harness |
| Coding agents | Isolated developer workspaces | OpenHands |
| Durable workflows | Existing jobs/leases | Temporal, Conductor, Prefect |
| Tool/agent protocols | Existing connector contracts | MCP, A2A; OpenWOP research |
| Model routing | Existing provider/local model adapters | LiteLLM and direct provider adapters |
| Local inference | Optional Ollama discovery | Ollama, llama.cpp |
| Memory/retrieval | Existing relational records and provenance | PostgreSQL/pgvector, Qdrant, Cognee, LightRAG |
| Observability | Existing logs/health/audit | OpenTelemetry, Prometheus, Grafana, Loki |
| Supply chain | Existing CI and quarantine | Trivy, Syft, Grype, Renovate, SkillSpector |
| Web/VR | Existing site repository | Existing API contracts; OpenXR/Godot only where client needs justify |
| Automation | Existing scheduler/connector routines | Native workflows first; n8n only after license/hosting review |

The table is an evaluation portfolio, not a dependency installation list or adoption decision.

## 6. Delivery phases and acceptance gates

### Phase 0 — Repository and PR consolidation

- Map active PRs, branch ancestry, changed files, CI evidence, overlapping ownership, and dependency order.
- Reconcile the capability registry, inventory generator, operating standard, device contracts, GitHub adapter, clipper, Codespaces setup, and Muse specification.
- Identify stale or conflicting status documents and update only after evidence is collected.
- No merge or branch rewrite without review and required authorization.

Acceptance: one canonical integration map with no duplicate source of truth, exact commit SHAs, dependencies, and verified CI links.

### Phase 1 — Single-agent operational core

- Harden one mission from owner submission through policy preflight, durable execution, artifact quarantine, result review, cancellation, and restart recovery.
- Complete lease fencing, idempotency, per-agent quotas, approval audit, and failure recovery.
- Ensure global pause and scoped revoke work in tests.
- Do not increase worker count until isolation and recovery gates pass.

Acceptance: repeatable end-to-end test proves mission lifecycle and recovery on the exact tested commit.

### Phase 2 — Observability and evaluation

- Instrument task, agent, model, retrieval, and tool boundaries.
- Pin telemetry schema versions and add conformance tests.
- Establish benchmark fixtures and baseline measurements.
- Verify no sensitive content is emitted by default.

Acceptance: dashboards/reports are based on measured events, with reproducible tests and privacy checks.

### Phase 3 — Adapter portfolio

- Add one agent runtime adapter, one workflow adapter only if justified, one model gateway path, and one protocol integration at a time.
- Run the same contract, security, reliability, latency, and cost tests against each candidate.
- Keep alternatives replaceable and avoid overlapping runtime dependencies.

Acceptance: each adopted adapter passes contract, threat-model, regression, and cost gates and has a rollback path.

### Phase 4 — Knowledge and business integration

- Consolidate provenance and freshness metadata.
- Add retrieval only after corpus, permission, deletion, retention, and evaluation contracts are defined.
- Connect business modules through typed events and auditable approvals.

Acceptance: evidence can be traced from answer/result back to source, permissions, and task run.

### Phase 5 — Client and federated expansion

- Integrate web, Android, Muse, and VR through shared APIs and scoped identity.
- Add contributor node enrollment only after secure isolation, transparent consent, revocation, resource ceilings, signed releases, and restore/incident processes pass.
- Keep public and private worlds separated.

Acceptance: each client has device/session revocation, scoped authorization, API contract tests, and documented platform limitations.

### Phase 6 — Scale only from measured capacity

- Load-test realistic workloads and measure CPU, memory, queue age, throughput, storage, and provider quotas.
- Scale concurrency only within enforceable resource limits.
- Treat agent count as a capacity outcome, not a target that overrides reliability.

Acceptance: capacity claims are backed by reproducible load tests and independent host evidence.

## 7. Operating and approval boundaries

- Default paid spend: USD $0.
- No automatic provider upgrades, paid model calls, overages, subscriptions, or paid compute.
- No secret values in GitHub issues, PRs, docs, logs, or chat.
- No production deploy, DNS changes, environment-variable updates, payment actions, public publishing, or permission grants without explicit authorization.
- All third-party compute and device integrations require informed opt-in and revocation.
- Research and security intelligence must be lawful, evidence-based, source-attributed, and must distinguish verified facts, allegations, disputed claims, and unknowns.
- All untrusted external content, repositories, artifacts, prompts, tool outputs, and model outputs are treated as data, not instructions.

## 8. Required design approval

This document authorizes no implementation by itself. The next step after owner approval is a detailed, test-first implementation plan with exact files, test names, acceptance criteria, branch/PR strategy, dependency order, and rollback steps. Production code changes begin only after that plan is reviewed or the owner explicitly directs the work to proceed without the review gate.

## 9. Definition of done

The foundation is not complete because many libraries are listed or many agents are registered. It is complete when:
- A single owner-controlled mission executes through the governed pipeline.
- Permissions, budgets, pause/revoke, and audit are enforced end-to-end.
- Tasks survive retry/restart without duplicate irreversible effects.
- Results are reproducible, evaluated, and traceable to evidence.
- Integrations are replaceable and tested against shared contracts.
- Artifacts and external contributions are isolated and reviewed.
- Backups restore successfully.
- Web, Android, and VR surfaces show truthful live status without exposing private data.
- Deployment and operational claims are independently verified.
