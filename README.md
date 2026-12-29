# GhostCorp Web Agency

A separate, cloud-ready AI web-development agency for Ghost Corp — built from
`AUTONOMOUS_AGENCY_AGENT_BRIEF.md`. It works hand-in-hand with the existing
ghostcorpnet operation **without merging into or overwriting it**: prospects
are imported read-only from the existing agency pipeline, and pricing is the
company's existing live rate card.

## Start here

GhostCorp is an experimental FastAPI backend for governed business workflows,
agent tasks and an owner-only AI catalog. It is under active development;
code in this repository is not evidence of a live deployment, a connected AI
provider, autonomous operations or revenue. The website and VR application live
in the separate [ghostcorpnet-site repository](https://github.com/koalstingkdelaney-gif/ghostcorpnet-site).

- [What is implemented and what is not](docs/ai-intelligence/STATUS.md)
- [Contributing and local development](CONTRIBUTING.md)
- [Security and responsible disclosure](SECURITY.md)
- [Open-source tools and a realistic revenue path](docs/OPEN-SOURCE-AND-REVENUE.md)
- [Customer intake and payment operations](docs/NATIONAL-CUSTOMER-OPERATIONS.md)
- [Security intelligence, cloud and VR status](docs/SECURITY-INTELLIGENCE-AND-CLOUD.md)
- [Public camera intelligence and ALPR catalogue](docs/PUBLIC-CAMERA-INTELLIGENCE.md)
- [Architecture and operational limits](docs/ai-intelligence/repository-inventory.md)
- [Repository ecosystem and integration status](docs/REPOSITORY-ECOSYSTEM.md)
- [Global collaboration network and contributor governance](docs/GLOBAL-COLLABORATION-NETWORK.md)
- [GitHub-native business operating model](docs/GITHUB-NATIVE-BUSINESS-OPERATING-MODEL.md)
- [External project intake registry and creator attribution](docs/EXTERNAL-PROJECT-INTAKE-REGISTRY.md)
- [Governed workflow, business integration, Nexus evidence graph and public class access foundation](docs/GHOSTCORP-OPERATING-FOUNDATION.md)
- [Free-first Android cloud hosting research and evidence register](docs/ANDROID-CLOUD-HOSTING-RESEARCH.md)

This repository currently has no declared license; do not assume public code is
licensed for reuse. The owner must choose a license before it can be represented
as open source.

## Current code scope

- **Backend foundation** — FastAPI service with health/readiness endpoints,
  SQLite store, audit log, durable idempotent jobs, hard spend governor
  (default cap **$0** before revenue), feature flags, and global pause switch.
- **Prospect intake** — manual lead intake plus a new guarded
  `POST /api/discovery/import` boundary for structured results from an
  approved search/business-data provider adapter.
- **Discovery provenance** — every imported record must include a business
  name, usable email, and absolute HTTP(S) source URL. The import boundary
  rejects local/private literal hosts and credential-bearing URLs, caps
  batches at 100, records provider provenance, and preserves deduplication
  and opt-out suppression.
- **Important limitation** — the discovery endpoint is an ingestion boundary,
  not a connected live search provider. No provider credentials or external
  search calls are included.
- **Website audit** — URL and redirect checks, response size/time limits and
  basic robots.txt handling. DNS is checked separately from the connection,
  so DNS rebinding remains a security risk; use network egress controls and
  do not expose this feature to untrusted users before remediation.
- **Proposals** — drafts generated only from the existing rate card. Drafts
  only; sending stays with the existing gated pipelines.
- **Calling/SMS** — adapter interface present and **disabled by design**.
- **Payments** — checkout remains on the existing Gumroad store. A read-only
  Gumroad Ping verifier can confirm sale IDs through Gumroad's API and record
  idempotent sale/refund events after private provider configuration. It does
  not move money, change payouts, or replace Gumroad delivery.
- **Commerce foundation** — provider capability contracts, a guarded order
  state machine, generic timestamped HMAC verification, a verified-event
  inbox, and a balanced USD double-entry accounting journal are now in `app/`. Their unit tests and CI checks pass. These modules are not yet
  connected to the Gumroad Ping endpoint or a live hosted-checkout provider;
  the existing Gumroad integration remains a separate read-only verifier.
  No live checkout, refunds, payouts, or Cash App transfers are enabled.
- **Owner sign-in** — optional GitHub OAuth with an exact allowed account and
  verified owner email, secure session cookies and CSRF protection. It is
  implemented in code but requires private OAuth configuration and deployment.
- **Customer workflow** — public problem suggestions, owner-reviewed researcher
  tasks, website audit requests, fixed-rate proposals, one-time customer
  approval links, and a verified Gumroad payment gate before delivery.
- **Product pipeline** — owner-created product drafts, recorded validation
  evidence, and approval before a listing is prepared. Product files and
  publication are still manual.
- **VR local AI** — a separate WebGPU local chat page and owner-authenticated
  researcher worker for the browser tab. It is not a background/24-hour worker
  and has not been tested on Quest 3 hardware.

## Run it locally

Python 3.11+ is required; CI uses Python 3.12. No external account is needed
for the local test suite. Do not use real customer data or secrets in tests.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest -q
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8791
```

In another terminal, `curl http://127.0.0.1:8791/health` checks the local
process; API documentation is at `http://127.0.0.1:8791/docs`. Private owner
operations remain locked unless configured. See the [owner security guide](docs/OWNER-API-SECURITY.md)
before enabling them. The AI catalog is manual and does not connect models or
execute inference; see its [status](docs/ai-intelligence/STATUS.md).

## Layout

- `app/` — config, governor, store, scoring, discovery ingestion, audit,
  proposals, communications, jobs, API
- `scripts/` — existing-pipeline import and end-to-end demo
- `tests/` — core and discovery-ingestion tests
- `docs/` — architecture, threat model, product requirements, provider setup,
  operations runbook, status

## Jarvis

- [`docs/JARVIS-ACCOUNT-OPERATOR-AND-API-ADOPTION.md`](docs/JARVIS-ACCOUNT-OPERATOR-AND-API-ADOPTION.md): authorized account operation, provider OAuth, secure credential custody, API discovery, adapter generation, account-node registry and approval boundaries. This is a target contract, not a claim that generic account connections are live.
- [`docs/JARVIS-SERVICE-LIBRARY-AND-CONNECTOR-EXPANSION.md`](docs/JARVIS-SERVICE-LIBRARY-AND-CONNECTOR-EXPANSION.md): persistent official-site bookmarks, Google sign-in/developer portals, connector inventory, and the workflow for expanding existing ChatGPT connectors into separately authorized GhostCorp-native integrations.
- [`docs/JARVIS-VISIBLE-BROWSER-OPERATOR.md`](docs/JARVIS-VISIBLE-BROWSER-OPERATOR.md): owner-visible browser workspace, direct sign-in handoff, durable session lifecycle, redacted action timeline, safe agent-control modes, domain restrictions and consequential-action approval. Session and policy APIs are implemented; live browser runtime and visual stream remain planned.

- [`docs/JARVIS-MASTER-SPEC.md`](docs/JARVIS-MASTER-SPEC.md): canonical master specification for Jarvis as GhostCorp's model-independent AI operating system, governed agent workforce, memory, tools, security, VR integration, business operations and phased delivery.
- [`docs/JARVIS-UNIVERSAL-DEVICE-AND-MODEL-ADAPTERS.md`](docs/JARVIS-UNIVERSAL-DEVICE-AND-MODEL-ADAPTERS.md): universal Jarvis device and model adapters for Alexa, Siri, Android, ChatGPT, Claude, smart-home systems, desktops and supported vehicle interfaces.

## Expanded platform architecture

- [`docs/AI-HIVE-SHARED-OPERATING-ENVIRONMENT.md`](docs/AI-HIVE-SHARED-OPERATING-ENVIRONMENT.md): shared AI rooms, broadcast discussions, governed execution, education, memory, business operations, and web/Android/VR interfaces.
- [`docs/PLATFORM-BLUEPRINT.md`](docs/PLATFORM-BLUEPRINT.md): full target system design and phased implementation.
- [`docs/OPEN-SOURCE-CATALOGUE.md`](docs/OPEN-SOURCE-CATALOGUE.md): open-source projects, free hosting options, wallet/payment boundaries, and evaluation links.

## Owner handoff

See [`docs/OWNER-HANDOFF.md`](docs/OWNER-HANDOFF.md) for the short list of external account steps, exact official links, and safe secret-handling instructions. Build work should continue without waiting for owner actions.

## Honest status

See `docs/STATUS.md` for what is implemented, tested, deployed, provider-
configured, and still blocked. This agency is **not** described as fully
autonomous or revenue-generating until those capabilities are proven end-to-end.

- [`docs/LOCAL-MODEL-GATEWAY.md`](docs/LOCAL-MODEL-GATEWAY.md): guarded, disabled-by-default local inference adapter; no cloud fallback or paid API.
- [`docs/AGENT-WORLD.md`](docs/AGENT-WORLD.md): persistent VR agent identities, daily routines, authenticated presence, and security boundaries.
- [`docs/MILLION-AGENT-WORLD.md`](docs/MILLION-AGENT-WORLD.md): target architecture for a million persistent agents, pooled workers, memory, VR scaling, budgets, and staged load tests.
- [`docs/OWNER-SIGN-IN.md`](docs/OWNER-SIGN-IN.md): verified GitHub OAuth owner identity, session cookies, CSRF and activation prerequisites.
- [`docs/DEPLOYMENT-AND-INTEGRATION.md`](docs/DEPLOYMENT-AND-INTEGRATION.md): persistent backend deployment, same-origin routing and live prerequisites.
- [`docs/GUMROAD-INTEGRATION.md`](docs/GUMROAD-INTEGRATION.md): existing Gumroad checkout, sale verification, webhook and payment mapping.
- [`docs/VR-LOCAL-AI-RUNTIME.md`](docs/VR-LOCAL-AI-RUNTIME.md): local WebGPU model, Quest worker behavior and hardware test gates.
- [`docs/CUSTOMER-TO-PRODUCT-PIPELINE.md`](docs/CUSTOMER-TO-PRODUCT-PIPELINE.md): customer problems, research queue, product validation and service delivery.
- [`docs/OWNER-API-SECURITY.md`](docs/OWNER-API-SECURITY.md): owner-admin protection for private business API routes.
- [`docs/STARTUP-MODEL-FLEET.md`](docs/STARTUP-MODEL-FLEET.md): free/open-source model discovery, staged startup, capability routing, resource limits, and safety checks.
- [`docs/GHOSTCORP-VIRTUAL-OPERATING-SYSTEM.md`](docs/GHOSTCORP-VIRTUAL-OPERATING-SYSTEM.md): unified VR-centered business OS specification.
- [`docs/PILLAR-INTEGRATIONS.md`](docs/PILLAR-INTEGRATIONS.md): 30 concrete integrations across the six VR/OS pillars, with modes, permission boundaries, acceptance evidence and delivery order.
- [`docs/SUPABASE-FOUNDATION.md`](docs/SUPABASE-FOUNDATION.md): private Supabase schema foundation, RLS defaults, and staged SQLite migration/cutover plan.
- [`docs/EXPANSION-CATALOGUE.md`](docs/EXPANSION-CATALOGUE.md): 1,200 planned capability entries across 30 departments. Catalogue entries are not claims of implementation.
- [`docs/DISTRIBUTED-COMPUTE.md`](docs/DISTRIBUTED-COMPUTE.md): opt-in community compute, contributor agent, sandbox, trust model, and Meshtastic boundaries.
- [`docs/BUILD-SNAPSHOT-2026-11-27.md`](docs/BUILD-SNAPSHOT-2026-11-27.md): current verified build inventory and missing deployment prerequisites.

- [`docs/PLATFORM-IMPLEMENTATION-2026-11-27.md`](docs/PLATFORM-IMPLEMENTATION-2026-11-27.md): implemented capability tracking and consent-based compute enrollment APIs, plus explicit remaining gaps.

- [`docs/FOUNDATION-ARCHITECTURE.md`](docs/FOUNDATION-ARCHITECTURE.md): expanded system foundation, execution/data/security planes, resource isolation and delivery gates.

- [`docs/SANDBOXING.md`](docs/SANDBOXING.md): fixed-workload Docker sandbox controls, setup requirements and remaining hardening.
- [`docs/WORKLOAD-GOVERNANCE.md`](docs/WORKLOAD-GOVERNANCE.md): signed workload manifests, fixed profiles, per-agent quotas and artifact path policy.
- [`docs/ARTIFACT-QUARANTINE.md`](docs/ARTIFACT-QUARANTINE.md): private, bounded, non-executing artifact intake and inspection.
- [`docs/ENGINEERING-BACKLOG.md`](docs/ENGINEERING-BACKLOG.md): prioritized engineering backlog with dependencies, acceptance criteria and security checks.
- [`docs/REAL-WORLD-PROBLEM-SOLUTIONS.md`](docs/REAL-WORLD-PROBLEM-SOLUTIONS.md): ranked real-world customer problems, product solutions, implementation status and build order.


### Agent workspaces

- [Agent-specific workspace allocation](docs/AGENT-WORKSPACES.md) — owner-gated empty workspace lifecycle, expiry and cleanup. This is not a code-execution or host-isolation service.

- [Dream-realm business research, product pipeline, and owner approval](docs/AGENT-WORLD.md)
- [GhostCorp GitHub organization and product distribution plan](docs/GITHUB-ORGANIZATION-AND-COMMERCE.md)

- [Jarvis public presence, process publishing, advertising, and business governance](docs/JARVIS_PUBLIC_PRESENCE_AND_BUSINESS.md) — requirements and authorization boundaries; not a claim of live social integrations.

- [`docs/SUPABASE-ADAPTER.md`](docs/SUPABASE-ADAPTER.md): optional server-only Supabase adapter, owner-only status probe, and safe SQLite coexistence.

- [`GET /api/integrations/supabase/preflight`](docs/SUPABASE-ADAPTER.md): owner-only, read-only row-count comparison before any data migration.

- [`docs/SUPABASE-MIGRATION-MAPPING.md`](docs/SUPABASE-MIGRATION-MAPPING.md): field-level SQLite-to-Supabase mapping, credential exclusions, task lease/status policy, and approval-gated migration contract.

- [Read-only SQLite inventory](docs/SQLITE-INVENTORY.md) — inspect schema and aggregate counts without reading row contents or modifying the source database.
