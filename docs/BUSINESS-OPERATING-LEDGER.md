# GhostCorp business operating ledger

**Record date:** 2026-12-21  
**State:** Initial operator baseline; not a claim of a launched service or revenue.  
**Canonical owner:** GhostCorp  
**Purpose:** Select and validate one practical first revenue offer using existing capabilities before expanding.

## Executive operating decision

**First offer to validate:** a fixed-scope small-business website health and conversion audit, followed only where requested by separately scoped repair work.

This is the best current candidate, not yet a proven winner. It matches existing backend foundations for website auditing, proposal drafting, a fixed rate card, customer requests, and approval-gated delivery. It addresses a clearly described customer problem already recorded in `docs/REAL-WORLD-PROBLEM-SOLUTIONS.md`: small businesses lose opportunities when sites are slow, broken, unclear, or difficult to use on phones.

**Do not sell or claim capabilities that are not verified.** The audit transport already validates public DNS answers and pins each socket to the validated numeric IP; redirects are re-resolved. Existing local tests cover DNS rebinding and mixed public/private answers. Network egress controls remain defense in depth before arbitrary customer URLs are accepted. A new fail-closed robots.txt fix and regression tests are in draft PR #88; CI is pending. A live customer workflow and accessibility test suite remain incomplete, and no production host or live revenue has been verified.

## Evidence and assumptions

### Verified from current repository source
- The backend contains a bounded website-audit transport with URL/redirect checks, response size/time limits, public-address validation, connection-time DNS pinning, proxy bypass, and TLS hostname verification. `tests/test_audit_transport.py` covers pinned resolution, redirects, mixed public/private DNS, proxy bypass and TLS verification. The former README DNS-rebinding warning was stale; it is corrected in PR #88. A robots.txt fail-open condition was found and is being corrected in PR #88. Network egress controls remain defense in depth before untrusted exposure.
- Proposal drafts use an existing fixed rate card; proposals are drafts and sending remains gated.
- A customer service workflow exists in source: an owner triggers an audit, drafts a proposal, and manually shares a one-time customer approval link. Delivery is gated on customer acceptance and a provider-verified Gumroad sale mapped to the exact service product.
- Gumroad checkout exists as a separate store route. The backend sales verifier is documented as read-only and requires private provider configuration. No live token, production Ping, live checkout, refunds, fee reconciliation, or payout flow has been verified.
- No production host/live URL or verified customer revenue is established by the last available status record. Recheck this on every operator run.

Source records: `docs/REAL-WORLD-PROBLEM-SOLUTIONS.md`, `docs/CUSTOMER-TO-PRODUCT-PIPELINE.md`, `docs/GUMROAD-INTEGRATION.md`, `docs/STATUS.md`, and `README.md`.

### External market observations
Public competitor pricing pages reviewed 2026-12-21 show published website-audit asking prices from roughly $149 to $497 and higher, depending on scope. These are asking prices, not verified sales, and scopes differ:
- https://calliweb.com/services/website-audit-services/
- https://beingtechie.com/products/seo-audit-services
- https://boondigitalsolutions.com/website-audits/
- https://appwt.com/services/website-audit/

**Interpretation:** a paid category exists, but demand and willingness to pay for GhostCorp remain unvalidated.

## Proposed minimum viable offer

**Working name:** GhostCorp Website Clarity Check  
**Target buyer:** owner/operator of a small business with a public website and a clear contact or booking action.

Potential deliverable, only after capability validation:
1. A short, dated report covering publicly observable HTTPS/TLS status, availability, mobile layout observations, broken links within agreed scope, page titles/headings/meta basics, contact/booking path clarity, and obvious performance signals.
2. Findings ranked by impact and confidence, with evidence URLs/screenshots where permitted.
3. Prioritized practical fixes.
4. Clear limitations: no guarantee of rankings, leads, revenue, security, accessibility conformance, or legal compliance; no authenticated/private-area testing; no intrusive scanning; no handling of customer data.
5. Optional repair proposal as a separate customer-approved scope.

