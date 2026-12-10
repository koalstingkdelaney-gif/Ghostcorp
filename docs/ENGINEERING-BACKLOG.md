# GhostCorp engineering backlog

**Purpose:** a reviewable, dependency-aware engineering queue that expands the existing 1,200-item capability catalogue toward the 50,000-idea ambition without duplicate filler. Each record is an atomic deliverable with a testable acceptance condition and explicit security check. Catalogue ideas remain PLANNED until implementation, tests and deployment evidence exist.



## P0 execution priority override — 2026-12-10

The immediate delivery order is now explicitly:

1. **System Hub installation security** — issue [#18](https://github.com/koalstingkdelaney-gif/Ghostcorp/issues/18), with credential concurrency hardening and rotation/expiry work in [PR #21](https://github.com/koalstingkdelaney-gif/Ghostcorp/pull/21). Close account ownership, complete lifecycle audit history, signed release verification, revocation/update tests, and deployed verification before declaring installation security complete.
2. **Jarvis mission-to-execution pipeline** — issue [#24](https://github.com/koalstingkdelaney-gif/Ghostcorp/issues/24). Turn the existing durable queue and narrow local-model worker into a tested, policy-gated mission pipeline with isolated execution, typed tools, artifact quarantine, results, cancellation, recovery and owner review. Do not increase agent count before this passes.
3. **Persistent operating backend and worker** — issue [#25](https://github.com/koalstingkdelaney-gif/Ghostcorp/issues/25). The static website's successful Pages deployment is not a backend deployment. Establish authorized persistent hosting, secret storage, owner routing, backups, health monitoring and a supervised worker before claiming operational availability.
4. **Then** resume artifact quarantine/scanning, contributor consent and resource ceilings, VR/Quest end-to-end integration, offline public worlds and idea intake. These depend on the first three gates where applicable.

**Operating definition:** GhostCorp is operational only when the owner can sign in through the live site, see truthful backend/worker health, submit a mission, observe a governed worker execute it, review its evidence/result, pause/revoke it, and recover after restart. A repository, CI run, static website deployment, or simulated dashboard alone does not satisfy this definition.

**Expansion rule:** new agent identities and large agent-count targets remain deferred until the single-agent execution pipeline, isolation boundary, audit trail, resource governor, recovery, and owner kill switch pass end-to-end tests.

## Repository-first execution protocol

This protocol applies to every GhostCorp engineering task and every agent handoff.

1. **Inspect before editing.** Read the latest default-branch state, active feature branches and pull requests, relevant source files, architecture docs, tests, CI workflows, deployment notes, and current status records in both the backend and website/VR repositories.
2. **Search before creating.** Search both repositories for an existing implementation, route, component, schema, integration, migration, or test before adding a new one. Identify the current source of truth and any cross-repository contract.
3. **Extend, don't replace.** Prefer the smallest compatible change to the existing implementation. Do not create a duplicate service, replacement app, parallel data model, or new repository when an existing component can be safely extended.
4. **Correct discovered defects.** When inspection reveals a concrete bug, stale test, security gap, broken contract, duplicate implementation, or inaccurate status, fix it in the existing architecture when the scope is clear. Do not weaken a test to hide a product defect; update a test only when its old expectation is demonstrably stale and the intended contract is documented.
5. **Work in reviewable increments.** Make focused changes on a feature branch, preserve unrelated user work, and open/update a pull request. Do not force-push, overwrite unrelated changes, merge, or deploy consequential changes without the required authorization.
6. **Verify the exact head.** Run the narrowest relevant tests, then the affected CI workflows. Re-check the branch head after writes because concurrent updates can race. Report the exact commit SHA and link to the run; distinguish code, CI, deployment, and hardware verification.
7. **Keep status honest.** Update existing docs and backlog entries to distinguish IMPLEMENTED, PARTIAL, PLANNED, BLOCKED, and VERIFIED-DEPLOYED. A passing unit test or static-site deployment is not proof of a live backend, working OAuth, social account, payment flow, or Quest hardware behavior.

The two primary repositories are `koalstingkdelaney-gif/Ghostcorp` (backend and business APIs) and `koalstingkdelaney-gif/ghostcorpnet-site` (website, VR client, and shared site backend). Check both before assigning ownership of a change. Keep their existing boundaries and documented API contracts intact.

## Priority order

### P0 — Artifact quarantine completion and recovery

#### GC-SEC-ART-01 — Owner review decision ledger
- **Status:** IMPLEMENTED (CI verified; not production-deployed)
- **Dependencies:** artifact quarantine metadata table; federation owner-admin gate.
- **Acceptance:** owner can mark an item REJECTED or APPROVED_FOR_MANUAL_EXPORT; repeated decisions are idempotent; original hash and decision history remain immutable; no endpoint executes or publishes the file.
- **Security checks:** require owner authorization on every write; never return storage paths or file contents; audit actor, artifact ID, prior/new state and timestamp; reject transitions from terminal states.

- **Implementation in review:** owner-gated REJECTED / APPROVED_FOR_MANUAL_EXPORT decisions, one immutable decision per artifact, idempotent repeats, terminal-state protection, original-hash preservation, and no automatic export/release. See PR https://github.com/koalstingkdelaney-gif/Ghostcorp/pull/9.

#### GC-SEC-ART-02 — Offline malware-scanner adapter
- **Status:** PLANNED
- **Dependencies:** private quarantine root; pinned scanner binary/container digest; scanner timeout and output caps.
- **Acceptance:** scanner availability is explicit; only locally installed, pinned scanner versions are invoked; timeout, crash, unknown result or missing scanner leaves artifact quarantined.
- **Security checks:** scanner has no network, no secrets, read-only artifact access and bounded CPU/RAM/time; no paid API fallback; never equate a clean scan with guaranteed safety.

#### GC-OPS-REC-01 — Quarantine retention and safe deletion
- **Status:** PLANNED
- **Dependencies:** artifact decision ledger; quarantine metadata.
- **Acceptance:** dry-run reports eligible objects; owner-approved cleanup deletes only expired, unreferenced objects; metadata records deletion outcome; failed deletions remain retryable.
- **Security checks:** no-follow file operations; marker/hash verification before deletion; bounded batch size; never delete unknown files or workspace content.

#### GC-OPS-REC-02 — Interrupted-copy recovery and orphan reconciliation
- **Status:** PLANNED
- **Dependencies:** artifact quarantine storage.
- **Progress:** quarantine writes use an opaque .part file and atomic rename after bounded copy and source-stability checks.
- **Implementation sequence:** begin with a bounded read-only dry-run report for stale partials and metadata/file mismatches; keep repair and deletion disabled until findings can be reviewed and tied to an owner-approved action.
- **Acceptance:** startup/maintenance scan identifies stale partial files and metadata-without-file/file-without-metadata cases; dry-run and repair modes are separately exposed.
- **Security checks:** never auto-promote; verify generated filename, file type, size and hash; no recursive deletion; owner gate for destructive repair.

#### GC-OPS-REC-03 — Workspace cleanup reference protection
- **Status:** PLANNED
- **Dependencies:** workspace lifecycle; artifact quarantine metadata.
- **Acceptance:** expired workspace cleanup refuses removal while unresolved artifacts reference it; owner can archive or explicitly resolve references; repeated cleanup is safe.
- **Security checks:** marker and path checks remain mandatory; no symlink following; report blocked cleanup rather than deleting uncertain paths.

### P1 — Contributor consent and bounded workload controls

#### GC-COMPUTE-01 — Public contributor consent portal
- **Status:** PLANNED
- **Dependencies:** contributor registry; current terms/version endpoint; revocation endpoint.
- **Acceptance:** page explains exact workloads, CPU/RAM/disk/network ceilings, data accessed, duration, pause/revoke behavior and uninstall steps; enrollment records affirmative versioned consent; no opt-in by default.
- **Security checks:** no execution permission on enrollment; no sensitive identity collection; rate-limit enrollment; clear withdrawal and token revocation.

#### GC-COMPUTE-02 — Enforced resource declaration contract
- **Status:** PLANNED
- **Dependencies:** consent portal; workload profiles; local node agent.
- **Acceptance:** contributor-selected ceilings are stored separately from observed metrics; scheduler never exceeds the smaller of owner policy and contributor ceiling; paused or stale nodes receive no jobs.
- **Security checks:** treat declarations as untrusted; enforce limits locally and server-side; no arbitrary workloads or inbound shell.

#### GC-COMPUTE-03 — Signed contributor agent release
- **Status:** PLANNED
- **Dependencies:** consent portal; immutable workload manifests; isolated runtime.
- **Acceptance:** reproducible, versioned release includes source, checksum, signature, uninstall instructions and a local pause control; agent verifies manifest signature before accepting a job.
- **Security checks:** no embedded secrets; short-lived node credentials; outbound-only control channel; revocation and update rollback tests.

### P1 — Isolation and API assurance

#### GC-SEC-ISO-01 — Per-job rootless execution boundary
- **Status:** PLANNED
- **Dependencies:** fixed workload profiles; signed manifests; per-agent workspaces; trusted host.
- **Acceptance:** each job receives a fresh rootless container/user namespace, read-only source, no network by default, fixed image digest and hard resource ceilings.
- **Security checks:** no Docker socket, host home, credentials, writable source mount or privilege escalation; deny unsupported hosts.

#### GC-SEC-ISO-02 — Cross-agent isolation and race test suite
- **Status:** PLANNED
- **Dependencies:** per-job runtime; workspace and artifact quarantine APIs.
- **Acceptance:** tests exercise concurrent claims, symlink swaps, hard links, stale leases, path traversal, quota races and revocation during execution.
- **Security checks:** assert no cross-agent read/write, no network egress and no resource-limit bypass; fail closed on unsupported OS primitives.

#### GC-API-01 — Scoped owner and machine authorization
- **Status:** PLANNED
- **Dependencies:** owner sign-in provider; machine-agent registry.
- **Acceptance:** owner sessions and machine tokens have separate scopes, expiry, rotation, revocation and audit trails; public read endpoints expose no private business data.
- **Security checks:** constant-time secret comparison, hashed-at-rest machine tokens, CSRF protection for browser writes, rate limits and no secrets in logs.

### P2 — VR integration and operational visibility

#### GC-VR-01 — Authenticated VR operations panel
- **Status:** PLANNED
- **Dependencies:** verified owner login/session bridge; read-only backend status APIs.
- **Acceptance:** Quest panel shows API readiness, agent presence, queue depth, quarantine counts and recent sanitized build milestones; unavailable data is labelled unavailable, not zero.
- **Security checks:** private routes require owner session; no tokens in browser storage or public bundles; read-only by default; all mutations remain outside VR until separately approved.

#### GC-VR-02 — Quest browser compatibility and performance matrix
- **Status:** PLANNED
- **Dependencies:** existing ghostcorpnet-site/vr/index.html scene and developer workbench.
- **Acceptance:** documented Quest Browser tests cover WebXR entry, controller/hand input, virtual keyboard, editor textarea, local save, download, preview sandbox and graceful non-WebXR fallback.
- **Security checks:** preview remains sandboxed; downloaded drafts are not auto-published; no business secrets in browser-local drafts.

### GC-SYS-HUB-01 — Atomic installation lifecycle and revocation
- **Status:** IMPLEMENTED IN PR; CI verification pending
- **Dependencies:** existing consent-based `app/system_hub.py` registry and owner-admin revocation route.
- **Acceptance:** registration, heartbeat, owner revocation and self-removal use atomic SQLite write transactions; concurrent heartbeat/revocation across separate connections cannot authorize a heartbeat after revocation commits; failed writes roll back and the connection remains usable.
- **Security checks:** serialize same-connection access; use `BEGIN IMMEDIATE` for write ordering across SQLite connections; recheck authorization inside the transaction; condition heartbeat updates on `revoked_at IS NULL`; never return stored token hashes.
- **Verification:** tests added for two-connection heartbeat/revocation races and rollback after an injected SQLite write failure. Await CI on the updated PR #21 head.
- **Not verified:** production enrollment, deployment, native desktop companion, or live device telemetry.

## Catalogue growth rules toward 50,000

- Give every capability a stable unique ID, one owner, one bounded outcome and one measurable acceptance criterion.
- Split broad ideas into non-overlapping API, UI, data, security, test, operations and documentation capabilities only when each has independent value.
- Record dependencies and security checks before status can advance from PLANNED.
- Deduplicate by outcome and affected boundary, not just by wording.
- Do not create placeholder counts, duplicate variants, or mark an idea implemented because it appears in a catalogue.
- The 12 records above are the next engineering slice, not a claim that the 50,000-item target has been reached.
