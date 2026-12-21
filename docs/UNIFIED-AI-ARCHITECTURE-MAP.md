# GhostCorp unified AI architecture map

**Record date:** 2026-12-21  
**Status:** Architecture baseline and integration contract map. This document is not evidence that all target components are implemented, connected, deployed, or operational.

## Mission

GhostCorp is a unified, model-independent AI operating and business platform. It should coordinate intelligence, products, customers, engineering, security, operations, and revenue through shared governed services. The target is comprehensive capability coverage with surgical, testable changes and minimal routine owner involvement.

## Canonical system domains

| Domain | Responsibility | Required contract | Evidence/status rule |
|---|---|---|---|
| Identity and policy plane | Owner identity, service identities, roles, scopes, approvals, pause/revocation | Authenticated principal + policy decision + audit event | Existing owner-auth/governance foundations require current tests and runtime verification |
| Capability registry | Discoverable tools, APIs, model capabilities, adapters, status and permissions | Versioned capability descriptor and invocation schema | A catalogue entry is not proof the capability can execute |
| Model/provider gateway | Normalize inference providers, route by task/evaluation/cost/privacy, enforce quotas | Common inference request/response, provider health and usage records | Catalogue models separately from callable, tested providers |
| Jarvis orchestration | Plan, decompose, delegate, supervise, recover, report | Durable task/event contracts and policy-checked tool invocation | Do not claim autonomous operation without deployed workers and observed task completion |
| Specialist agent runtime | Bounded roles for research, product, sales, support, finance, QA, security, engineering | Typed task envelopes, scoped capability grants, budget, deadline, cancellation, result/evidence | Logical agents are not separate running processes unless provisioned and measured |
| Durable task/event plane | Queue, scheduling, retries, idempotency, dead letters, replay and backpressure | Versioned events, idempotency key, correlation/trace ID | Durable storage and worker execution must be tested under restart/failure |
| Memory and knowledge | Provenance-aware user/business context, public research, task memory and knowledge graph | Source lineage, timestamps, confidence, sensitivity, retention, permissions | No secrets or private customer data in general memory |
| Business/product services | Offer catalogue, product delivery, CRM, customer requests, support and workflow state | Customer/product/order lifecycle APIs | UI or draft workflow is not a completed customer journey |
| Revenue and accounting | Checkout, signed webhooks, orders, refunds, fees, settlement and reconciliation | Provider event verification and immutable ledger entries | Test transactions, live orders, settled funds and profit are distinct states |
| Integration fabric | Connect website, Spectre, Jarvis, AI Hive, VR, external providers and repositories | Versioned APIs/events, explicit ownership and compatibility tests | Manifests/links are not runtime integration |
| Observability and evaluation | Logs, metrics, traces, quality/eval suites, alerts and business outcomes | Correlation IDs, redaction, health/readiness and evaluation records | Every operational claim needs timestamped evidence |
| Security and resilience | Threat model, isolation, secrets, backup/restore, rate limits, recovery, incident response | Policy-enforced boundaries, recovery procedures and test evidence | Security controls must not be weakened to make checks pass |
| User interfaces | Website, Android/Spectre, developer workbench, Quest VR | Shared backend contracts; no duplicated identity, memory or task engine | Device/browser lifecycle and hosted worker status must be explicit |

## Dependency order

1. Canonical identity, authorization, approval policy, audit, pause/revocation.
2. Durable task execution and event contracts.
3. Capability registry and model/provider gateway.
4. Shared memory/data contracts and provenance.
5. Bounded agent runtime, evaluation, isolation and cancellation.
6. Business/product/customer workflow and CRM.
7. Authorized outreach, customer support and delivery.
8. Checkout, signed webhooks, accounting and reconciliation.
9. Observability, backup/restore, incident response and recovery.
10. Website, Spectre Android, developer workbench and VR as clients of shared services.
11. Advanced intelligence features only when they can be evaluated, governed, integrated and supported.

## Cross-cutting engineering standards

