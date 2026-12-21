# Always-on GhostCorp runtime and app integration

Status: architecture decision and integration contract. This document is not evidence of a deployed worker, an installed APK, or 24/7 uptime.

## Non-negotiable operating model

The Android app, website, and Quest client are control surfaces. They are not the runtime host. Closing the APK, losing mobile signal, rebooting the phone, or powering the phone off must not stop cloud-side jobs.

The always-on path is:

1. A hosted GhostCorp API and durable database hold task state, policy, audit records, orders, and runtime status.
2. A separately supervised cloud worker claims only authorized tasks from the existing durable queue, executes bounded handlers, renews leases, and reports results.
3. A scheduler or queue trigger wakes eligible work. It must be hosted independently of the Android process.
4. The Android APK and website authenticate as owner clients, submit commands, show state, and receive notifications. They must not be required to remain connected for work to continue.
5. Quest/VR is another client of the same authorized APIs; it is not the source of truth for business state.

## Existing implementation that can be reused

- FastAPI backend and owner authentication in `app/main.py` / `app/owner_auth.py`.
- Durable idempotent task queue and lease/retry handling in `app/agent_runtime.py`.
- Existing scheduler adapters and scoped expiring trigger credentials described in `docs/SCHEDULED-TRIGGERS.md`.
- Global pause and zero-dollar default spend governor.
- Product drafts, owner decisions, authenticated read-only Gumroad catalog, and provider-listing association.
- Rust worker currently supports only the `worker_health_check` task type. It is not yet a general business-agent executor.

## App contract

The APK should be a thin, reconnectable client. It should:
- use the existing owner sign-in flow and short-lived sessions;
- read server-side health, queue, job, product, and commerce status through authenticated APIs;
- enqueue a command once with a stable idempotency key, then poll or subscribe for its server-side status;
- display last successful server heartbeat, last completed job, queued/failed/dead-letter counts, pause state, and deployment health;
- cache only non-sensitive display state and clearly mark stale/offline data;
- never store provider secrets, payout credentials, machine tokens, or raw bank/Cash App details;
- never claim a task ran merely because a local button was tapped.

If the phone is offline, the cloud runtime continues. Commands created while offline may be queued locally only if the app clearly labels them as unsent and safely deduplicates them when connectivity returns.

## Required cloud deployment

A real 24/7 service needs a supported always-on host, durable persistent storage or a production database, supervised API and worker processes, secure secret injection, TLS, backups, monitoring, restart policy, and alerting. GitHub Actions scheduled workflows are suitable for bounded periodic maintenance, not a continuously running service. A Git repository or a static website does not provide compute by itself.

SQLite is currently used by several modules. Do not run multiple independent replicas against a local SQLite file. Before multi-instance production, migrate authoritative state to a shared supported database and test migrations, transaction isolation, backups, restore, and queue concurrency.

## Safety and money controls

- Keep the default spend cap at zero until explicitly configured after revenue and provider onboarding.
- Keep external messaging, publishing, checkout, refunds, and payouts disabled until each provider flow is implemented and tested.
- Require owner approval for irreversible or regulated actions; agents cannot grant themselves capabilities.
- Record immutable audit events, provider references, currency and raw amount units, fees, refunds, disputes, settlement, and payout status separately.
- Treat payout as complete only after provider confirmation and destination-side deposit reconciliation.
- Keep a global pause/kill switch available from the owner app and server operations.

## Acceptance tests before calling it always-on

1. Stop/uninstall the APK and confirm queued cloud jobs continue to complete.
2. Power off the phone and confirm worker heartbeats and scheduled jobs continue.
3. Restart the API and worker; verify durable queue state, leases, retries, and idempotency.
4. Disconnect/reconnect the phone; verify it shows stale state offline and converges after reconnect.
5. Exercise pause, spend cap, revoked credentials, expired sessions, and denied capabilities.
6. Restore a database backup and verify task, audit, and commerce records.
7. Run a sustained multi-day uptime test with alerts for missed heartbeats, growing queue age, worker crashes, and storage pressure.
8. Verify real checkout, settlement, refunds, and payouts in provider sandbox before any live-money activation.

## Current verified state

The backend CI workflow for commit `2c380c4883d4e91b41e9cd452a437bc5f1c116a4` completed successfully, including dependency audit, backend tests, Rust worker tests, and Meshtastic contract tests. This verifies the tested code revision only. It does not establish an app integration, cloud host, persistent production database, running worker, scheduled production trigger, APK build, or 24/7 service.

The site repository could not be read in this session, so no site or APK source files were changed. The next implementation step is to inspect the current site/APK repository and connect its owner dashboard to these backend APIs, then provision and verify the cloud API, shared database, scheduler, and supervised worker.
