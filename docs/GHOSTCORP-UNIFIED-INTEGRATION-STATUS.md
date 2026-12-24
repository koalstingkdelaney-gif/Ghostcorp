# GhostCorp unified integration status

Last verified: 2026-12-24
Purpose: reconnect the existing GhostCorp projects through shared services without replacing the established backend, website, Android client, or VR client.

## Product direction

GhostCorp is one governed operating system with multiple clients, not a pile of independent apps:
- GhostCorp backend / System Hub: identity, installation registry, service APIs, authorization, audit, durable state, capability registry.
- Spectre Android: primary mobile command center and owner control surface.
- ghostcorpnet-site: public website, owner/admin surfaces, and web/VR entry points.
- Jarvis: conversational orchestrator and user-approved action interface.
- AI Hive / GHOSTMIND: resource-aware, sandboxed specialist-agent scheduler.
- Maps and public-safety intelligence: lawful public/open data and user-consented device location.
- VR universe: a client of the same identity, business, agent, and spatial services.
- Business operations: customer workflows, accounting ledger, treasury, communications, and approval gates.

No client may invent its own copy of identity, permissions, business records, agent state, or service status. Shared capabilities must be exposed through authenticated, versioned backend contracts and rendered consistently by each client.

## Verified repository state

### Spectre update pipeline PR #104
- PR: https://github.com/koalstingkdelaney-gif/Ghostcorp/pull/104
- State: open, draft; base branch is `spectre/command-center-redesign`.
- Changes: Android build workflow, Gradle release-signing configuration, Android README, and this update/integration documentation.
- Latest verified workflow run: https://github.com/koalstingkdelaney-gif/Ghostcorp/actions/runs/51577893873
- Result: unit tests and debug APK build succeeded; checksum created; preview artifact uploaded.
- Artifact: `ghostcorp-spectre-preview-fd35e53d20a9b3cdb493473de8a044359c3470e5`, about 10.47 MB, SHA-256 `a33bf25e3776f97c7a6258bdbba416b961decd0676ebc3618d9d4969c1e022be`. It expires 2027-01-07.
- Release-signing preparation succeeded, but signed release build and release artifact steps were skipped because release secrets were not configured in that run.
- This is a successful preview build, not a production-signed APK, not an app-store release, and not proof of installation on the Galaxy A16 5G.

### Existing Spectre backend integration PR #58
- PR: https://github.com/koalstingkdelaney-gif/Ghostcorp/pull/58
- State: open, draft; base branch is `main`.
- It changes 20 files, including the same Android workflow, README, Gradle build, manifest, MainActivity, enrollment, note storage, backend health worker, and backend System Hub.
- It overlaps PR #104 on the Android workflow, README, and Gradle build. Do not merge either branch blindly or overwrite the newer work. Reconcile the native source and backend contracts, then produce one reviewable Android integration change.
- The branch includes consent-based installation enrollment, encrypted local installation credentials, local notes, and backend health checks, but the current Android UI still reports backend/Jarvis/Maps/Hive connections as disconnected until deployed endpoints and clients are wired and verified.
- Backend health/enrollment code is not proof that the production service is deployed or reachable.

### Capability registry PR #79
- PR: https://github.com/koalstingkdelaney-gif/Ghostcorp/pull/79
- State: open, draft; base branch is `main`.
- Scope is separate: `app/platform_registry.py` and its tests.
- Registry is a consent-based record of capabilities and opt-in compute contributors. New contributors are pending review and restricted to public build/test or synthetic benchmark workloads. It is not a live distributed worker fleet.
- Keep it separate from the Android merge unless an explicit API contract requires a coordinated change. Verify CI and reconcile the registry status vocabulary with the central capability dashboard before merge.

## Current capability truth