- API-contract-first, event-driven integration; versioned schemas and explicit service ownership.
- Idempotency, bounded retries, dead-letter queues, replay controls, timeouts, circuit breakers and backpressure.
- Least privilege for every agent and connector; explicit data classification and scope.
- Secrets redaction; no credentials in prompts, logs, commits or shared memory.
- Evaluation by task category: correctness, tool reliability, safety, latency, cost/quota, robustness and recovery.
- Surgical change cycle: baseline, reproduce, isolate root cause, smallest patch, regression test, checks, diff review, rollback record, then authorized merge/deploy/runtime verification.
- Resource ceilings for workers, model calls, storage, network, concurrency and job duration.
- Graceful degradation when providers, credentials, compute or network are unavailable.
- Backups plus restore drills; a backup that has never been restored is an optimistic file collection.
- All external actions re-check policy at execution time.

## Integration and capability ledger schema

Every capability record should include:
- stable capability ID and human-readable name;
- domain and owning repository/service;
- API/event schema and version;
- dependencies and consumers;
- required permission scopes and data classification;
- implementation and test references;
- CI, review, merge, deployment and runtime evidence;
- operational health and last-verified timestamp;
- quota/cost/resource budget;
- failure modes, rollback/recovery procedure;
- lifecycle state: DISCOVERED, PLANNED, IN_PROGRESS, IMPLEMENTED, CI_TESTED, REVIEWED, MERGED, DEPLOYED, OPERATIONAL, BLOCKED, REGRESSED, or NOT_APPLICABLE.

## Repository inventory baseline

The GitHub account listing returned 17 repositories at the time of this record:
- Core/platform candidates: `Ghostcorp`, `ghostcorpnet-site`, `Ghostcorpnet.com`, `E.D.I.T.H`, `ghost-app`, `ghost-appxxx`, `ghost-swarm`, `ghost-swarm-right-one`.
- Governance/security/reference candidates: `agent-governance-templates`, `awesome-ai-governance`, `awesome-ai-agents-security`, `awesome-ai-agents-2026`, `ghostcorp-authorized-network-inventory`.
- Product/research/game/uncertain candidates: `ghostcorp-ideas`, `ghostcorp-gta-vi-learn`, `-.github-workflows-ai_generator.yml-`, `requirements.txt`.

This is an inventory baseline, not final classification. Inspect each repository's manifest, contents, activity, dependencies, and purpose before deciding whether it is canonical, integrated, reference-only, archived, unrelated, or uncertain. Do not copy private repository contents into public repositories.

## Known verified foundations and limits from existing status records

- The core backend has documented FastAPI, health/readiness, SQLite, audit logging, durable idempotent jobs, $0 spend governor, feature flags and global pause foundations.
- Owner authentication, provider adapters, agent queue execution, capability registry lifecycle, external inference, production deployment, and full runtime integration require separate current verification.
- The AI catalogue is not equivalent to a connected inference fleet. Ollama discovery is not an active local daemon or successful model inference.
- The Agent World foundation is not proof of deployed persistent agents or live AI reasoning.
- The VR local AI page is browser/device-bound and stops when its runtime is suspended/closed; it is not a hosted background worker. Quest 3 hardware verification is absent from the available status record.
- Spectre Android source is not proof of an authenticated, operational connection to Jarvis, backend business records, or AI Hive.
- GitHub is source control and CI, not unlimited compute or a continuously running server.

## First integration milestones

1. Reconcile this map against current source, API schemas, and open PRs; add exact file/line/commit evidence.
2. Select the canonical task/event contract and ensure all agent execution routes through it.
3. Prove one model/provider adapter end to end with quota, timeout, audit and evaluation.
4. Prove one bounded specialist agent completes a real internal task through Jarvis and the durable queue.
5. Prove one shared memory write/read with provenance, scope enforcement and deletion behavior.
6. Connect one customer workflow end to end, including safe delivery and support.
7. Connect one compliant test checkout and signed webhook to order reconciliation.
8. Verify a live, approved customer path only after safety, provider and deployment gates pass.

## Operational truth

A document is not an implementation. A commit is not a passing test. A passing CI run is not a merge. A merge is not a deployment. A deployment is not a healthy runtime. A healthy runtime is not revenue. Every stage requires its own evidence.
