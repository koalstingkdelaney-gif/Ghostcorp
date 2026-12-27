# GhostCorp Unified Project Hub

**Purpose:** One canonical operating index for GhostCorp engineering, product, business, AI, mobile, VR, infrastructure, and security work. This hub consolidates project decisions and links to implementation work; it does not claim that every feature is built or deployed.

## Canonical project

- Backend and orchestration: [Ghostcorp repository](https://github.com/koalstingkdelaney-gif/Ghostcorp)
- Website and VR client: [ghostcorpnet-site repository](https://github.com/koalstingkdelaney-gif/ghostcorpnet-site)
- Public site: https://ghostcorpnet.com
- Primary owner-operated surfaces: website/admin, Spectre Android, Meta Quest 3 VR.
- Operating posture: preserve existing architecture, free-first, $0 spend by default, owner-controlled, private-by-default, auditable, and fail-closed.

## Project-wide rules

1. Inspect the latest repository state, active branches, pull requests, CI, and deployment evidence before changing code.
2. Extend existing services and data stores. Do not create replacement projects or duplicate systems without a documented reason.
3. Keep changes small, reviewable, tested, and isolated by workstream.
4. Treat every capability as one of: **planned**, **in progress**, **implemented**, **tested**, **deployed**, or **deployment verified**. Never promote a status without evidence.
5. No paid service, spend, public publication, external messaging, payment, trading, destructive action, or production change without the applicable owner approval.
6. Secrets stay server-side. Never put raw credentials in chat, source control, browser storage, mobile clients, VR clients, model prompts, or ordinary logs.
7. AI agents operate through scoped capabilities and audited gateways. No agent receives unrestricted owner credentials.
8. Keep public/community experiences isolated from private owner business operations.
9. Respect provider terms, privacy, copyright, rate limits, and access controls.
10. When infrastructure or a physical device is unavailable, provide a software-first simulation or a clearly labeled blocked state. Do not pretend a hosted worker or always-on service exists.

## Workstream map

| Workstream | Canonical location | Current evidence / next gate |
|---|---|---|
| Backend API, owner auth, data store | `app/`, `tests/`, `docs/OWNER-API-SECURITY.md` | Existing FastAPI, owner auth, SQLite and audit patterns. Reuse them. |
| Connector operations and approvals | [PR #95](https://github.com/koalstingkdelaney-gif/Ghostcorp/pull/95) | Open draft. Control plane and approval records exist in the proposed branch; a leased worker and provider adapters remain separate gates. |
| Agent connector gateway | [PR #96](https://github.com/koalstingkdelaney-gif/Ghostcorp/pull/96), [PR #97](https://github.com/koalstingkdelaney-gif/Ghostcorp/pull/97) | Open drafts. Gateway is read-only; production egress is fail-closed pending enforced DNS/IP pinning or equivalent. |
| Connector redaction and idempotency | [PR #98](https://github.com/koalstingkdelaney-gif/Ghostcorp/pull/98) | Open draft. Regression fix awaiting CI. |
| GHOSTMIND thought capture and sandbox dispatch | [PR #92](https://github.com/koalstingkdelaney-gif/Ghostcorp/pull/92) | Open draft. Capture and research dispatch foundation; no arbitrary thought decoding, always-on capture, or unrestricted execution. |
| Universal Forge | [PR #93](https://github.com/koalstingkdelaney-gif/Ghostcorp/pull/93) | Open draft. Owner-approved, bounded local build foundation; worker provisioning and runtime acceptance remain gates. |
| Muse integrations | [PR #90](https://github.com/koalstingkdelaney-gif/Ghostcorp/pull/90), [PR #94](https://github.com/koalstingkdelaney-gif/Ghostcorp/pull/94) | Separate Cloudflare-hosted browser and local Playwright approaches. Neither is an always-on free host; live UI selectors and deployment require verification. |
| Multiseat Windows companion | [PR #91](https://github.com/koalstingkdelaney-gif/Ghostcorp/pull/91) | Open draft. Raw Input probe evidence exists; independent input isolation, device routing, installer, and full runtime remain unverified. |
| Universal Vault | [Vault architecture branch](https://github.com/koalstingkdelaney-gif/Ghostcorp/tree/feat/ghostcorp-unified-vault-spec) | Architecture specification only. No encrypted CRUD, credential broker, or deployed Vault is claimed yet. |
| Spectre Android | `android/` | Continue from existing APK/app architecture. Verify current CI artifact, installability, backend auth, update path, and feature status before claiming release readiness. |
| Website, GhostCorp OS, and VR | [Website/VR repository](https://github.com/koalstingkdelaney-gif/ghostcorpnet-site) | Keep the site as the shared control plane and Quest client as a private operational surface; verify live deployment independently. |
| Finance, payments, and treasury | backend finance/payment modules and docs | Federated design; owner payouts and provider verification remain explicit approval/identity gates. Never store funds or raw bank/card credentials in Vault. |
| Mapping and intelligence | backend + website/VR integration | Build around lawful public/authorized data, provenance, freshness, and privacy. No covert device tracking or unauthorized camera access. |

## Recommended engineering sequence

### P0: Stabilize the current branch and CI queue
- Review PR #95 through #98 as a dependency-aware set.
- Resolve CI failures and security findings before enabling any live connector.
- Keep outbound connector execution blocked until the actual transport enforces destination pinning or an equivalent egress control.
- Do not merge or deploy solely because a PR is mergeable.

### P1: Establish shared security foundations
- Implement the Universal Vault behind the existing owner gate.
- Use envelope encryption backed by a deployment secret manager/KMS; fail closed if the key is missing.
- Add metadata-only client views and a backend credential broker with scoped, revocable grants.
- Keep wallet seed phrases/private keys out of the initial Vault release.

### P2: Connect the operating surfaces
- Link the website/admin, Spectre Android, and Quest 3 VR through authenticated metadata APIs.
- Keep credentials and privileged actions server-side.
- Add health/status, audit history, and owner approval visibility to each surface.

### P3: Governed AI and business operations
- Connect Jarvis/AI Hive to approved capability gateways, not raw credentials.
- Keep sandbox execution, quotas, per-agent identities, audit trails, and global pause controls.
- Add real scheduled workers only after durable leases, retries, idempotency, observability, and deployment verification exist.

### P4: Revenue and expansion
- Add provider-backed checkout and accounting reconciliation only after provider onboarding, identity requirements, webhook verification, and owner payout setup are complete.
- Keep spend cap at $0 until the owner explicitly changes it.
- Add public-facing growth, community, mapping, and VR capabilities behind privacy and abuse controls.

## Decision log

- GhostCorp is a connected business and operations environment, not merely a game.
- The private owner environment and public community environment are separate trust zones.
- The Vault is universal and provider-neutral: if GhostCorp uses a system, the Vault should be able to protect its access material.
- Money itself is not a Vault secret. Vault stores references and authorization material; funds and balances remain with the relevant providers and ledgers.
- Jarvis may coordinate work but cannot bypass human identity checks, payment authorization, provider consent, or owner approval.
- The first delivery target is a working software-first system using existing hosted/free resources, not a hardware-dependent redesign.

## Chat and decision consolidation

Use this file as the canonical technical index. When a new GhostCorp chat establishes a durable decision, implementation result, blocker, or changed requirement, update the relevant workstream row or decision log and link the supporting PR, issue, commit, or deployment evidence. Keep raw credentials and private personal data out of this repository.

**Important limitation:** This repository index can consolidate project knowledge and implementation references. It does not physically move or merge ChatGPT conversation threads. Those threads must be moved into a ChatGPT Project in the ChatGPT interface.
