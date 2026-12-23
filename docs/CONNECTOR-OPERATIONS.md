# GhostCorp Connector Operations

**Status: implemented on feature branch; deployment and live adapter execution are not verified.**

This module adds a shared, owner-only operations registry for the connector ecosystem. It is built on the existing FastAPI application and existing `AGENCY_DB_PATH` SQLite database. It does not create a second database, scheduler service, or provider credential store.

## Design

1. **Connector registry** records connector identity, department, observed connection state, latest health state, check timestamp and sanitized evidence reference.
2. **Routine catalogue** stores named routines, cadence, participating connectors, operating mode and instructions.
3. **Routine run ledger** records planned/completed runs with globally unique idempotency keys and bounded evidence references.
4. **Approval ledger** records owner decisions for publishing, external messages, spending, payments, deletion, permission changes, production changes and external contact.
5. **Append-only event journal** records health checks, routine lifecycle and approval decisions. Database triggers reject normal UPDATE/DELETE operations on this journal.
6. **Owner-only API** uses the existing `require_federation_admin` gate and global pause switch.

## Connection-state vocabulary

- `verified`: a read-only account/resource check was observed in the ChatGPT connector environment during the 2026-12-22 connector inventory. This does not prove that the GhostCorp backend has provider API credentials.
- `unverified`: a connector tool is exposed, but account identity or live access was not confirmed.
- `available`: platform-level utility, not a provider account.
- Health begins as `unknown`. A connector must receive a timestamped check before it can be called healthy.

The registry intentionally stores no OAuth access tokens, refresh tokens, API keys, cookies, passwords, bank credentials or identity documents. ChatGPT-side OAuth credentials are not automatically transferable to the GhostCorp backend.

## Initial connector catalogue

### Verified account/resource observations
GitHub, Cloudflare, Supabase, Render, Vercel, Notion, Dropbox, Microsoft SharePoint, Microsoft Outlook, Wix, Figma and Metricool.

### Available but not account-verified
Gmail, Todoist, Adobe, Canva, ElevenLabs, Descript, Magnific, Higgsfield, RunComfy Image, RunComfy Image-to-Video, EmpirioLabs AI, TubeAlfred, vidIQ, Apollo.io, HoneyBook, PayPal, ChatGPT Ads Manager, Windsor.ai, Shop, Etsy, ChatGPT Finances, Alpaca, Binance, Blockscout, Remote Desktop Commander, Floot, Lovable, Firecrawl, Exa, Parallel, Undermind, Data, Bitdefender, Malwarebytes, PrivacyHawk, AJAXX Data Scrubber, ToolCheck, IsThisSpam, Rebound Scam Assistant, RelayShield Scam Checks, CertScore Privacy Scanner, Radar Lite, Ansvar Gateway, Daybreak Defense Factory, CookieYes, Neura Relay, Is It Legit, LinkedIn, Zillow, Kleinanzeigen, Soluvery, ProofX, SmartphoneKey and Make App.

### Platform utilities
Plugin Management, ChatGPT Files and ChatGPT Automations.

## Routine schedule

All intervals are minutes and are stored as routine metadata. The due endpoint is advisory until a separately provisioned worker claims and executes the work.

| Routine | Cadence | Mode | Scope |
|---|---:|---|---|
| Infrastructure health sweep | 15 minutes | Read-only | GitHub, Cloudflare, Supabase, Render, Vercel |
| Work queue inspection | 15 minutes | Read-only | GitHub, Supabase, Render |
| Connector health sweep | 60 minutes | Read-only | GitHub, Notion, Dropbox, SharePoint, Outlook, Wix, Figma, Metricool |
| Daily growth review | 24 hours | Draft-only | Metricool, vidIQ, TubeAlfred, Canva, Adobe, Descript |
| Daily sales operations review | 24 hours | Draft-only | Apollo, HoneyBook, Outlook, Notion |
| Daily finance reconciliation | 24 hours | Read-only | PayPal, Finances, Alpaca, Binance |
| Daily security and privacy review | 24 hours | Read-only | Cloudflare, GitHub and approved security connectors |
| Weekly creative asset review | 7 days | Draft-only | Figma, Canva, Adobe, ElevenLabs, Descript, Magnific, Higgsfield |
| Weekly access and permission review | 7 days | Read-only | Plugin Management, GitHub, Cloudflare, Supabase, Notion, Dropbox |
| Weekly backup and recovery review | 7 days | Read-only | Supabase, Dropbox, GitHub, Render |

## API

All endpoints below are owner-admin protected. Mutating routes also honor the existing global pause switch.

