# Rust adoption plan

**Status:** PR #80 contains an isolated Rust protocol crate, a strict Python wire-contract adapter, bounded queue lease renewal/failure handling, and machine-authenticated FastAPI endpoints for renewing or releasing a task lease. Owner-gated endpoints now rotate and revoke machine credentials; rotation returns the new token once, while the registry stores only its hash. Unit tests verify old-token invalidation after rotation and immediate authentication failure after revocation. The existing Python queue remains authoritative. No Rust worker executable is deployed or connected to production; latest CI for credential lifecycle changes is pending.

## Language boundaries

- **Rust:** bounded worker protocol, node agent, resource accounting, sandbox supervisor and performance-sensitive services where benchmarks justify the added operational cost.
- **Python:** existing FastAPI control plane, SQLite persistence, business workflows, provider adapters and AI orchestration until a measured reason to replace a component exists.
- **Kotlin:** native Android/Spectre application and Android lifecycle/device APIs.
- **TypeScript:** website, owner dashboard and browser-based WebXR/Quest experience.

C and C++ are not required for new components unless a specific platform SDK or dependency requires them. Existing dependencies are not rewritten solely to change languages.

## Integration sequence

1. Establish a versioned JSON protocol and Rust validation library. (Implemented in this branch.)
2. Add Python/Rust parity fixtures for valid, invalid, oversized and unknown-version envelopes. (Python adapter and claim-shape tests are present; cross-language fixture execution remains next.)
3. Expose the existing Python queue through authenticated machine-worker claim/complete endpoints and add bounded lease renewal/failure endpoints. (Claim/complete existed; renewal/failure routes and focused tests are added in this branch.)
4. Add owner-gated machine credential rotation and revocation. (Implemented in this branch; returned tokens are one-time responses and only hashes are persisted.) Add cancellation and cross-language parity fixtures before production worker use.
5. Add a Rust worker executable for allowlisted non-sensitive tasks only. No arbitrary shell execution.
6. Add resource ceilings, sandbox isolation, signed release artifacts, SBOM and dependency/license checks.
7. Benchmark throughput, memory, startup time and failure recovery against the current Python worker.
8. Promote components only after CI, security review, rollback tests and deployment evidence.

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
- Unknown schema versions and unknown task kinds fail closed.
- Payload, concurrency, CPU, memory, disk and runtime limits are enforced.
- Duplicate delivery is idempotent; expired leases cannot complete work.
- Kill switch, revocation and cancellation are tested.
- Existing SQLite data remains intact and rollback is documented.
- CI passes on pull requests; deployment and device status are separately verified.
