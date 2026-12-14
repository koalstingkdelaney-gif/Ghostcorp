# Work log

## 2026-12-05 — initial foundation

Inspected backend `5db9905`, site `2a51e99`, GitHub PRs/workflows and selected official research. Added `app/ai_intelligence.py`, mounted its router in `app/main.py`, tests in `tests/test_ai_intelligence.py`, and this directory. Why: create a small auditable owner-only persistent catalog without implying discovery, model access or production approval. Local canonical test command: `.venv/bin/python -m pytest -q` — 207 passed, one warning; baseline 201 passed. No live source tests or deployments. Base commit above; current work's commit can be identified from `git log` containing this file, avoiding an impossible self-referential commit hash. Outstanding work: see STATUS and NEXT_STEPS.

## 2026-12-05 — security and contributor follow-up

Added AI-specific validation response redaction, explicit duplicate handling, URL and input validation, audit-failure rollback tests, and explicit Pydantic 2 requirement. Updated README, CONTRIBUTING.md, SECURITY.md, threat model and responsible discovery guidance. `.venv/bin/python -m pytest -q`: 215 passed, one upstream deprecation warning. No Docker, live service, security penetration test or deployment verification. Audit crawler DNS rebinding risk remains open; do not claim comprehensive SSRF protection.

## 2026-12-05 — workflow integrity and free developer tooling

Added transactional one-sale-per-request enforcement and an approval expiry recheck; tests cover API replay and concurrent SQLite instances. Added MIT-licensed Ruff as a pinned development-only dependency and CI undefined-name check. See `docs/OPEN-SOURCE-AND-REVENUE.md` for license, revenue and operational limits. This does not verify buyer identity, connect Gumroad or prove revenue. Existing DNS-rebinding risk remains open. Local Ruff check passed; full suite: 219 passed, one warning. A synthetic legacy SQLite migration test passed; no production migration or live checkout was verified.

## 2026-12-05 — consent-based customer intake

Added optional US region input, transactionally prepared private acknowledgment drafts on explicitly consented new inquiries, and an owner-only paginated/filterable intake API. No messages or payments are sent. Existing sale and proposal workflows remain; see `docs/NATIONAL-CUSTOMER-OPERATIONS.md`. Connected Supabase project health and migration metadata were checked read-only; Vercel personal projects were empty. Ruff check and 224 tests passed locally, with one dependency warning. No production database, checkout, host, website or provider connection was verified or changed.

## 2026-12-05 — public security intelligence foundation

Added owner-only GitHub public advisory refresh/list, unapproved manual bounty policy registry, and an opt-in one-shot scheduler command. GitHub advisory live check persisted 25 records in a temporary local database; no targets scanned or accounts created. Ruff passed; local suite 231 passed, one warning. Supabase health and Vercel personal/team project lists were inspected read-only. No deployments, customer signup, paid services, VR modifications or 24/7 runtime verified; see `docs/SECURITY-INTELLIGENCE-AND-CLOUD.md`.

## Bounty-case and audit-transport follow-up
Private owner-only idempotent case drafts link existing program records and optional quarantined artifacts by ID/hash; they do not authorize research, generate fixes, send email, or submit reports. The website audit now pins validated addresses at connection time and ignores environment proxies; local TLS, redirect, rebinding and proxy tests were added. Independent egress controls and review remain necessary. See `docs/BOUNTY-CASES.md`.

## Opt-in public collection worker
Added a persistent, owner-controlled schedule for the fixed GitHub advisory source, with lease fencing, transactional ingestion, crash recovery and server-aware backoff. The example service is not installed. The one-page source is not a general crawler or bounty feed; no signups are automated. See `docs/AUTOMATED-COLLECTION.md`.

## Local Ollama inventory and gateway transport
Added default-off, owner-only loopback inventory ingestion with persistent observations, digest history, conflict protection, fenced leases and transactional audit. The local gateway now ignores proxies, refuses redirects and requires a loopback origin. Tested with mocks and a local HTTP fake; no actual Ollama installation or model run. Gateway execution policy is not integrated with the catalog. See `docs/ai-intelligence/ollama-inventory.md`.

## Follow-up verification

Private registry-style route responses now explicitly prohibit caching, and CI includes a separate optional Meshtastic library contract job using mock radios. Local lint and 330 tests passed on Python 3.11 with the optional library installed; the added CI job, real Ollama, radio hardware, Docker and production deployment have not been verified locally.
