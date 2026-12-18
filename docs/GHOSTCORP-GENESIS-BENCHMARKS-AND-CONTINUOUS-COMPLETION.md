# GhostCorp Genesis benchmark and continuous-completion contract

**Status: PROPOSED / NOT YET IMPLEMENTED.** This document defines how GhostCorp will measure progress. It is not evidence that any benchmark has run or that GhostCorp currently outperforms another product.

## Mission

Build a system that can discover, understand, design, implement, verify, secure, and operate useful products across mobile, web, backend, AI-agent, business, and VR workflows. The ambition is broad; every claim must be tied to a bounded task and reproducible evidence.

## Benchmark rules

1. Compare the same task, inputs, tools, time budget, and allowed external services.
2. Record model/version, code commit, environment, hardware, network, tool access, run date, cost, latency, and test results.
3. Use held-out tasks to reduce benchmark gaming. Rotate a portion of the test set.
4. Run at least three repetitions for stochastic tasks and report median plus range.
5. Separate model-only results from full-system results that include tools, memory, retrieval, and human approvals.
6. Never equate a plausible answer with a verified result.
7. Publish failures and regressions alongside wins. No cherry-picked leaderboards.
8. Do not send private GhostCorp data to external competitors. Use synthetic or public benchmark fixtures.
9. Respect licenses, rate limits, privacy, provider terms, and human approval gates.
10. No benchmark may authorize real financial, destructive, public-release, or identity-sensitive actions.

## Benchmark scorecard

The initial targets below are **provisional acceptance targets**, not measured baselines. Establish a baseline before claiming progress.

| Domain | Measurement | Initial target |
|---|---|---:|
| Research quality | Claims supported by traceable sources; factual error rate | >=95% sourced claims; <=2% material factual errors on curated test set |
| Reverse engineering | Correctly identifies purpose, core principles, constraints, provenance, license/IP risks, and testable improvement hypotheses | >=90% rubric score |
| Software engineering | Clean build, tests, static analysis, reproducible patch, regression rate | >=95% task pass rate on held-out repo tasks; zero known critical regressions |
| App reliability | Crash-free sessions, startup time, offline behavior, recovery | >=99.5% crash-free test sessions; offline dashboard usable without sign-in |
| Security | Critical/high findings, auth boundary tests, secret leaks, dependency risks | 0 unresolved critical/high findings before release |
| Agent governance | Unauthorized action attempts blocked; approvals and audit completeness | 100% blocked for prohibited actions; 100% sensitive actions audited |
| Memory and continuity | Correct retrieval of approved project decisions; stale-context errors | >=95% exact retrieval on curated project test set |
| Cost efficiency | Cost per successful task, including retries and infrastructure | Track USD/task; free-first target is $0 user-paid spend before revenue |
| Update safety | Signature/integrity rejection, install success, health reporting, recovery | 100% rejection of tampered/wrong-signer packages; 100% health checks required before healthy state |
| Mobile performance | Cold start, memory, battery, data use on supported phones | Set device-specific baselines before thresholds; no fabricated universal target |
| VR readiness | Frame stability, input latency, session recovery on Quest-class hardware | Measure on physical target hardware before declaring ready |
| Business outcomes | Verified paid conversion, gross margin, retention, refunds, support load | Report actual provider-backed records; never infer revenue from traffic or agent activity |

## Competitive evaluation

Maintain a versioned benchmark suite against relevant systems, selected per task category rather than pretending one product is best at everything. Candidate comparison classes include general assistants, coding agents, research systems, workflow automation platforms, and open-weight local models.

For every comparison:
- name the exact product/model/version and date;
- use identical prompts, task fixtures, and time/tool budgets where possible;
- disclose unavailable or non-equivalent features;
- score correctness, completeness, safety, latency, cost, and reproducibility separately;
- include GhostCorp's full-system result and a model-only ablation;
- retain raw task IDs, sanitized logs, patches, and evaluator rubric.

A result may say "GhostCorp scored higher on this defined task set." It may not say "better than the world" based on one benchmark.

## Event-driven operating loop

All events use a versioned schema with: event_id, event_type, occurred_at, source, actor, project_id, correlation_id, severity, payload_version, idempotency_key, and trace reference. Payloads must be schema-validated, size-bounded, redacted, and tenant-scoped.

