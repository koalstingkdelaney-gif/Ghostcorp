# GhostCorp AI four-pillar implementation

**Status:** first implementation increment in review; not deployed.

This plan extends the existing backend. It does not create a replacement agent
runtime, scheduler, memory database, or VR application.

## 1. Compaction and persistent memory

- **Implemented in this branch:** deterministic bounded context selection in
  `app/context_compaction.py`; pinned policy/context records are never silently
  dropped; recent messages are preferred; output includes an omitted-content
  fingerprint and explicitly states that source records were not modified.
- **Not implemented:** semantic summarization, embeddings/vector search,
  cross-session retrieval, retention/deletion controls, or integration into a
  live model request. The current model gateway remains loopback-only and
  opt-in.
- **Next gate:** connect this selector to an approved request builder only
  after the durable memory schema, privacy scopes, retention policy, and
  retrieval provenance are specified and tested.

## 2. Governed sub-agents

- **Existing foundation:** machine identities, division-scoped queue claims,
  role filters, expiring leases, retry/dead-letter handling, lifecycle states,
  workspaces, audit/approval foundations, and a constrained local model worker.
- **Not implemented:** general-purpose autonomous delegation, shared planning,
  cross-agent memory, live orchestration, or production workers.
- **Next gate:** add a parent-task/delegation contract with bounded depth,
  allowlisted task types, division/data-scope checks, spend ceilings, lease
  fencing, cancellation, and audit correlation. Keep external side effects
  approval-gated.

## 3. Efficiency and resource optimization

- **Existing foundation:** bounded queue payloads/attempts, local-only model
  gateway, prompt/output caps, worker timeouts, sandbox CPU/RAM/process limits,
  and a stateless consent-based browser optimizer.
- **Not implemented:** measured per-task token/cost/latency telemetry,
  adaptive admission control, model-quality routing, or production resource
  dashboards.
- **Next gate:** collect redacted aggregate metrics and benchmark synthetic
  workloads. Keep paid spend at $0 and do not treat unverified free-tier
  capacity as guaranteed.

## 4. AI factory

- **Existing foundation:** constrained workspaces, artifact quarantine,
  lifecycle proposal artifacts, sandbox execution boundaries, and CI tests.
- **Not implemented:** autonomous repository mutation, automatic release,
  self-replication, or unattended production deployment.
- **Next gate:** create a signed factory job manifest, source/license and
  dependency checks, isolated build/test stages, artifact quarantine, owner
  review, rollback metadata, and auditable promotion. Build agents may draft
  and test in isolation; they cannot publish, spend, provision accounts, or
  deploy without the required authorization.

## Global operating gates

- Preserve existing repository and API contracts; use feature branches and PRs.
- No paid API, hosting, or infrastructure spend before revenue and explicit
  owner authorization.
- No third-party compute or contributor capacity without explicit consent.
- Keep customer, financial, credential, and restricted data out of model
  submissions unless a separately approved policy explicitly permits it.
- CI success is not production deployment or Quest hardware verification.