Initial scope hypothesis: one public homepage plus up to four linked public pages. This is not yet a validated commitment. No price is validated. Do not publish an offer, listing, or price until the delivery quality, cost, scope, and checkout are verified and the required launch approval is obtained.

## Go/no-go gates

1. **Safety:** mitigate DNS rebinding and enforce network egress controls before accepting arbitrary user-submitted URLs. Until then, use controlled internal test targets only.
2. **Quality:** define reproducible checks and report templates; run tests; verify findings; record false positives and limitations.
3. **Delivery:** produce one complete sample report using an owned/test website or explicitly authorized target.
4. **Economics:** measure delivery time, compute/API costs, report production time, and expected support burden. No hidden paid API calls.
5. **Checkout:** confirm product permalink, exact price/currency units, provider configuration, webhook signature handling, idempotency, and test-mode behavior.
6. **Customer journey:** verify product page, scope, payment, delivery, refund/support terms, and approval gates end to end.
7. **Launch:** owner approval remains required for public publication, advertising, live payment activation, and production deployment. **The owner has explicitly authorized individualized customer/partner outreach through already-connected authorized business channels.** Outreach does not authorize account creation, paid spend, contract acceptance, identity verification, or money movement.

## Operator backlog

| Priority | Task | Acceptance evidence | State |
|---|---|---|---|
| P0 | Recheck current deployment, public site, Gumroad product links and backend runtime | Current dated evidence; distinguish live from source-only | DISCOVERED |
| P0 | Verify audit transport and enforce robots.txt fail-closed policy; retain network egress controls as defense in depth | Existing DNS-pinning tests plus PR #88 robots 4xx/5xx/network-failure tests pass in CI; egress controls documented before public arbitrary-URL exposure | CI_TESTED in draft PR #88; not merged; host egress controls still unverified |
| P0 | Inspect fixed rate card and existing public service claims | Exact source paths, current scope and price units | IN_PROGRESS |
| P1 | Build a repeatable safe sample audit report | Report from controlled authorized test target with evidence and limitations | PLANNED |
| P1 | Measure delivery time and free-resource cost | Reproducible timing/resource log | PLANNED |
| P1 | Verify Gumroad product mapping and sale event in test mode | Exact permalink, currency/amount contract, signed event and idempotent reconciliation test | BLOCKED pending provider configuration |
| P1 | Validate buyer demand through individualized, owner-authorized outreach | Prospect source, sent-message record, response/opt-out tracking | AUTHORIZED; sender/channel availability must be verified |
| P2 | Prepare landing-page and marketing copy | Accurate claims and owner-reviewed draft | PLANNED |
| P2 | Launch and publish offer | Owner approval plus all safety, delivery, checkout gates passed | BLOCKED pending approval |

## Revenue and funnel baseline

| Metric | Verified baseline |
|---|---:|
| Live customers | Not established |
| Live orders | Not established |
| Settled revenue | Not established |
| Refunds/chargebacks | Not established |
| Net profit | Not established |
| Qualified leads | Not established in current live records |
| Production availability | Not verified |

Do not fill these fields with simulations, test transactions, or estimates.

## Operating rules
- One primary offer until it has repeatable delivery and evidence of demand.
- Do not create another product merely to avoid fixing the first revenue loop.
- Customer outreach is authorized as described above; use only connected authorized channels, truthful individualized messages, appropriate public business contacts or lawful consent, rate limits, and immediate opt-out handling. Do not impersonate the owner, bulk-spam, scrape private contact data, or create accounts.
- Public publishing, advertising, paid spending, production deployment, account creation, contracts, identity checks, and money movement remain approval-gated.
- Never claim a site is secure, accessible, compliant, faster, higher-ranking, or more profitable without scope-appropriate evidence.
- Each operator run must update this ledger with new evidence and concrete work.


## Funding and free-assistance review (checked 2026-12-21)

### Verified no-cost assistance
- **Indiana SBDC:** no-cost, confidential startup advising and market-research assistance are available to founders, including people who have not yet registered a business. Source: https://www.in.gov/isbdc/services/start-your-business and https://www.in.gov/isbdc/about/
- **IEDC SSBCI Technical Assistance:** free financial/accounting advising and help preparing capital applications; this is assistance, not a grant or cash award. Eligibility/provider fit must be confirmed with the selected provider. Source: https://www.iedc.in.gov/ssbci/ssbci-technical-assistance