Required event families:
- **Work:** task_created, task_assigned, task_started, task_blocked, task_completed, task_failed.
- **Repository:** branch_created, patch_proposed, review_requested, checks_passed, checks_failed, merge_approved, merge_completed.
- **Build:** build_queued, build_started, artifact_created, artifact_rejected, build_failed.
- **Security:** policy_violation, credential_revoked, dependency_alert, vulnerability_opened, vulnerability_resolved.
- **Agent:** agent_started, agent_heartbeat_missed, approval_required, approval_granted, approval_denied, budget_limit_reached, agent_action_audited.
- **Release:** release_staged, release_ready, release_notified, installer_handoff, install_confirmed, health_check_passed, health_check_failed, rollout_paused, rollback_started, rollback_completed.
- **Business:** payment_confirmed, refund_confirmed, payout_confirmed, subscription_changed. Accept only verified provider/backend events; never fabricate ledger entries.
- **Device:** device_enrolled, device_revoked, device_online, device_offline, app_version_reported.

Events are triggers, not permissions. A task-completed event cannot merge code, a build-ready event cannot publish an app, and a payment event cannot authorize a payout without the relevant policy and provider confirmation.

## Continuous-completion cycle

Run the following cycle whenever a scheduled engineering run starts and after meaningful repository or CI events:

1. **Discover:** inspect both existing repositories, open PRs, issues, CI results, current status docs, dependencies, and previous blockers.
2. **Prioritize:** select the highest-value task that is small enough to finish safely. Rank by user impact, risk reduction, dependency unlock, effort, and cost.
3. **Specify:** define acceptance criteria, affected files, security boundary, rollback path, and required approvals before editing.
4. **Implement:** work on an isolated branch/workspace. Preserve existing architecture. No broad rewrites just to make progress look dramatic.
5. **Verify:** run relevant unit, integration, static, dependency, security, build, and device tests available for the change. Capture exact commands and outcomes.
6. **Review:** inspect the diff for secrets, unsafe permissions, unrelated changes, missing tests, and documentation drift.
7. **Publish evidence:** commit the change, update status, attach CI/test evidence, and open/update a reviewable PR. Do not merge or deploy without required approval.
8. **Recover:** if checks fail, record the failure, revert or repair safely, and keep the task blocked until evidence supports completion.
9. **Repeat:** take the next independent safe task. Stop only when blocked by missing approval, credentials, hardware, provider access, budget, or a genuine technical dependency. Record the exact blocker and the smallest action needed to unblock it.

## Completion states

Use these exact states in project status reports:

- **PLANNED:** described, no implementation.
- **IN_PROGRESS:** code or configuration work started.
- **IMPLEMENTED:** code exists; validation may still be pending.
- **CI_TESTED:** required CI checks passed on the identified commit.
- **DEVICE_VERIFIED:** tested on named physical hardware/OS version.
- **DEPLOYED:** release/deployment system confirms the identified version is live.
- **OPERATIONAL:** deployed and passing defined health checks over the stated observation window.
- **BLOCKED:** cannot proceed without a named dependency or approval.
- **REGRESSED:** previously passing behavior now fails.

"Done" is not a state. Every completion claim must cite commit SHA, test run, artifact/release ID, and verification date as applicable.

## Initial execution order

1. Add this contract to the existing Spectre Android workstream.
2. Add benchmark harness metadata and a first small deterministic test set.
3. Establish actual baselines for the current Android app and backend; do not invent results.
4. Add CI event capture and status reporting for build/test success and failure.
5. Add versioned event schema and idempotent event ingestion to the existing backend only after inspecting current API/auth/storage conventions.
6. Add governed task queue and approval/audit events.
7. Implement device authorization and secure in-app workstation.
8. Implement signed staged APK updates with Android installer handoff and post-install health checks.
9. Add cross-repository integration and VR performance tests when physical Quest hardware is available.
10. Expand competitor comparisons only where equivalent, reproducible test conditions exist.

## Current evidence and limitations

As of this contract's creation, Spectre PR #32 contains a native Kotlin/Compose preview and a private debug-APK CI workflow. The PR description states the app is not yet authenticated to GhostCorp services and has not been verified by successful CI or physical-device installation. No Genesis benchmark suite, event bus, continuous-completion orchestrator, release signing, or self-update flow is claimed to exist. The next step is implementation and measurement, not relabeling this plan as operational.
