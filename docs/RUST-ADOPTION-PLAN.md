# Rust adoption plan

**Status:** The branch contains the Rust protocol crate, a strict Python wire-contract adapter, machine-authenticated claim/complete/renew/release/fail endpoints, owner-gated machine credential rotation/revocation, and an initial Rust worker executable. The worker polls the existing Python queue over HTTPS, completes only `worker_health_check`, and fails unsupported task types closed. Graceful shutdown releases a live task lease without consuming an execution attempt. It is not yet deployed or verified against a live backend. The existing Python queue remains authoritative.

## Language boundaries

- **Rust:** bounded worker protocol, node agent, resource accounting, sandbox supervisor and performance-sensitive services where benchmarks justify the added operational cost.
- **Python:** existing FastAPI control plane, SQLite persistence, business workflows, provider adapters and AI orchestration until a measured reason to replace a component exists.
- **Kotlin:** native Android/Spectre application and Android lifecycle/device APIs.
- **TypeScript:** website, owner dashboard and browser-based WebXR/Quest experience.

C and C++ are not required for new components unless a specific platform SDK or dependency requires them. Existing dependencies are not rewritten solely to change languages.

## Integration sequence

1. Establish a versioned JSON protocol and Rust validation library. (Implemented in this branch.)
2. Add Python/Rust parity fixtures for valid, invalid, oversized and unknown-version envelopes. (Python adapter and claim-shape tests are present; cross-language fixture execution remains next.)
3. Expose the existing Python queue through authenticated machine-worker claim/complete endpoints and add bounded lease renewal/failure endpoints. (Implemented; division-scoped claims require WORKING lifecycle, completion requires the live lease owner, and runtime responses are marked no-store.)
4. Add owner-gated machine credential rotation and revocation. (Implemented in this branch; returned tokens are one-time responses and only hashes are persisted.) Add cancellation and cross-language parity fixtures before production worker use.
5. Add a Rust worker executable for allowlisted non-sensitive tasks only. (Initial executable implemented for `worker_health_check`; unsupported task types are returned to the queue.) No arbitrary shell execution.
6. Add host supervision and resource ceilings. (A hardened systemd template is present with restart policy, filesystem protections, and CPU/memory/task limits; it is not installed or deployed. SIGINT/SIGTERM handling and authenticated non-consuming in-flight lease release are implemented in the worker and API; live-backend verification remains outstanding.)
7. Add sandbox isolation, signed release artifacts, SBOM and dependency/license checks.
8. Benchmark throughput, memory, startup time and failure recovery against the current Python worker.
9. Promote components only after CI, security review, rollback tests and deployment evidence.

## Operational requirements

- Default paid spend remains $0; do not enable paid hosting, APIs or subscriptions without explicit approval.
- No secrets in source control, build logs, prompts or artifacts.
- No agent receives master credentials or unrestricted host access.
- Community compute is opt-in, pending until consent and policy checks complete, and immediately revocable.
- Scheduled jobs are best-effort wakeups unless a verified persistent host and durable scheduler are configured.
- Android background execution remains subject to OS lifecycle limits; do not claim guaranteed 24/7 execution from a phone.
- Production deployment, data deletion, payment movement, payout changes, legal commitments and permission grants remain approval-gated.

## Acceptance criteria

- Rust and Python implementations accept/reject identical protocol fixtures.
- Rust worker builds as part of the workspace and authenticates only with a provisioned machine token.
- Worker completes only its explicitly implemented `worker_health_check` task with an empty object payload; unknown task types and unexpected payloads fail closed.
- Worker API responses are bounded to 72 KiB before JSON parsing.
- A Linux service template applies restart and resource policies; SIGINT/SIGTERM shutdown releases a live in-flight lease without consuming an attempt, or safely expires it if the backend is unreachable.
- Unknown schema versions and unknown task kinds fail closed.
- Payload, concurrency, CPU, memory, disk and runtime limits are enforced.
- Duplicate delivery is idempotent; expired leases cannot complete work.
- Kill switch, revocation and cancellation are tested.
- Existing SQLite data remains intact and rollback is documented.
- CI passes on pull requests; deployment and device status are separately verified.
