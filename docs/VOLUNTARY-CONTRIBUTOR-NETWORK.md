# GhostCorp voluntary contributor network

**Status:** DESIGN SPECIFICATION — not implemented or deployed by this document.

## Decision

GhostCorp may invite as many people as practical to contribute computing capacity, but every machine must be explicitly enrolled by its owner or an authorized administrator. The contributor initiates the invitation or accepts a clearly labeled GhostCorp invitation, installs the signed agent, reviews the workload and resource limits, and affirmatively consents before the node can receive work.

"Use as many contributors as possible" means maximize the number of healthy, compatible, opted-in nodes within their declared limits. It does not mean silently using devices, bypassing provider rules, scraping private device data, or treating a public IP address as permission.

## Contributor journey

1. A public GhostCorp page explains the project, supported platforms, exact workload categories, resource use, data handling, network behavior, risks, rewards (if any), and support contact.
2. A contributor chooses a platform and downloads a versioned, reproducible agent release from an official GhostCorp release page.
3. The agent verifies the release signature and displays a local consent screen before registration. No execution permission is granted by merely visiting the page or downloading the installer.
4. The contributor chooses CPU, memory, storage, bandwidth, active hours, workload categories, and whether the node may run only while idle or plugged in.
5. The contributor accepts a versioned consent record. Registration issues a unique installation identity and short-lived credential; the raw credential is shown once and stored locally using the platform's secure storage.
6. The node communicates outbound over authenticated TLS. It receives only signed, typed, allow-listed jobs. No inbound shell, arbitrary command execution, personal-file access, credential harvesting, or lateral network scanning is permitted.
7. A local tray/status page shows current use, queued work, last contact, pause, revoke, uninstall, and data deletion controls.
8. Withdrawal immediately stops new work, revokes the installation credential, and provides a clear uninstall and local-data cleanup path.

## Scheduler and scale policy

- Enroll as many willing nodes as can be safely supported; do not promise a fixed global node count or uptime.
- Schedule only against fresh heartbeats, valid consent, compatible signed agent versions, and available contributor capacity.
- Enforce the minimum of contributor-selected limits, owner policy limits, and the job's declared limits on both coordinator and node.
- Prefer low-risk, short, resumable, independently verifiable jobs. Reject jobs with undeclared network access, secrets, privileged access, or unbounded resource use.
- Use per-node concurrency limits, global queue backpressure, fair-share scheduling, retry budgets, and circuit breakers.
- Never place private customer data, authentication secrets, payment data, or owner credentials on volunteer nodes. Use synthetic/public inputs or explicitly approved privacy-preserving tasks.
- Verify results and retain provenance without collecting unnecessary device or personal information.
- Show aggregate node counts and coarse regions only where contributors explicitly consent to location reporting. Do not expose home IPs, precise addresses, or individual device locations publicly.
- Do not treat a contributor's machine as a production database, sole backup, payment processor, or trusted authority.

## Trust and abuse controls

- Signed, reproducible agent builds; signed job manifests; version pinning; update rollback.
- Short-lived per-installation credentials, rotation, expiry, owner revocation, and self-removal.
- Strict sandboxing and OS-level resource limits; no privilege escalation.
- Outbound-only control channel; TLS; replay protection; idempotent job IDs.
- No arbitrary code from the coordinator. Jobs use a small typed capability set and immutable input/output contracts.
- Append-only security audit events with secret redaction.
- Contributor pause and withdrawal must work locally even when the coordinator is unavailable.
- Report suspected compromise and quarantine a node; never silently expand permissions.
- Follow applicable laws, provider acceptable-use policies, software licenses, and contributor agreements.

## Rollout gates

1. Complete and test the existing `app/system_hub.py` registration, heartbeat, token rotation/expiry, revocation, and audit lifecycle.
2. Implement the public contributor consent portal with versioned terms and affirmative consent; default is not enrolled.
3. Implement a signed agent release for one platform, with local pause, resource controls, uninstall, and signature verification.
4. Implement typed, allow-listed job manifests and sandboxed execution with CPU, memory, disk, time, and network ceilings.
5. Add fair scheduling, queue backpressure, stale-node exclusion, result verification, and abuse monitoring.
6. Run a small test cohort of explicitly consenting contributors; verify pause, revoke, uninstall, rollback, isolation, and recovery before broad invitations.
7. Expand platform coverage and invitations gradually based on measured reliability, safety, and actual workload demand.

## Current verified repository state

- `app/system_hub.py` contains a consent-gated installation registry with per-installation credentials, heartbeat handling, credential rotation/expiry, and credential lifecycle audit events.
- `docs/ENGINEERING-BACKLOG.md` lists the public contributor consent portal, enforced resource declaration contract, and signed contributor agent release as planned work.
- This document does not create a public portal, publish an installer, enroll any contributor, execute jobs on third-party machines, or deploy a network. Those remain implementation and verification tasks.