| Area | Verified state | Missing integration / acceptance |
|---|---|---|
| Spectre shell | Native Android Kotlin/Compose app with Home, Jarvis, Maps, Radar, Hive, Camera and Device sections | Complete in-app workflows and accessibility/device qualification |
| Device enrollment | Consent-based one-use pairing flow and Android Keystore-backed installation credential code exist | Production HTTPS endpoint, owner pairing UI/API, live enrollment and revocation test |
| Backend health | Client worker and health-check integration exist | Deployed health endpoint, uptime monitoring, authenticated API contract tests |
| Update delivery | CI preview build, unit-test task, checksum and artifact upload verified | Stable production signing identity/secrets; signed manifest publisher; pinned-key verifier; in-app Update Center; signed content staging/rollback; push notification registration/sender; physical update-over-install test |
| Jarvis | UI and local speech-to-text voice-note path exist | Authenticated conversation API, real orchestration, action router, audit trail and service permissions |
| Hey Jarvis | Product requirement and Android implementation design documented | VoiceInteractionService/assistant-role qualification on the A16; supported hotword path or visible foreground-listening fallback; notification, battery, reboot and force-stop tests |
| Calls and SMS | Product requirement documented | Contact picker, dialer/SMS composer, clear recipient/content confirmation, permission/role handling and result reporting |
| Maps | Local location request UI exists | Authenticated map provider, tiles/search/routing, public-data layers, cache and source attribution |
| Public-safety radar | Public directory link and explanatory UI exist | Location-to-feed matching, validated public source metadata, freshness/coverage and incident ingestion; no private/encrypted feed access |
| Camera | Permission-gated local preview UI exists | Any further analytics must be explicit, on-device where practical, privacy-preserving and separately tested |
| AI Hive / GHOSTMIND | Logical division and governance target are documented | Scheduler, model routing, isolated workspaces, bounded jobs, durable queue workers, vector/knowledge memory, audit, pause/resume and measured capacity |
| Distributed compute | Contributor registry design and tests are in PR #79 | Owner-approved nodes, secure worker runtime, signed task packages, isolation, quotas, heartbeat, revocation and recovery; no claim of a live worker fleet |
| Business OS | Governance, federated treasury and operating requirements documented | Authenticated customer/accounting ledger, reconciled payment events, consented payout rails, approval policy and audited revenue workflows |
| Website / VR | Existing website and VR repositories/clients are the intended surfaces | Shared auth/API contracts, deployment health, synchronized business/agent state and verified Quest 3 operation |
| 24/7 operations | Scheduled operator routines exist | They must execute bounded, observable work against live connected services; schedules are not evidence of a persistent compute fleet |

## Shared contracts to converge on

1. **Identity and device trust:** owner identity, device installation identity, scoped service tokens, enrollment/revocation, consent and audit.
2. **Capability registry:** stable capability IDs, status enum, owner, client availability, backend dependency, health timestamp, evidence link and blocker.
3. **Jarvis command envelope:** request ID, actor, client, intent, target, scope, risk class, required approval, idempotency key, execution result and audit reference.
4. **Agent job envelope:** job ID, agent role, approved tool scopes, workspace ID, input/output references, resource budget, deadline, retry policy, cancellation and provenance.
5. **Business event ledger:** immutable event ID, customer/business entity, currency/amount, provider reference, idempotency key, reconciliation status and payout approval.
6. **Map/intelligence record:** source, licence/terms, geographic/time scope, observed time, received time, confidence, provenance and retention policy.
7. **Release manifest:** channel, monotonic sequence, minimum app version, signed content bundle metadata, compatibility, expiry, release notes and rollback target.

All contracts must be versioned, schema-validated, authenticated, documented, and covered by server/client contract tests. Client UIs must show actual service state from the registry/health API rather than hard-coded connected labels.

## Integration order

### P0 - Stabilize the source of truth
- Preserve current backend, website and Android architecture.
- Reconcile PR #58's native Android/backend work with PR #104's newer build/update pipeline; remove duplicate or competing workflow definitions.
- Keep PR #79 as a separate capability-registry change and align its status schema.
- Publish one integration map, API contract catalogue and truthful capability status page.
- Run repository-wide tests and CI on the final integrated branch before merging.

