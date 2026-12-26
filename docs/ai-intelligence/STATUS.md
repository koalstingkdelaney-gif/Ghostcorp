# AI intelligence status — 2026-12-05

Overall: **IN PROGRESS**. Current milestone: 1/2. This is a partial foundation, not a complete technical mandate.

- **TESTED** locally: owner-only manual provider/model creation and read APIs, bounded pagination, search/provider filter, unverified provenance, persisted SQLite, transactional successful-mutation audit, existing pause gate, auth/CSRF and validation tests. No real provider, spend, or inference involved.
- **PARTIALLY IMPLEMENTED**: registry schema/API (no update, approval, RBAC, multi-tenancy, source refresh, version history, credential management, request-size or rate limits, failed-attempt audit, correlation propagation or production migration runner). Version marker + additive `CREATE TABLE IF NOT EXISTS` are not a general migration system.
- **NOT STARTED**: Arena/Hugging Face source adapters, benchmark runs, Jarvis routing, unified execution policies, cost reconciliation, monitoring, site dashboard, VR controls/events, autonomous operations, production deployment and verification. A narrow local Ollama inventory adapter is now implemented; see below.
- **BLOCKED**: Arena automated website ingestion by published terms absent permission. Hugging Face live verification by sandbox network policy. Production activation by missing deployment/security verification and relevant owner approvals; no claim that connected apps are backend-configured.
- Successful tests: pre-change 201 passed; initial foundation 207 passed; security-regression pass 215 passed; service-workflow and tooling pass 219 passed; intake follow-up 224 passed; security intelligence follow-up 231 passed locally on Python 3.11.2. One Starlette/httpx deprecation warning. Test providers are mock/manual, not live. Docker/production/Quest not tested.
- Failed baseline command: `.venv/bin/pytest -q` failed collection because local console entry point did not put repo on path; canonical `.venv/bin/python -m pytest -q` passed. A new-test typo initially failed and was fixed before final suite.
- Active current branch: `arena/d27351d0-ghostcorp`; baseline `5db990575e359bee3cadb453726332fdf2ac0a05`. Open PRs and other branches summarized in repository inventory, recheck live.
- Last verified deployment: **unknown / none in this session**. No deployed or production-verified labels assigned.
- Next task: verify an approved real local Ollama installation when one exists, then extend permitted source discovery and independent benchmarks. Preserve pending/unapproved states.

- Follow-up: sanitized AI-route validation errors, narrowed duplicate error handling, added rollback and malformed-input regression tests. Website audit destination pinning has since been added; network egress controls and independent review remain necessary; see `docs/THREAT_MODEL.md`. No deployment verification.

- Service workflow now blocks reuse of the same sale reference across requests, with a transactional concurrency test. This is not purchaser identity verification; see `docs/OPEN-SOURCE-AND-REVENUE.md`. Ruff F821/F822/F823 check passed locally.

- Consent-based service inquiry draft preparation and owner-only regional queue tested locally; no messages sent, customers acquired, payment connection or deployment verified. See `docs/NATIONAL-CUSTOMER-OPERATIONS.md`.

- Public GitHub advisory refresh verified with 25 records in a temporary local database; owner-only security catalog and opt-in one-shot command tested. No 24/7 scheduling, third-party testing, VR changes or live customer signup. See `docs/SECURITY-INTELLIGENCE-AND-CLOUD.md`.

- Bounty case draft preparation and audit transport destination pinning are implemented locally; see `docs/BOUNTY-CASES.md`. No active bounty discovery, automated fix building, email, site VR change or deployment.

- A default-off durable advisory collector worker now has source enable/disable, lease fencing and rate-limit backoff. One live scheduled iteration stored 25 advisory summaries in a temporary SQLite DB. This is not a global crawler, active-bounty finder, signup system, Supabase sync, provisioned 24/7 service, or production deployment. See `docs/AUTOMATED-COLLECTION.md`.

- Opt-in device presence and owner-only heartbeat recency are implemented and locally tested using the existing contributor registry. This is not a hosting cluster, peer-to-peer network, or failover, and no real contributor devices or hosts were provisioned. See `docs/DEVICE-MESH.md`.

- Scoped, expiring credentials and two scheduler adapters can trigger the existing advisory coordinator, with an upper bound of 30 active credentials and local concurrency tests. No provider accounts, scheduled tasks, servers, multi-host database, uptime guarantee or hosting cluster was provisioned. See `docs/SCHEDULED-TRIGGERS.md`.

- A local-only optional Meshtastic serial test adapter and a stateless consent-based browser-advice API are implemented. Neither is deployed or connected to the public System Hub; no radio, over-the-air test, native device optimizer or automatic improvement is claimed. See `docs/MESHTASTIC-AND-OPTIMIZER.md`.

- Local Ollama inventory discovery now records reported models and digest history as pending catalog entries; locally tested against mocks and a loopback HTTP fake. A local daemon was not present, and no model was downloaded or run. Gateway transport now blocks proxies/redirects. The gateway still does not enforce catalog approval. See `docs/ai-intelligence/ollama-inventory.md`.


## Capability registry implementation branch — 2026-12-26

- **PARTIALLY IMPLEMENTED (code added; tests not yet executed):** owner-only capability records share the existing `AIRegistry` SQLite authority. Added bounded metadata fields, keyword and alias normalization, taxonomy filters, literal keyword/alias search with relevance scoring, stable source IDs, version-checked updates, lifecycle transitions, and history/audit records.
- Added `GET/POST /api/v1/capabilities`, `GET /api/v1/capabilities/search`, `GET/PUT /api/v1/capabilities/{id}`, and lifecycle/history routes. Search is discovery-only and does not grant execution permissions.
- Added `scripts/import_capability_catalogue.py` to import planned entries idempotently while retaining their source IDs and leaving them in `PROPOSED`; the script has not been run against a production database.
- The source catalogue contains **1,230** entries across 30 departments (41 operations per department), not 1,200. Its entries remain planned and are not validated skills.
- **NOT VERIFIED:** Python tests, Ruff, migration against a legacy database, CI, production deployment, Jarvis task-start retrieval, semantic search, dashboard, or live capability execution. The current environment could not reach GitHub to clone the branch for local test execution. Do not report these as passed.

- Added capability registry counts (total records, departments, lifecycle counts) to the existing owner action center. This is a backend summary, not a standalone dashboard. The stats addition is newer than the successful run 938 and remains pending CI verification.

- Added a trusted local context-provider hook to the durable agent task queue. GhostCorp's task enqueue path now attaches up to five permission-filtered capability summaries, with an explicit execution-disabled flag. This is code added after CI run 938 and still requires a fresh CI run; no Jarvis autonomous execution or live deployment is claimed.
