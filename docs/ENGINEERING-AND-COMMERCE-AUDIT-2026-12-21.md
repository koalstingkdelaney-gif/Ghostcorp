# GhostCorp Engineering and Commerce Audit

**Audit date:** 2026-12-21 UTC  
**Audited branch:** `feat/rust-protocol-foundation`  
**Audited head before audit cleanup:** `f602cb5dab8bb15691799a069569d4ed69d7d8e5`  
**Status:** CI green at audited head; not production-ready; not deployed by this audit.

## Executive result

The repository has a working backend foundation and an isolated Rust worker transport, but it is not yet an autonomous commerce business. The product pipeline is a draft/validation/owner-decision registry. Gumroad integration verifies sales read-only. The ledger is simulation-only. No live checkout adapter, live settlement ledger, payout adapter, Cash App destination verification, or deposit reconciliation is implemented. The Rust worker only executes `worker_health_check`; unsupported task types are rejected/failed rather than executed.

## Verified CI at audited head

GitHub Actions for `f602cb5dab8bb15691799a069569d4ed69d7d8e5` completed successfully:
- GhostCorp agency tests: test suite, Ruff undefined-name check, backend Docker build and persistent-data smoke test passed.
- Meshtastic contract tests passed.
- Dependency advisory audit passed.
- Rust worker formatting, workspace build and tests passed.
- Rust protocol tests passed.

These checks establish the tested commit builds and passes its configured automated checks. They do not establish production deployment, external service connectivity, live payments, real customer sales, or bank deposits.

## Findings

### P0 — No live money movement

`app/ledger.py` explicitly identifies itself as simulation-only and reports `live_money_enabled: false`. It does not implement balanced double-entry accounting, provider settlement, payout requests, or bank reconciliation. Keep all live-money claims disabled until a provider-backed end-to-end test passes.

### P0 — Product pipeline does not publish or sell

`app/product_pipeline.py` stores product drafts, validation evidence, and owner decisions. Its own module contract says it does not publish listings or charge customers. The API response for approval explicitly returns `published: false`. A real catalog/listing adapter and checkout flow remain to be built.

### P0 — Gumroad adapter is read-only

`app/gumroad.py` verifies a Ping's sale ID against the authenticated Gumroad sales API and stores the provider-verified result. It does not create products, checkout sessions, refunds, payouts, or settlement reconciliation. Amounts are intentionally kept raw until provider units are confirmed.

### P1 — Worker execution is intentionally limited

`crates/ghostcorp-worker/src/main.rs` only accepts `worker_health_check`. This is a safe transport proof, not a general-purpose agent executor. Research, product creation, fulfillment, sales, and business tasks are not yet executed by the Rust worker.

### P1 — Webhook secret is embedded in the URL path

`/webhooks/gumroad/{ping_secret}` uses a high-entropy shared secret in the request path. This is protected by constant-time comparison and the sale is independently verified against Gumroad, but URL paths can appear in reverse-proxy/access logs and monitoring. Before live launch, verify provider webhook capabilities and move authentication to a supported signed-header mechanism where available; otherwise ensure URL-path redaction at every proxy/logging layer and rotate the secret after exposure.

### P1 — No verified Cash App payout path

No provider payout adapter or Cash App destination verification was found in the audited commerce modules. Cash App support depends on the provider, account type, payout rail, and completed onboarding. Never store account/routing data in Git, app logs, agent prompts, or chat.

### P1 — Draft PR is not merged or deployed

PR 80 remains open and draft. CodeRabbit reports that draft PRs are not automatically reviewed; its Verify feature also reports a billing update is needed. Successful CI does not replace human review or deployment verification.

### P2 — API module import cleanup

The audit found duplicate `os` imports and a mid-module `secrets` import in `app/main.py`. This was cleaned up in commit `8aae67f176837894dd16e7f66bfc7cc9b548879e`. The cleanup is stylistic and does not change runtime behavior.

## Required build sequence

1. Complete independent code review and resolve all review findings; keep PR draft until the implementation and scope are reviewed.
2. Add a provider-neutral interface with explicit capabilities for hosted checkout, payment lookup, webhook verification, refund/dispute lookup, balance lookup, payout request, and payout status.
3. Add one sandbox provider adapter and tests for valid/invalid signatures, replay, duplicate events, amount/currency mismatch, refunds, disputes, timeouts, and provider API failures.
4. Replace the simulation-only ledger for live transactions with an append-only double-entry journal and immutable reversal entries. Keep simulated and live data isolated.
5. Add order, fulfillment, provider balance, payout, and reconciliation state machines. Pending/failed transfers must never be reported as deposits.
6. Add approved product listing synchronization and hosted checkout; do not let agents publish unreviewed claims or change prices outside owner-set bounds.
7. Add payout controls with verified provider destination IDs, reserve/fee/refund handling, transaction caps, idempotency, audit trails, and a kill switch. Require owner approval for onboarding and payout-destination changes.
8. Run sandbox end-to-end tests, then enable a limited live test only after owner onboarding and explicit live-transaction authorization.
9. Confirm a real customer payment, provider settlement, payout, and destination deposit before claiming the money loop works.

## Operational controls required before autonomy

- least-privilege service credentials, stored only in the deployment secret manager;
- no card data, bank passwords, Cash App credentials, or raw account/routing details in GhostCorp;
- owner-approved product families, pricing bounds, refund rules, contact permissions, and spending limits;
- per-agent and per-division isolation, signed/verified provider events, replay protection, and idempotent accounting;
- daily provider-to-ledger reconciliation, anomaly alerts, backups, restore tests, and a global pause switch;
- accurate dashboard separation of gross sales, refunds, fees, taxes, costs, reserves, net proceeds, payout requested, payout settled, and deposit confirmed.

## Release decision

**Not approved for live commerce or unattended payouts.** Continue development in tests/sandbox. No production deployment, payment acceptance, Cash App connection, revenue, or bank deposit is claimed by this audit.

## Follow-on implementation — read-only Gumroad catalog inventory

Commit `23832440987ae6eb7385e4b77457bf825b90c517` adds a bounded read-only Gumroad product-catalog request to the existing `GumroadSales` adapter. Commit `6befa64bb8b3e5bc2ec5dcbeabec747670bd721b` exposes it at owner-authenticated `GET /api/gumroad/products`, and commit `06ec01a709d61271387b5c74f3818e1de4c0fcc3` adds adapter and route tests.

The catalog response is allowlisted to product ID, permalink, name, raw price, currency, publication flag, and URL. It does not expose buyer data or provider credentials. The endpoint is inventory-only: it does not create, edit, publish, disable, or delete products. It does not infer that an approved GhostCorp draft exists on Gumroad. Price values remain raw pending a verified provider-unit contract.

CI was triggered for the latest commit; its final result must be checked before treating these changes as verified. The live-commerce release decision remains unchanged: no checkout, settlement ledger, payout, Cash App destination verification, or bank-deposit reconciliation is enabled.
