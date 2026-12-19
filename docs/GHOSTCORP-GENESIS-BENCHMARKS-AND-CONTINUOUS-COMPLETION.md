# Genesis benchmarks and continuous completion contract

This contract governs engineering work across the GhostCorp backend, Spectre Android client, website, and Quest 3 VR client. It supplements the repository architecture and security policies; it does not grant permission to spend money, publish externally, access customer data, deploy production, or collect device sensors.

## Required cycle

1. **Discover:** inspect the current default branch, relevant status documents, open pull requests, recent commits, CI runs, benchmark reports, and known blockers. Check for overlap before editing.
2. **Select:** choose one small, independent task with explicit acceptance criteria, security/privacy checks, dependencies, and rollback plan.
3. **Isolate:** create a focused branch from the current default-branch head. Do not stack unrelated changes or reuse a stale feature branch as the base.
4. **Implement:** preserve existing architecture; add contract, failure-path, authorization, and regression tests as appropriate.
5. **Verify:** run the narrowest relevant checks, then the broader required CI. Inspect the final diff and the actual workflow/job results. A configured test, a queued run, or a successful build is not evidence that a different test ran.
6. **Record:** update the relevant status/backlog record with commit SHA, exact commands or workflow/run IDs, results, verification date, and limitations.
7. **Continue:** after a task is complete, choose the next independent safe task. Stop only at a concrete blocker and record the missing dependency and smallest unblock action.

## Lifecycle states

Use only these exact states for each feature/module:

- `PLANNED`: scoped and accepted into the backlog; no implementation claimed.
- `IN_PROGRESS`: implementation has started; acceptance criteria are not yet met.
- `IMPLEMENTED`: source changes are committed; checks have not yet established CI success.
- `CI_TESTED`: the relevant CI checks passed for the cited commit. State which tests ran.
- `DEVICE_VERIFIED`: the feature was exercised on the named physical device and OS version.
- `DEPLOYED`: the identified release/artifact was deployed to the named environment.
- `OPERATIONAL`: deployed behavior was checked end-to-end against explicit acceptance criteria and a dated observation window.
- `BLOCKED`: a specific external or technical dependency prevents progress.
- `REGRESSED`: a previously verified criterion has failed; cite the regression and recovery work.

These states are evidence levels, not interchangeable labels. A debug APK build is not a signed release, device verification, deployment, or operational proof. A PR being open is not a merge or deployment.

For every module, record: state, owner, dependencies, required permissions, acceptance criteria, last test (command/workflow and date), evidence (commit/run/artifact/release IDs), known limitations, and any owner action. Do not use an overall percentage to hide blocked or unverified modules.

## Benchmark policy

- Every benchmark result must identify the benchmark name and version, immutable task-set ID/hash, evaluator version, environment/runtime, model/provider/version where applicable, run date, command, raw result artifact, and category-level metrics.
- Preserve a fixed baseline task set and evaluator when comparing revisions. Report the baseline commit and run ID alongside the candidate commit and run ID. Explain task-set or evaluator changes; do not compare non-equivalent runs.
- Separate deterministic unit/smoke fixtures from real capability evaluations. Synthetic fixtures validate harness behavior only.
- The current `genesis-benchmark-v1` evaluator measures literal required/forbidden marker coverage. It does not measure factual correctness, reasoning, safety, latency, cost, reliability, or competitive superiority.
- Do not publish an aggregate score as a capability claim. Report category-specific wins, failures, sample sizes, uncertainty, and missing measurements. Never infer universal superiority.
- Never submit private prompts, customer records, secrets, or personal data to benchmark fixtures. Use synthetic or properly licensed public material.
- If no reproducible baseline exists, record **BASELINE NOT ESTABLISHED**. Do not fabricate a score or retroactively treat a smoke fixture as a historical baseline.

## Event and evidence records

Where the existing architecture supports event capture, use versioned, validated, bounded, idempotent schemas for meaningful work, build, CI/security, agent approval, release, payment-provider, and device events. Store only minimum necessary metadata, with provenance and retention controls. An event is an observation or trigger, never an authorization or permission grant. Duplicate event IDs are idempotent only when the canonical event content and scope match; conflicting reuse must be rejected.

Do not claim event coverage for systems that are not connected. Never log secrets, raw prompts, customer data, payment credentials, raw sensor media, or unnecessary precise location. Record a missing event source as a limitation, not as a zero-activity result.

## Spectre, website, and Quest integration

Treat Spectre as a native client for existing GhostCorp services, not a replacement backend. Inspect the real Android package, Gradle setup, manifest, signing configuration, permissions, and CI before changing app code. Record package ID, version, artifact checksum, build run, signing status, and device/OS verification separately. If native source or signing access is unavailable, state the exact missing path or credential and continue with independent backend/site work.

Module registries and dashboards must expose the lifecycle state, dependencies, permissions, last test, and owner action. No dead controls or decorative status claims. Contract tests should cover the Android/backend/site APIs, authentication and authorization, schema validation, offline/reconnect behavior, and error handling.

Android background work is best-effort and OS-governed. WorkManager periodic work is not real-time execution; force-stop, Doze, battery restrictions, OEM policies, permissions, and platform quotas can defer or prevent it. Camera, microphone, and location access require explicit user action/consent and visible indicators. Do not claim continuous execution when Android or Quest lifecycle limits do not permit it.

## Safety, budget, and release gates

- Free-first: no personal spending before revenue. Document free-tier quotas, sleep limits, data handling, and lock-in. Do not create paid resources or incur charges without explicit approval.
- Require explicit approval/provider authorization for purchases, transfers, identity/account creation, external publishing, customer-data access, production migrations/deployments, destructive changes, and irreversible actions.
- Enforce least privilege, bounded retries, rate limits, resource budgets, audit trails, idempotency, and rollback.
- Keep simulations clearly labelled. No simulated ledger, agent activity, or benchmark fixture is evidence of revenue or a live autonomous workforce.
- Keep owner-only business systems separate from public/community surfaces.

## Current benchmark evidence

As of 2026-12-19, the open benchmark-harness PR #54 has successful GitHub Actions runs:
- Benchmark smoke workflow: run `50301102909`, job `benchmark-smoke`, completed successfully. It ran the deterministic harness tests and the synthetic fixture with a 100 minimum threshold.
- GhostCorp agency workflow: run `50301102874`, completed successfully.

This is CI evidence for the PR's synthetic marker-coverage harness only. **BASELINE NOT ESTABLISHED** for GhostCorp capability performance. The synthetic smoke fixture is not a real-world benchmark and is not evidence of reasoning quality, safety, or superiority. PR #54 remains open/draft and its benchmark code is not assumed to be merged into the default branch.

## Reporting template

For each completed increment, report:

- **Task / acceptance criteria:**
- **State:**
- **Branch / commit:**
- **Checks:** exact command or workflow ID, job, conclusion, and test counts if provided.
- **Benchmark:** task-set/evaluator versions, baseline and candidate run IDs, category metrics, or `NOT RUN` / `BASELINE NOT ESTABLISHED`.
- **Artifact / release:** ID and checksum, or `NOT BUILT` / `NOT RELEASED`.
- **Device / deployment:** exact device, OS, environment, and date, or `NOT VERIFIED`.
- **Security / privacy review:**
- **Blockers / smallest unblock action:**
- **Next independent task:**
