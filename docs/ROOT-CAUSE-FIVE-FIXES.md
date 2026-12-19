# Five surgical root-cause fixes

Status: **implementation mandate created; code changes not yet applied or verified**  
Branch: `fix/root-cause-five`  
Baseline: `17ae90fb828095e2e54cc5a1837774f77dc0edbf`

This is deliberately limited to five root causes that prevent the existing GhostCorp components from becoming one dependable system. Preserve the current architecture and data. Do not replace the project, migrate databases, enable paid services, or activate external side effects as part of these fixes.

## 1. One validated runtime configuration

**Root cause:** settings are read in multiple places and there is no single startup contract proving that production has safe, coherent values. Invalid spend values, unsupported payment modes, missing secrets, or an ephemeral database path can remain unnoticed until runtime.

**Surgical fix:** make `load_settings()` validate and normalize all safety-critical settings once. Reject negative/non-finite spend caps and unknown payment modes; keep paid spend at zero and payments/outbound communications disabled by default. Add an explicit production mode that refuses startup when owner authentication is unconfigured or the database path is not on the declared persistent mount. Never print secret values.

**Acceptance:** unit tests cover defaults, invalid values, production misconfiguration, and secret redaction. Local/test mode remains usable without production credentials.

## 2. One durable database authority with restart proof

**Root cause:** the application has multiple SQLite-backed components and deployment correctness depends on every component using the same durable path. A successful container start does not prove data survives replacement or restart.

**Surgical fix:** define one canonical database-path contract and pass it to every store/runtime/registry component. Add a startup/readiness check that reports the configured storage class and can write/read a temporary probe without exposing filesystem details. Keep SQLite and existing migrations; do not silently migrate to Supabase or overwrite data.

**Acceptance:** integration test creates representative business, audit, agent-queue, and AI-registry records, closes/reopens the application against the same volume, and verifies they remain. A missing or read-only production volume makes readiness fail.

## 3. Connect the queue to a bounded worker, not a pretend autonomous fleet

**Root cause:** the durable queue and local model gateway exist separately; the repository explicitly states no model executor or always-on worker is configured. Queued work therefore does not become completed work.

**Surgical fix:** implement one opt-in worker process that claims only its provisioned division/role tasks, validates task type and privacy class, invokes only the local model gateway, and completes with the lease token. Enforce a bounded concurrency of one initially, task timeout, maximum attempts, dead-letter handling, and a stop/kill-switch check before claim and before inference. No shell, arbitrary tool execution, network egress, cloud fallback, or paid API.

**Acceptance:** tests prove a valid internal task completes with a mocked local model; sleeping/unregistered agents cannot claim; invalid or restricted tasks are blocked; expired leases retry and eventually dead-letter; pause prevents new claims; duplicate task keys do not duplicate work. A real model is not claimed until separately configured and tested on a host.

## 4. One authenticated integration contract for website and VR

**Root cause:** the website, VR client, backend and agent-world endpoints can evolve independently. That creates disconnected interfaces and risks exposing owner-only business data to public visitors.

**Surgical fix:** publish a versioned API contract for health/readiness, owner session, public status, and owner-only business/agent operations. Enforce the same owner authorization dependency on every private route; apply no-store headers to private responses; use explicit origin allowlists and CSRF for browser mutations. Give the public VR surface read-only public data only. Keep private command-center routes inaccessible until authenticated.

**Acceptance:** automated route-matrix tests verify signed-out, public, owner, and cross-origin behavior. Contract tests verify the website/VR client only calls documented endpoints. No secret or private customer/treasury data appears in public snapshots.

## 5. A single release gate that proves the whole system

**Root cause:** code commits, historical test counts, deployment configuration and live operation are easy to confuse. The project lacks one current evidence record tying a release to tests, container health, persistence, security and live deployment.

**Surgical fix:** make the existing CI workflow the required release gate: lint, full tests, dependency/security checks, container build, persistent-volume restart smoke test, and route/auth smoke tests. Add a generated release evidence record with commit SHA, workflow run, test result, image digest, and explicit deployment state. Deployment must remain a separate owner-approved action; CI must never deploy or spend by itself.

**Acceptance:** a failed check blocks release; evidence is tied to the exact commit; deployment status remains `not_deployed` until a live health and persistence check succeeds. Historical results are never presented as current.

## Execution order

1. Configuration contract.
2. Durable storage/restart proof.
3. Bounded worker execution.
4. Authenticated website/VR contract.
5. End-to-end release gate.

## Non-negotiable boundaries

- Preserve existing repositories, customer data, queues, audit records, and migrations.
- Do not place secrets in Git, logs, browser code, or test fixtures.
- Do not enable paid spend, payment processing, outreach, payouts, or irreversible actions.
- Do not claim AI workers, production uptime, VR integration, revenue, or deployment are live without direct evidence.
- Implement each fix in a small commit with focused tests; run the complete suite before calling the set complete.
