# Customer operations: consent-based nationwide foundation

Status 2026-12-05: **implemented and locally tested, not deployed or proven to acquire customers**. The existing website-service workflow is the authority; this does not create a second checkout, store, database or outbound campaign.

## What runs automatically in code

1. `POST /api/public/website-audit-requests` accepts an existing service request only when the customer explicitly permits contact. Existing forms remain compatible; an optional `region_code` accepts a US state, DC, or territory postal code. Region is supplied by the customer, not inferred from IP. Missing region remains unknown. The existing keyed-IP rate limit and pause gate apply.
2. Within the same SQLite transaction as the request and rate-limit update, the backend records the permission, region and a simple acknowledgment **draft**. The draft is private and deterministic; it is not sent. If persistence fails the transaction rolls back. The message does not promise a result, price, live service, or payment.
3. `GET /api/service/intake` is owner-gated, `Cache-Control: no-store`, bounded by `limit` (1–100) and `offset`, with optional `region_code` filter. It displays current request status, contact details, recorded consent and draft. Older records have `null` consent/draft, not assumed permission. Internal calls that lack explicit permission also get no draft. Do not send to an address solely because it exists in a legacy record.
4. The existing owner triggers audit/proposal creation, shares an approval link, and the customer accepts or declines. No crawl or outreach is started by intake. The audit pins validated destinations; independent network egress controls and security review are still required before exposing crawling to untrusted users.
5. Existing Gumroad checkout and read-only verified-sale adapter remain the payment route. The owner must confirm that a sale belongs to the right customer; product, amount and currency matching alone does not establish purchaser identity. One sale reference cannot be reused across service requests. No charge, refund, checkout publication, sale matching, proposal sharing, fulfillment or message send is automated by the new intake.

The queue describes **requests**, not customers, orders, revenue, conversion or national coverage. It does not discover prospects, publish advertising or bring visitors to the website. Draft creation is automatic within the API process; no scheduler or 24/7 worker has been deployed. Existing website form has not been modified to collect optional region codes.

## Getting actual customers responsibly

Use existing website and store links, with truthful nationwide messaging only for services genuinely deliverable in the customer's location. Share approved service pages through relevant, consenting channels; don't buy leads, spam, invent testimonials or send messages without applicable permission and review. Record source attribution only through a separately designed consent- and privacy-aware mechanism. Measure actual visitors, submitted requests, approvals, verified payments, refunds and completed delivery with evidence; do not treat drafts as sales or assume request consent includes general marketing.

## Existing-account and go-live checks

- Arena's connected Supabase account was inspected read-only on 2026-12-05: a GhostCorp project exists, DB and REST report healthy, and the two foundation migrations are listed. **This does not verify that the existing SQLite backend, customer workflow, or production site is connected to it.** No migration or database data was changed.
- Vercel's personal-scope project listing returned no projects in this session; team scopes were not inspected. This does not prove no hosting exists elsewhere. Gmail is available to this conversation, but that connector is not a continuously operating backend mail service and is not wired to these drafts.
- Check the actual backend host, domain routing, durable storage, backups, owner auth and monitoring. Existing Supabase cannot be substituted for SQLite without a tested migration/cutover. Avoid ephemeral storage and paid infrastructure without approval.
- Verify existing Gumroad ownership, the read-only token, Ping routing, product allowlist and exact package mapping in the deployment's secret manager. Do not place credentials in code or chat. Verify an authorized real sale and refund path before making live claims; never run a paid test without approval.
- Resolve SSRF risk and purchaser-to-request matching, review applicable marketing, privacy and consumer rules, and get explicit approval for any paid ads, publishing, third-party data transfer or deployment. No additional account reconnection is requested unless a specific verified blocker requires it.

## Local verification

`.venv/bin/python -m pytest -q` tests intake consent, owner access, region filtering, persistence, atomic rollback, pause and concurrent rate limiting, alongside mocked existing Gumroad and service-flow tests. No production or live provider verification is implied.

## Remaining reliability work

The public submission endpoint does not yet support a client idempotency key;
a retry after an ambiguous network failure can create another request. No
unsubscribe/revocation workflow or automated mail connector is implemented.
A production acquisition system also needs customer-identity payment matching,
refund/delivery race protection, source attribution, and a reviewed frontend
that safely renders untrusted text. These gaps must not be represented as
solved by the intake draft.
