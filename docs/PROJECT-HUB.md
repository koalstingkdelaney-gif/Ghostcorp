# GhostCorp unified project hub

**Purpose:** one durable, cross-linked index for GhostCorp work that has been discussed across separate ChatGPT conversations, repositories, and uploaded prototypes. This file is the project navigation layer; it does not merge unrelated codebases or claim that every external service is live.

## Canonical source of truth

- **Backend and governance:** [koalstingkdelaney-gif/Ghostcorp](https://github.com/koalstingkdelaney-gif/Ghostcorp)
- **Website and VR frontend:** [koalstingkdelaney-gif/ghostcorpnet-site](https://github.com/koalstingkdelaney-gif/ghostcorpnet-site)
- **Repository classifications:** [Repository ecosystem](REPOSITORY-ECOSYSTEM.md)
- **Cross-repository work inventory:** [Repository work ledger](REPOSITORY-WORK-LEDGER.json)
- **Current implementation claims and blockers:** [Status](STATUS.md) and [AI intelligence status](ai-intelligence/STATUS.md)
- **Engineering priorities:** [Engineering backlog](ENGINEERING-BACKLOG.md)
- **Architecture:** [Platform blueprint](PLATFORM-BLUEPRINT.md), [Foundation architecture](FOUNDATION-ARCHITECTURE.md), [GhostCorp virtual operating system](GHOSTCORP-VIRTUAL-OPERATING-SYSTEM.md)

## Conversation workstreams

These are the durable work areas represented in the project conversation history available for this index. The original ChatGPT conversation threads remain separate UI conversations; this repository index links their decisions and implementation destinations without pretending to move or merge those threads.

| Workstream | Scope and decisions to preserve | Canonical project destinations |
|---|---|---|
| GhostCorp platform / business OS | One connected platform across website, backend, business operations, AI, and VR. Preserve existing repositories; public spaces must remain separated from private owner operations. | [Platform blueprint](PLATFORM-BLUEPRINT.md), [Virtual OS](GHOSTCORP-VIRTUAL-OPERATING-SYSTEM.md), [Repository ecosystem](REPOSITORY-ECOSYSTEM.md) |
| Jarvis and AI Hive | Model-independent orchestrator, specialized agents, durable queues and memory, bounded tools, isolated workspaces, spend limits, approval gates, audit trails. Agents are not considered live merely because profiles or queue records exist. | [Jarvis master spec](JARVIS-MASTER-SPEC.md), [AI Hive shared environment](AI-HIVE-SHARED-OPERATING-ENVIRONMENT.md), [Agent workspaces](AGENT-WORKSPACES.md), [Workload governance](WORKLOAD-GOVERNANCE.md), [Sandboxing](SANDBOXING.md) |
| GHOSTMIND thought capture | Software-first capture from explicit notes/voice and optional user-authorized signals; route ideas into a sandboxed hive with provenance, privacy controls, and human approval before external actions. No claim of literal mind-reading. | [Jarvis master spec](JARVIS-MASTER-SPEC.md), [Platform blueprint](PLATFORM-BLUEPRINT.md), [Artifact quarantine](ARTIFACT-QUARANTINE.md) |
| VR Universe / Quest 3 | Connected HQ, command vessel, and business city; WebXR/Three.js frontend; owner-only operations separated from public spaces. Uploaded HTML prototypes are prototypes until backend authentication, APIs, and device tests pass. | [Agent world](AGENT-WORLD.md), [Million-agent world](MILLION-AGENT-WORLD.md), [VR local AI runtime](VR-LOCAL-AI-RUNTIME.md), [website repository](https://github.com/koalstingkdelaney-gif/ghostcorpnet-site) |
| Aster / Windows multiseat | Separate seat input routing for each display, keyboard, and mouse; safe diagnostics first; do not disrupt the friend's active game session. Driver, registry, BIOS, and device-assignment changes require explicit review and controlled testing. | Track implementation and acceptance criteria in [Engineering backlog](ENGINEERING-BACKLOG.md); keep this Windows-specific work isolated from the web/VR runtime. |
| Connector operations / service integrations | Inventory each connector by tool exposure, verified account identity, successful read-only operation, and permitted write scope. Do not infer account connection from a tool being visible. | [Connector operations runbook](CONNECTOR-OPERATIONS.md) when present; [Owner handoff](OWNER-HANDOFF.md); [deployment and integration](DEPLOYMENT-AND-INTEGRATION.md) |
| Muse integration | Muse custom connector bridge exists in source, but deployment, secrets, schema import, and end-to-end connection must be verified before writes are enabled. | [Muse connector docs](MUSE-CONNECTOR.md); [current status](STATUS.md) |
| Website and business identity | Website verification metadata, public business profile, hours, and domain changes must be published to the actual website and independently rechecked. A pasted tag or local file alone is not verification. | [Website repository](https://github.com/koalstingkdelaney-gif/ghostcorpnet-site), [deployment and integration](DEPLOYMENT-AND-INTEGRATION.md), [owner handoff](OWNER-HANDOFF.md) |
| Revenue and commerce | Free-first, $0 spend default; existing Gumroad verification is distinct from live checkout, payouts, or crypto conversion. Never describe simulated ledger entries as real revenue. | [Open-source and revenue](OPEN-SOURCE-AND-REVENUE.md), [Gumroad integration](GUMROAD-INTEGRATION.md), [customer-to-product pipeline](CUSTOMER-TO-PRODUCT-PIPELINE.md) |
| Android / Spectre and distributed nodes | Mobile client, consent-based contributor nodes, privacy boundaries, and opt-in compute. Device discovery or a registered node is not proof of a running worker or permission to monitor third parties. | [Distributed compute](DISTRIBUTED-COMPUTE.md), [device mesh](DEVICE-MESH.md), [platform implementation](PLATFORM-IMPLEMENTATION-2026-11-27.md) |
| Security and governance | Independent verification, explicit authority acceptance, audit evidence, quarantine, scoped credentials, and owner-controlled reserved decisions. | [Threat model](THREAT-MODEL.md), [artifact quarantine](ARTIFACT-QUARANTINE.md), [workload governance](WORKLOAD-GOVERNANCE.md), [security](../SECURITY.md) |

## Integration contract

1. The backend remains the authority for authentication, authorization, task state, budgets, approvals, audit, and the global pause control.
2. The website, VR, Android, desktop, and external services are clients or adapters. They do not independently become authorities for private operations.
3. Link workstreams through documented APIs, versioned schemas, repository manifests, and traceable task IDs. Do not create direct cross-repository database writes or copy secrets between projects.
4. Keep public experiences separate from the owner-only business control plane. Enforce this on the server, not only by hiding UI elements.
5. Keep experimental code and uploaded artifacts quarantined until dependencies, license, security, tests, and provenance are reviewed.
6. Preserve the free-first policy and default $0 paid-spend cap. External actions, publishing, payouts, and production changes remain approval-gated.
7. Every status must be labeled **implemented**, **tested**, **connected**, **deployed**, or **verified** only when evidence supports that exact claim.

## Conversation-to-work tracking

For each future project conversation, capture only durable decisions and actionable work in the canonical repository:

- workstream and related issue/PR;
- decision or requirement, with date and source conversation reference if available;
- affected repository and file/API;
- owner/agent responsibility;
- acceptance criteria and tests;
- status: proposed, in progress, implemented, tested, deployed, or blocked;
- evidence links and unresolved dependencies.

Do not paste private credentials, personal secrets, or entire chat transcripts into Git. Store concise decision records and link to the relevant ChatGPT project thread from the user's own project workspace when the UI provides a shareable link.

## Current verification boundary

The project conversation summaries available during this update identify the workstreams above, and the canonical backend README/status files were inspected. This does **not** establish that every historical conversation has been retrieved, that ChatGPT can automatically merge/move conversation threads, or that all listed integrations are running. ChatGPT conversation organization is controlled by the ChatGPT project UI. This hub provides a durable cross-linking index for implementation and handoffs; it must be extended as additional threads are reviewed.

## Active engineering handoff (checked 2026-12-22)

The following pull requests were re-read from GitHub during this update; treat their live GitHub state as authoritative:

| Work item | Pull request | Current state | Latest observed CI |
|---|---|---|---|
| Unified project hub | [#100](https://github.com/koalstingkdelaney-gif/Ghostcorp/pull/100) | Open, draft, mergeable | Fresh CI for the latest hub commit is not yet visible; verify before calling this revision tested. |
| Connector operations control plane | [#95](https://github.com/koalstingkdelaney-gif/Ghostcorp/pull/95) | Open, draft, mergeable | Earlier integrity and agency checks passed. A new audit-attribution fix was committed at [50ce0c8](https://github.com/koalstingkdelaney-gif/Ghostcorp/commit/50ce0c899b1088703992ad9508b8bbd7111e7ab0); fresh CI is pending. |

**Next sequence:** (1) keep #100 as the cross-workstream index; (2) review and finish #95 because it supplies the operational control plane; (3) connect client projects through authenticated, versioned backend APIs; (4) add end-to-end tests for each client; (5) only then mark services connected or deployed. Do not merge draft PRs or represent a successful CI run as production deployment.

### Cross-project linking rule

Every actionable item must have a stable work ID, one canonical repository/path, a responsible workstream, acceptance criteria, a test command or CI evidence URL, dependency links, and a status. Conversation summaries are decision records, not substitutes for code review or implementation evidence. Keep credentials and private conversation contents out of Git.


### Latest connector audit correction

The completion endpoint now passes the authenticated request actor into the routine completion event instead of hard-coding `routine_worker`. The regression test asserts the event actor is preserved. This fixes audit attribution for owner-triggered completion; it does not implement a scheduler worker. Latest code commit: [50ce0c8](https://github.com/koalstingkdelaney-gif/Ghostcorp/commit/50ce0c899b1088703992ad9508b8bbd7111e7ab0). CI for this commit has not yet reported a result at the time of this update.


### Connector CI and worker architecture update (2026-12-22)

- PR #95 head `50ce0c899b1088703992ad9508b8bbd7111e7ab0` completed both `GhostCorp repository integrity` and `GhostCorp agency tests` successfully.
- The connector completion audit now records the authenticated actor, with a regression test.
- Existing reusable task infrastructure is present in `app/agent_runtime.py`: division-scoped claims, lease tokens, bounded retries, dead-lettering, and lifecycle gating. `app/worker.py` is a local-model worker for allowlisted drafting/research tasks, not a connector tool executor.
- Updated `docs/CONNECTOR-OPERATIONS.md` to require reusing the existing queue for a future narrow connector dispatcher. Provider adapters, connector execution, and an always-on hosted worker remain unimplemented.
- Latest connector docs commit: [b5f5244](https://github.com/koalstingkdelaney-gif/Ghostcorp/commit/b5f52441fa6ed5dc7678816ac15c76288f75188d).
- Do not mark PR #95 deployed or the connector fleet operational based on CI success.