### Grant and financing status
- **Indiana Technical Assistance Program (INTAP) 2026:** up to $15,000 in eligible professional services paid directly to the selected vendor, not unrestricted cash. The published 2026 application deadline was February 18, 2026; work had to be completed July 1 through December 31, 2026. Eligibility required an Indiana SBDC client, Indiana headquarters, for-profit status and an Indiana-based registered vendor; at least 50% matching funds were strongly suggested. This cycle is closed as of this review and is not a currently actionable grant. The 2027 cycle is not yet verified. Source: https://www.in.gov/isbdc/programs/intap/
- **Indiana SSBCI / Legend Fund:** financing/loan-participation and investment programs, not grants. The official page describes loans for startup costs and working capital; repayment and lender underwriting apply. Not pursued because no debt or investment is authorized. Source: https://www.iedc.in.gov/ssbci
- **No currently open, verified grant specifically available to GhostCorp as a pre-revenue Indiana sole proprietor was established in this review.** Do not treat generic grant directories, loans, reimbursements, or technical assistance as grant awards.

## Free hosting review (checked 2026-12-21)

| Provider / service | Verified free limits and constraints | Fit for current FastAPI + durable worker |
|---|---|---|
| Cloudflare Workers Free + D1 + Queues | Workers: 100,000 requests/day, 10 ms CPU/invocation, 128 MB memory. D1: 5 million rows read/day, 100,000 rows written/day, 5 GB total included storage, 10 databases. Queues: 10,000 operations/day and 24-hour message retention on Free; consumers have bounded execution. Sources: https://developers.cloudflare.com/workers/platform/limits/ ; https://developers.cloudflare.com/d1/platform/pricing/ ; https://developers.cloudflare.com/queues/platform/pricing/ | Best $0 candidate for a deliberately ported edge/API adapter and short-lived durable event processing. It is not a drop-in persistent Python/FastAPI host, not a continuously running worker, and 24-hour queue retention is too short to be the only system of record. Keep canonical business records exportable and reconcile before using as primary queue. |
| Oracle Cloud Always Free | Always Free includes up to two AMD Micro VMs or up to 2 OCPU/12 GB RAM Ampere A1 equivalent in the home region. Capacity may be unavailable. Account creation generally requires a mobile phone and credit card; the $300 trial is time-limited and is not Always Free. Sources: https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier.htm and https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm | Technically the strongest candidate for running the existing FastAPI app and a bounded worker persistently, subject to actual capacity and account eligibility. Blocked under current $0/no-new-account constraints because signup requires a credit card and owner approval. No account or VM created. |
| Railway Free | $0 plan, $5 usage credit each month, no card; up to 1 vCPU/0.5 GB per service and 0.5 GB volume. Services sleep after 5-10 minutes without outbound traffic and stop when monthly usage is exhausted. Source: https://docs.railway.com/pricing/free-plan | Useful for previews and intermittent demos, not a dependable always-on worker. Keeping outbound activity alive consumes usage and can exhaust the $5 allowance. |
| Render Free | Free web services spin down after 15 minutes without inbound traffic, take about a minute to wake, and have ephemeral filesystems; Render says not to use Free instances for production. Source: https://render.com/docs/free | Preview/testing only. Not suitable for durable queue workers or local SQLite persistence. |
| Koyeb Free | One free web-service instance per organization, 512 MB RAM, 0.1 vCPU, 2 GB SSD; no worker service or persistent volumes; scales to zero after one hour without traffic. Source: https://www.koyeb.com/docs/reference/instances | Preview only, not a persistent worker host. |
| Supabase Free | Postgres free tier includes 500 MB and 5 GB egress, but inactive projects may pause after a week; database hosting does not host the FastAPI process. Sources: https://supabase.com/pricing and https://supabase.com/kb/faqs/platform/free-project-pausing | Suitable as a small managed database for a test/low-activity app, not a FastAPI application host or always-on worker. |

