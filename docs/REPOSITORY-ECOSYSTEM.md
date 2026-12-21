# GhostCorp repository ecosystem

This is the canonical index for repositories that contribute to, support, or are being evaluated for the GhostCorp platform. A repository being listed here means it is **discoverable and classified**, not that its code is imported, deployed, trusted, or running.

## Core repositories

| Repository | Responsibility | Connection status |
|---|---|---|
| [Ghostcorp](https://github.com/koalstingkdelaney-gif/Ghostcorp) | Canonical FastAPI backend, governance, jobs, audit, owner controls | Core |
| [ghostcorpnet-site](https://github.com/koalstingkdelaney-gif/ghostcorpnet-site) | Current website and customer-facing frontend | Core |

## Supporting repositories to connect

| Repository | Verified contents / contribution | Integration decision |
|---|---|---|
| [ghostcorp-ideas](https://github.com/koalstingkdelaney-gif/ghostcorp-ideas) | Idea queue with per-idea READMEs, Python modules and test files. STATUS.md reports 452/613 built. Sampled idea 003 and 103 each contain implementation and test files. | Connect as a **read-only idea intake/catalogue** first. Do not let its listener write to core or deploy code until its execution path, approvals, tests, and provenance are verified. README describes a 30-minute listener, but no listener script or .github workflow was found at the repository root during this review. |
| [ghostcorp-authorized-network-inventory](https://github.com/koalstingkdelaney-gif/ghostcorp-authorized-network-inventory) | Phase 1 Python inventory core: authorization records, CIDR/target scope checks, bounded TCP service checks, cancellation, audit events, JSON/CSV exports. README reports 19 mocked-network unit tests. | Connect as a **separate defensive inventory module** through a future authenticated backend adapter. Do not merge or expose network execution until tests are run in CI and authorization, tenant isolation, and hosted network reachability are verified. No hosted API/dashboard or live scan is claimed. |
| [Ghostcorpnet.com](https://github.com/koalstingkdelaney-gif/Ghostcorpnet.com) | Separate governed-agent-mesh product/site, Worker source, playbook, evidence ledger, deploy and scheduled health-check workflows. Latest commit history includes opportunity-radar and 266-bot roster refreshes. | Connect as a **separate business/product and research source**. Preserve its existing site and worker. Reconcile its domain/deployment and product catalog with ghostcorpnet-site before routing customers or changing DNS. Its own AUTONOMY-STATUS.md says deployment secrets, Worker URL, provider secrets, product context, real transaction verification, and delivery checks remain prerequisites. |
| [agent-governance-templates](https://github.com/koalstingkdelaney-gif/agent-governance-templates) | MIT-licensed agent bounds, approval-gate and audit-log templates. | Connect as a **governance reference**. Reuse only under the stated MIT license and keep GhostCorp-specific policies canonical in the core repo. |

## Research catalogues

| Repository | Contents | Integration decision |
|---|---|---|
| [awesome-ai-governance](https://github.com/koalstingkdelaney-gif/awesome-ai-governance) | Curated governance frameworks, tools and references; recent commits add/remove catalogue entries. | Reference-only research input. Verify upstream projects, licenses, maintenance and security before adopting anything. |
| [awesome-ai-agents-security](https://github.com/koalstingkdelaney-gif/awesome-ai-agents-security) | Curated agent security tools, including memory security, static analysis and gateway/firewall entries. | Reference-only security research input; no listed tool is automatically trusted or executed. |
| [awesome-ai-agents-2026](https://github.com/koalstingkdelaney-gif/awesome-ai-agents-2026) | Curated agent frameworks, protocols, RAG and security projects. | Reference-only architecture research input. |

## Quarantined / not connected

| Repository | What was verified | Decision |
|---|---|---|
| [ghost-swarm-right-one](https://github.com/koalstingkdelaney-gif/ghost-swarm-right-one) | Flask app with a Gemini-only model URL list, one GEMINI_API_KEY, peer synchronization and broad CORS. The multi-model fallback is still one provider, not provider independence. | Do not connect as-is. Rework into the core provider adapter only after security review, scoped CORS, authenticated peer identity, bounded retries, and provider-policy review. Do not treat quota rotation as permission to evade provider limits. |
| [ghost-appxxx](https://github.com/koalstingkdelaney-gif/ghost-appxxx) | FastAPI/worker-style source, Omni-Hive files and a manifest claiming 24/7 readiness; no README or test suite was found in the root listing reviewed. | Quarantine for code/security/test review. Manifest text is not operational proof. |
| [ghost-app](https://github.com/koalstingkdelaney-gif/ghost-app) | README describes Termux bootstrap, Ollama bridge and SQLite utility; historical commits also use C2, telemetry and self-upgrade language. | Keep separate. Audit each utility and remove unsafe/unneeded telemetry or remote-control behavior before reuse. |
| [E.D.I.T.H](https://github.com/koalstingkdelaney-gif/E.D.I.T.H) | Private React/Tailwind project initialized with Gemini configuration and camera/geolocation permission metadata. | Keep private and isolated; no functioning product was verified. Review privacy/security and purpose before any integration. |
| [ghost-swarm](https://github.com/koalstingkdelaney-gif/ghost-swarm) | Repository currently has no commits. | No code to connect. |
| [ghostcorp-gta-vi-learn](https://github.com/koalstingkdelaney-gif/ghostcorp-gta-vi-learn) | Separate game-learning/file-sync work with its own commits. | Keep isolated from the business backend. |
| [ghost-appxxx](https://github.com/koalstingkdelaney-gif/ghost-appxxx) | See quarantine entry above. | No direct production connection. |

## Uncertain repositories requiring owner-purpose review

| Repository | Verified contents | Classification and decision |
|---|---|---|
| [`-.github-workflows-ai_generator.yml-`](https://github.com/koalstingkdelaney-gif/-.github-workflows-ai_generator.yml-) | README contains only the repository heading; a `tools/` directory and `.github/` exist. | **Uncertain / review required.** Inventory only until the intended product and executable paths are established. |
| [`requirements.txt`](https://github.com/koalstingkdelaney-gif/requirements.txt) | Minimal `app.py`, `render.yaml`, `requirements.txt`, and title-only README. | **Uncertain / quarantined.** Do not connect or deploy until purpose, dependencies, ownership, security and tests are reviewed. |

The private [`ghostcorp-gta-vi-learn`](https://github.com/koalstingkdelaney-gif/ghostcorp-gta-vi-learn) repository is classified as **unrelated private game-learning archive** and remains isolated from the business backend and customer data.

**Inventory checkpoint (2026-12-21):** the connected GitHub listing returned 17 repositories for `koalstingkdelaney-gif`; all 17 are now classified across core, supporting, reference-only, quarantined, uncertain, or unrelated categories in the canonical work ledger. This is an inventory classification, not a security review of every file.

## Integration rules

1. The core backend remains the authority for identity, permissions, audit, spend limits, task state and pause controls.
2. Supporting repositories integrate through versioned, authenticated APIs or reviewed packages. No shared production secrets, direct database writes, or unreviewed cross-repository scripts.
3. Begin with read-only discovery and provenance. Promote a source to executable integration only after dependency, license, security, test and ownership review.
4. Keep agent-generated changes in isolated branches/workspaces. Require CI and review before merge; preserve rollback.
5. Never infer deployment, 24/7 operation, model availability, customer activity or revenue from a commit message, README claim, bot count, or green unit test.
6. Do not spend money or bypass third-party limits. The default spend cap remains $0 until the owner explicitly changes it.
7. Update this index whenever a repository is promoted, demoted, archived, or connected to a live service.

## Verification boundary

This index was assembled from repository listings, recent commit history, README/status files, sampled source files and repository directory contents. The review did **not** execute the repositories' test suites, inspect every file, configure credentials, deploy services, or establish live API connections. The statuses above are source-level classifications, not production certification.


## Repository-wide automation and physical source-control links

Every business/product/application repository in the current account inventory now has a `.ghostcorp/repository.json` manifest linking it to the canonical backend and primary website, and a repository-local `.github/workflows/ghostcorp-integrity.yml` workflow. These are committed source-control links and safety checks, not claims of live API/runtime connectivity.

The canonical work ledger is [`docs/REPOSITORY-WORK-LEDGER.json`](REPOSITORY-WORK-LEDGER.json). It classifies the in-scope repositories, their roles, automated work scope, task-record fields, and quarantine state. The daily GhostCorp autonomous engineering automation has also been expanded to discover and inspect every repository in this inventory, distribute safe work fairly across them, and record branch/baseline/result/destination/rollback evidence. It must not create busywork where no safe task exists.

Repository-local integrity workflows run on pushes, pull requests, manual dispatch, and daily schedule. They have read-only repository permissions, validate the local manifest, and check patch integrity. They do not edit source code, merge changes, deploy, access secrets, or certify runtime behavior.

**Quarantine remains active:** `ghost-app`, `ghost-appxxx`, `ghost-swarm-right-one`, and `E.D.I.T.H` receive inventory and safe review automation only. `ghost-swarm` is empty and remains inventory-only. Research catalogues and unrelated game repositories are tracked separately and do not receive business-code automation.