- `GET /api/connectors` — connector registry and connection-state counts.
- `GET /api/connectors/routines` — routine catalogue.
- `GET /api/connectors/due` — currently due routines; advisory only.
- `GET /api/connectors/runs` — bounded routine run history.
- `GET /api/connectors/events` — bounded append-only event history.
- `GET /api/connectors/approvals` — approval history.
- `POST /api/connectors/{connector_id}/health` — record a health result and evidence reference.
- `POST /api/connectors/routines/{routine_id}/runs` — create an idempotent planned run.
- `POST /api/connectors/runs/{run_id}/complete` — complete a planned run once.
- `POST /api/connectors/approvals` — request approval for a sensitive action.
- `POST /api/connectors/approvals/{approval_id}/decision` — record an owner approval or rejection.

Approval is an audit decision, not an execution command. An approved item does not itself publish, send, pay, delete, change access or deploy.

## Reliability and recovery policy

- Use one idempotency key per logical routine run. A duplicate key returns the existing run; the same key cannot be reused for a different routine.
- A run transitions once from `planned` to `succeeded`, `partial`, `failed` or `blocked`.
- Store evidence references, not copied secrets or unrestricted provider payloads.
- Mark stale/unavailable checks as unknown or needs-auth; do not convert missing data into zero activity.
- Retry read-only operations with bounded exponential backoff in the future worker. Never blindly retry side effects such as publishing, messaging, payments or deletion.
- Keep circuit breakers per provider so one outage does not block unrelated departments.
- Preserve provider-native audit IDs and idempotency references where available.
- Keep all paid spend at $0 unless a separately authorized budget and provider plan permit otherwise.
- Production writes, public content, external contact, money movement, permission changes and destructive actions require a fresh owner approval tied to the exact target and payload summary.
- Backups and restores require evidence and a tested restore path; a successful backup listing is not proof of recoverability.

## What is not yet implemented

- A deployed GhostCorp backend containing this branch.
- A separate scheduler/worker that claims due routines, applies leases, and executes adapter calls.
- Server-side provider adapters and OAuth credential provisioning for each external service.
- Live end-to-end tests against every connector.
- A shared dashboard in the website/VR client.
- Automatic retries/circuit breakers in the job execution path.

The current implementation is the persistent registry, routine definitions, run ledger, approval ledger, owner-only API and append-only audit foundation. Do not describe the entire connector fleet as automated or operational until the worker, provider adapters, CI and deployment gates are verified.


## Worker integration boundary

The repository already has a division-scoped durable agent task queue (`app/agent_runtime.py`) with serialized claims, lease tokens, bounded retries, dead-lettering, and lifecycle gating. The existing local-model worker (`app/worker.py` and `scripts/run_worker.py`) can process only its allowlisted internal drafting/research task types. It does not execute connector calls and must not receive general tool execution privileges.

Do not create a second general-purpose task queue for connector routines. The next implementation should add a narrow connector-routine dispatcher that reuses the existing task identity, lease, retry, audit, and lifecycle controls while keeping provider adapters separate. The dispatcher must:

1. Accept only registered routine IDs and an explicit adapter capability allowlist.
2. Start with read-only health and inventory checks; no outbound messages, publishing, payments, trading, deletion, permission changes, or production writes.
3. Bind every claimed run to a worker identity, lease, routine ID, idempotency key, and bounded evidence set.
4. Re-check the global pause and owner authorization immediately before each provider operation.
5. Record provider result, timestamps, actor, and sanitized evidence in the connector run/event ledger.
6. Fail closed when credentials, provider identity, adapter capability, or evidence is missing; do not infer healthy from an empty response.
7. Include concurrent-claim, lease-expiry, retry, dead-letter, pause, role-isolation, and secret-redaction tests before enabling a hosted worker.

Current boundary: the queue and local-model worker are implemented foundations; connector routine dispatch and provider adapters are not implemented. No always-on worker or hosted service is claimed.

## Connector dispatch preflight milestone

The isolated connector-routine-dispatch-preflight branch adds a pure preflight
policy for a future connector queue consumer. It is not a worker and does not
make provider calls.

- Accepts only the connector_routine task type and an explicit allowlist of
  read-only routine IDs.
- Requires a provisioned operator identity, matching division, a non-expired
  lease that is verified against the durable queue's claimed row, owner
  authorization, and a disabled global pause.
- Requires a minimal payload containing only a routine ID and bounded
  idempotency key.
- Requires a declared health_read or inventory_read adapter capability for
  every connector in the routine before returning a plan.
- Rejects draft-only and finance routines, missing adapters, extra task fields,
  stale leases, and incomplete identity. It never treats missing adapters as
  healthy and never invokes an adapter.

This is a policy boundary only. It does not claim that provider adapters,
lease renewal, routine ledger completion, retries, or a hosted dispatcher are
implemented. Those require a separately reviewed execution layer and tests
against the existing agent queue.