### P1 - Make Spectre a reliable in-app client
- Finish device enrollment and authenticated System Hub connection.
- Add a real in-app service connection/status screen with last-success time, retry, diagnostics and offline mode.
- Connect Jarvis chat to the real backend and expose only approved tools.
- Connect Maps to a verified provider and public-source catalogue.
- Connect Hive to actual queue/worker status; show capacity and jobs only when measured.
- Keep first-party workflows inside Spectre. External OS consent or system-owned installation confirmation is the only expected interruption.

### P2 - Close the update loop
- Configure the owner's existing long-lived release keystore in protected CI secrets; never rotate/create a replacement signing identity for convenience.
- Implement and deploy the signed manifest endpoint and publisher.
- Ship the in-app verifier, Update Center, content staging, health check, rollback and release history.
- Add Firebase Cloud Messaging or another verified push channel for update notifications, with a background periodic check fallback.
- Test a content update and native update-over-existing-install on the physical Galaxy A16 5G. Keep local notes, enrollment, settings and data.
- A conversation is a requirements source; repository commits and tests are the build source. Chat text or generated code is never executed directly on the phone.

### P3 - Safe hands-free Jarvis
- Implement the Android assistant role / VoiceInteractionService path where the device supports it.
- If always-on hotword is unavailable, use a visible, user-started foreground listening mode with persistent notification and stop control.
- Open search in Spectre by default. Calls and texts must show the recipient and exact action and require confirmation before handing off to the system dialer/SMS composer.
- Never claim background listening or a completed call/message unless device and service state confirm it.

### P4 - Real Hive and business operations
- Configure durable queue workers and persistence before describing the Hive as running.
- Start with a small measured worker pool and sandbox; scale only against available compute, model throughput, queue latency and budget.
- Connect the ledger, customer workflows, communications and treasury through event-driven, idempotent APIs and explicit approvals.
- No autonomous payment, payout, identity, or irreversible business action without the relevant approval and audit controls.

### P5 - Website and VR convergence
- Use the same owner identity, capability registry, business ledger, agent/job state and map/intelligence APIs.
- Keep private owner operations separate from public community experiences.
- Verify the web client and Quest 3 client against shared API contracts and real deployment health.

## Release and autonomy policy

- Every substantive GhostCorp conversation becomes a tracked product/engineering input with acceptance criteria and a status: captured, planned, implemented, tested, released, blocked.
- Safe, reversible repository changes and CI builds may proceed automatically within existing permissions.
- Sensitive changes to permissions, authentication, secrets, money movement, customer communication, device actions, production releases or destructive data require explicit owner authorization and audit.
- No paid infrastructure or new spend without explicit authorization. Free-first development remains the default.
- No bypass of Android, Google, service-provider, privacy, licence, or security controls.
- Do not label a capability operational until the end-to-end test and live service evidence exist.
- Each release must include source commit, test results, artifact digest, signing identity, manifest sequence, rollout result and rollback result.
- Never ask the owner to uninstall/reinstall for routine updates. Native package replacement must preserve app ID and signing identity and use the supported Android update flow.

## Immediate next actions

1. Reconcile PR #58 and #104 because their Android build files overlap and their base branches differ.
2. Keep PR #79 separate; verify tests and merge status independently.
3. Complete System Hub backend deployment and Android enrollment end-to-end.
4. Implement the actual signed update manifest/client/notification path; current CI only creates preview APK artifacts.
5. Wire Jarvis and Hive to the same authenticated command/job APIs.
6. Connect Maps and public-safety sources through provenance-aware adapters.
7. Add shared capability status and health reporting to Spectre, website and VR.
8. Run A16 and Quest 3 acceptance tests before calling the system operational.

This file is a consolidation baseline, not a claim that the listed blockers have already been completed.
