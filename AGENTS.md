# GhostCorp agent engineering rules

These rules apply to every human or AI contributor working in this repository.

## Core rule: smallest correct change

Solve the demonstrated problem with the least code and complexity that preserves correctness, security, compatibility, and maintainability. Do not optimize for a fixed line count. Prefer an existing helper or dependency over a duplicate implementation. Do not add abstractions, configuration, frameworks, or features without a concrete use case.

## Before changing code

1. Read this file, the relevant status/architecture docs, and the code and tests on the exact path being changed.
2. Check open issues and pull requests for overlapping work.
3. State the expected behavior and the failure or gap being addressed.
4. Identify the smallest change and its security/data implications.
5. For a non-trivial feature or architecture change, write a short design and plan before implementation.

## Choose the right method

- Bug or unexpected behavior: reproduce it first; use systematic debugging; identify the root cause before patching.
- Behavior change or bug fix: use test-driven development. Add one focused regression test, verify it fails for the intended reason, make the minimal fix, and verify it passes.
- Review feedback: inspect the actual code and configuration; validate each finding before changing anything. Push back with evidence when a suggestion is incorrect or unnecessary.
- Security-sensitive change: review authentication/authorization, tenant boundaries, input validation, secrets, data exposure, abuse limits, logging, and failure behavior.
- Provider integration: use documented, owner-authorized provider APIs/OAuth or approved connectors. Never collect consumer passwords, bypass MFA, scrape private sessions, or imply a consumer app can be remotely awakened without a supported mechanism.
- Parallel work: split only independent tasks with isolated files/state. Review every returned diff and run the combined test suite before integration.

## Implementation discipline

- Reuse existing architecture, contracts, helpers, and tests.
- Keep functions and modules cohesive; avoid speculative generalization.
- Fail closed for missing identity, permissions, approvals, provider credentials, and spend limits.
- Make external operations idempotent where possible; bound retries, time, storage, concurrency, and cost.
- Preserve auditability and provenance without logging secrets or unnecessary personal data.
- Keep defaults safe and free-first. Never enable paid services or production mutations without the required authorization.
- Update documentation only where behavior, contracts, setup, or operational status actually changed.

## Verification gate

Run the focused test first, then the full relevant test suite and lint/build checks defined by the repository. Inspect exit codes and failures. Add integration or deployment checks only when the required environment is available.

Never claim a fix, test pass, provider connection, deployment, hardware compatibility, autonomous operation, or revenue without fresh evidence for that exact claim. Report what was tested and what remains unverified.

## Completion report

Every task report should state:
- the behavior changed and the files touched;
- the exact verification commands and outcomes;
- remaining limitations or owner actions;
- whether the result is only in a branch, merged, deployed, or verified live.

Keep reports short and factual. Do not confuse a planned capability, a passing unit test, a connected provider, and a completed live workflow.
