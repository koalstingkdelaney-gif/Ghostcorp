# GhostCorp business operating ledger

**Record date:** 2026-12-21  
**State:** Initial operator baseline; not a claim of a launched service or revenue.  
**Canonical owner:** GhostCorp  
**Purpose:** Select and validate one practical first revenue offer using existing capabilities before expanding.

## Executive operating decision

**First offer to validate:** a fixed-scope small-business website health and conversion audit, followed only where requested by separately scoped repair work.

This is the best current candidate, not yet a proven winner. It matches existing backend foundations for website auditing, proposal drafting, a fixed rate card, customer requests, and approval-gated delivery. It addresses a clearly described customer problem already recorded in `docs/REAL-WORLD-PROBLEM-SOLUTIONS.md`: small businesses lose opportunities when sites are slow, broken, unclear, or difficult to use on phones.

**Do not sell or claim capabilities that are not verified.** The website audit workflow still needs egress controls/security review before accepting arbitrary user-submitted URLs. A live customer workflow and accessibility test suite remain incomplete, and no production host or live revenue has been verified.

## Evidence and assumptions

### Verified from current repository source
- The backend contains a website-audit foundation with URL/redirect checks, response size/time limits, and basic robots.txt handling. The README flags DNS rebinding risk and says network egress controls are needed before untrusted exposure.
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
| P0 | Audit URL fetcher and close DNS rebinding/egress gap | Regression tests for resolved-address pinning and blocked private/link-local destinations | BLOCKED pending implementation/security review |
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