**Hosting decision:** no reliable, always-on, zero-owner-spend host for the existing FastAPI app and persistent worker has been verified under the current constraints. Keep GitHub Actions for bounded CI only. Cloudflare Workers/D1/Queues is the most viable free path for a separate edge-native adapter after contract tests; Oracle Always Free is the only reviewed option with conventional VM compute but is blocked by card/account verification and capacity. Do not deploy or provision anything in this review.


## Live CRM and integration reconciliation (checked 2026-12-21)

### Supabase-backed records
- The connected GhostCorp Supabase project reports `ACTIVE_HEALTHY` in `us-east-1`.
- Ten public GhostCorp tables were listed; all ten report RLS enabled.
- A read-only metadata query found no policies and no table grants to the `anon` or `authenticated` roles. This is deny-by-default for client roles; the intended access path is the backend service role. No secret value was read or exposed.
- Aggregate CRM counts only (no names, emails, phone numbers or row contents were read): **4 leads**, all `status=ready`, `contact_channel=email`, `contact_permission=not_recorded`; **0 proposals**, **0 jobs**, **0 email suppressions**, **0 prospect suppressions**.
- These four records are leads, not qualified opportunities or customers. Because contact permission/source basis is not recorded, none is eligible for automated outreach under the current CRM state.
- No invoice, order, settlement, refund, fee, payout or revenue record was verified in the connected data. Revenue remains unestablished.

### Runtime integration status
- The backend source contains an opt-in `SupabaseAgencyStore` selected only when `AGENCY_STORE_BACKEND=supabase` and both private `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` values are configured.
- `render.yaml` declares `AGENCY_STORE_BACKEND=supabase`, the project URL and a secret placeholder for `SUPABASE_SERVICE_ROLE_KEY`; this is a source blueprint, not evidence that a Render service exists or that the secret is configured.
- The same blueprint sets `AGENCY_DB_PATH=/tmp/agency.db` and a Free Render plan. Render Free filesystems are ephemeral; legacy subsystems that still rely on SQLite would not have durable persistence there. The current deployment docs also state that Render service selection, persistent storage, production host, reverse proxy, OAuth and provider setup remain unverified.
- A Render workspace is available in the connected account, but no workspace is selected. The connector requires owner confirmation before listing services; no workspace or service was selected or changed.
- Gmail profile/sending-identity lookup returned an internal connector error. No authorized sender identity was verified and no outreach was sent.

### Immediate commercial blockers
1. The four existing leads have `contact_permission=not_recorded`; verify their public business contact provenance and add an explicit, auditable contact-basis state before outreach. Do not convert these records to opt-in without evidence.
2. Confirm the Render workspace to inspect whether any service actually exists. Do not deploy, change plan, add a disk, or configure secrets.
3. Verify a sender identity through the connected Gmail account before any outreach. If the connector remains unavailable, keep outreach queued.
4. The website-audit PR #88 is now CI_TESTED, but it remains a draft and unmerged. Network-level egress controls and deployed customer journey remain unverified.

## Current operator run handoff (2026-12-21)

- Business offer remains **GhostCorp Website Clarity Check**, a hypothesis only; paid demand and willingness to pay are unvalidated.
- Live customers, live orders, qualified leads in a verified CRM, settled revenue, refunds, fees, cash balance and profit remain **not established**.
- The website audit arbitrary-URL SSRF/DNS-rebinding blocker remains P0; use only controlled, explicitly authorized targets until fixed and security-tested.
- Gmail profile/sending identity lookup was attempted but the connected Gmail tool returned an internal error. No sender identity was verified, no outreach was sent, and no customer/payment notice was sent.
- The owner-supplied Cash App payment URL may be used only with a verified invoice and exact amount; no verified receivable was found in this run, and the URL's destination has not been independently tested.
- Next business action: qualify a small number of public small-business prospects only after confirming an authorized sender identity and an accurate service delivery workflow. Next engineering action: remediate and regression-test the audit URL fetcher before exposing arbitrary URL input.
