# Spectre in-app workstation and update lifecycle

## Product objective

GhostCorp Spectre is the phone-first control plane for developing and operating GhostCorp. The owner should be able to continue business operations and app development from inside the installed APK, without needing a desktop computer for routine work.

This is a staged capability target, not a claim that the current 0.2.0 preview already contains these features.

## In-app workstation

The app should provide authenticated, owner-scoped workspaces for:
- Business operations: business status, approved agent activity, task queue, service health, audit history, and revenue/payment summaries from verified backend records.
- Project development: browse repositories and files, edit permitted files, create branches, inspect diffs, run bounded tests/build jobs on the backend, review logs and artifacts, and open pull requests.
- Agent operations: assign work to governed agents, inspect plans/results, enforce least-privilege capabilities, approval gates, budgets, and audit trails.
- Release management: inspect build provenance, test reports, signing status, version history, staged rollout, health, and rollback eligibility.
- Device operations: inspect the enrolled phone and other explicitly authorized GhostCorp nodes, their app versions, and connectivity.

The APK is a secure client, not a compiler or always-on server. Resource-intensive builds and backend jobs run in existing GhostCorp infrastructure or CI workers. The app submits jobs and displays their progress/results. Do not claim that a phone can host or continuously run the whole business when Android may suspend or terminate it.

## Editing and execution safeguards

- Use existing repositories, architecture, branch protections, and CI; do not create replacement projects.
- All edits are attributable to the owner or a specifically authorized agent and are recorded in an audit trail.
- Show diffs before merge. Protect main, require checks, and keep deployment and publication as separate owner-approved actions.
- Execute builds/tests in isolated, resource-limited workers with timeouts, bounded logs/artifacts, and no implicit access to production secrets.
- Never expose GitHub tokens, backend admin tokens, signing keys, provider credentials, or other long-lived secrets to the APK or agent prompts. Use short-lived, scoped, revocable device credentials and server-side secret storage.
- Destructive changes, production migrations, financial actions, public releases, and permission expansion require explicit owner approval.
- Preserve a recoverable last-known-good revision and release artifact.

## Update lifecycle

The desired owner experience is: the app prepares and validates an update; the backend confirms it is ready; Spectre notifies the user; the user closes or exits the app; Android completes the authorized installation; the updated app launches and reports its installed version.

Implement this as a safe state machine:

1. BUILDING: backend/CI builds from an identified commit and records build provenance.
2. VALIDATING: run unit tests, static checks, dependency/security checks, APK package/version checks, and install/launch smoke tests on supported test devices.
3. SIGNED: sign with the protected release key in a controlled signing service or protected CI secret context. Never put signing keys in the repository or APK.
4. STAGED: publish the immutable APK, checksum, signature/provenance, version code/name, minimum supported version, release notes, and rollback target to a private update manifest.
5. READY: backend reports the release as ready only after all required checks and signature verification pass.
6. NOTIFIED: app receives an authenticated update notice and shows version, size, release notes, and validation status.
7. INSTALL_PENDING_USER: Android's supported package installer or managed-device update mechanism is invoked. On ordinary unmanaged Android, user approval may be required; closing the app alone does not grant installation authority.
8. INSTALLED: on next launch, app verifies its package version/signature and reports installed version and release ID to the backend.
9. HEALTH_CHECK: app performs bounded startup checks and reports healthy only after they pass.
10. ROLLED_BACK / RECOVERY: if installation or startup verification fails, keep the prior working install where Android permits, mark the release failed, stop further rollout, and offer the last-known-good signed package through the supported installer.

Never tell the app to install merely because a backend job started or a notification was sent. Installation is permitted only for a fully validated, signed, integrity-checked package matching the expected application ID and signing certificate. The backend cannot remotely force an ordinary Android device to silently replace its APK.

## Android platform constraint

For a normally installed consumer APK, Android controls package installation. The app can download and verify an update, launch the system package installer, and resume after installation, but generally cannot silently install or restart itself. Silent/managed updates require an eligible managed-device/device-owner deployment model and explicit device provisioning. Do not attempt root exploits, accessibility abuse, unknown-source bypasses, or hidden installation.

The user's preferred close-and-update flow should therefore be implemented as: notify when READY; user exits; on next app open (or an Android-supported install handoff where available), present/continue the system-approved installer; after successful install, launch and report health. A fully automatic silent restart is not a supported promise for an ordinary APK.

## Backend contract

Use the existing FastAPI backend and existing authentication/storage conventions. Before coding endpoints, inspect current API routers, migrations, job queue, audit log, auth/session design, and deployment. Add only the smallest compatible additions.

Expected authenticated operations (names illustrative, not existing endpoints):
- create development job / retrieve job status and bounded logs;
- list authorized projects and branch/file metadata;
- submit edits and diff;
- request CI build and retrieve immutable artifact metadata;
- retrieve staged update manifest;
- acknowledge update notification;
- report installed version and health;
- pause rollout / revoke a staged release.

All operations must enforce per-device authorization, owner role, scopes, rate limits, tenant isolation, CSRF protections for browser flows, replay resistance, and audit logging. Device credentials must be per-install, short-lived/rotatable, and revocable. The APK must not contain a deployment admin token.

## Acceptance criteria

- Fresh install can open local/offline UI without external identity-provider sign-in; online owner operations use GhostCorp's own explicit device authorization.
- Owner can view business/project status and submit a bounded backend build/test job from the APK.
- File edits show a diff and are committed to a non-protected branch; no silent direct push to production.
- Backend exposes a staged update only after all configured validations and signing checks pass.
- Tampered, unsigned, wrong-app-ID, wrong-certificate, downgraded, or revoked packages are rejected.
- Ordinary Android installation uses the supported user-approved flow; no claim of silent self-install.
- After installation, app reports exact installed version/release ID and passes startup health checks.
- Failed update does not mark the release healthy; rollout pauses and recovery instructions/artifact are available.
- Tests cover revoked devices, unauthorized project access, secret redaction, audit events, failed builds, corrupted artifacts, interrupted downloads, installer cancellation, app restart, and rollback/recovery.
- Physical-device tests verify the exact installation/update behavior on supported Android versions before calling it production-ready.

## Current implementation status

As of this document update, PR #32 contains the native Kotlin/Compose preview and a private debug-APK CI workflow. Device authorization, in-app repository editing/build orchestration, update manifest/API, protected signing, installer handoff, post-install health reporting, and rollback are not implemented or verified. Do not describe this roadmap as shipped functionality.