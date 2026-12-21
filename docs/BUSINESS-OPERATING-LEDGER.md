# GhostCorp business operating ledger

**Record date:** 2026-12-21  
**State:** Initial operator baseline; not a claim of a launched service or revenue.  
**Canonical owner:** GhostCorp  
**Purpose:** Select and validate one practical first revenue offer using existing capabilities before expanding.

## Executive operating decision

**First offer to validate:** a fixed-scope small-business website health and conversion audit, followed only where requested by separately scoped repair work.

This is the best current candidate, not yet a proven winner. It matches existing backend foundations for website auditing, proposal drafting, a fixed rate card, customer requests, and approval-gated delivery. It addresses a clearly described customer problem already recorded in `docs/REAL-WORLD-PROBLEM-SOLUTIONS.md`: small businesses lose opportunities when sites are slow, broken, unclear, or difficult to use on phones.

**Do not sell or claim capabilities that are not verified.** Current source documentation says the website audit workflow still needs egress controls/security review, a live customer workflow and accessibility test suite remain incomplete, and no production host or live revenue has been verified.

## Evidence and assumptions

### Verified from the current repository

- The backend contains a website-audit foundation with URL/redirect checks, response size/time limits, and basic robots.txt handling. The README flags DNS rebinding risk and says network egress controls are needed before untrusted exposure.
- Proposal drafts use an existing fixed rate card; proposals are drafts and sending remains gated.
- A customer service workflow exists in source: an owner triggers an audit, drafts a proposal, and manually shares a one-time customer approval link. Delivery is gated on customer acceptance and a provider-verified Gumroad sale mapped to the exact service product.
- Gumroad checkout exists as a separate store route. The backend sales verifier is documented as read-only and requires private provider configuration. No live token, production Ping, live checkout, refunds, fee reconciliation, or payout flow has been verified.
- The repository status record says no production host/live URL or verified customer revenue was established in its last status update. This must be rechecked on every operator run.

Source records:
- `docs/REAL-WORLD-PROBLEM-SOLUTIONS.md`
- `docs/CUSTOMER-TO-PRODUCT-PIPELINE.md`
- `docs/GUMROAD-INTEGRATION.md`
- `docs/STATUS.md`
- `README.md`

### External market observations (public pricing pages reviewed 2026-12-21)

Published website-audit offers demonstrate an existing paid category, with visible examples ranging from $149-$199 for focused audits, $250-$497 for other starter audits, and higher prices for broader/manual work. These are competitor asking prices, not verified sales, and scopes differ substantially.

- Calli Web Services lists focused audits at $149-$249 and a comprehensive audit starting at $560: https://calliweb.com/services/website-audit-services/
- BeingTechie lists an essential SEO audit from $199 and a comprehensive audit from $399: https://beingtechie.com/products/seo-audit-services
- Boon Digital Solutions lists a one-page audit at $250 and up to five pages at $450: https://boondigitalsolutions.com/website-audits/
- AppWT lists audits starting at $497: https://appwt.com/services/website-audit/

**Interpretation:** demand and willingness to pay are plausible, but not validated for GhostCorp. Price comparisons are not a license to promise equivalent manual testing, legal compliance, security certification, or conversion outcomes.

## Proposed minimum viable offer

**Working name:** GhostCorp Website Clarity Check

**Target buyer:** owner/operator of a small local service business with a public website and a clear contact/booking action.

**Deliverable (only after capability validation):**
1. A short, dated report covering publicly observable HTTPS/TLS status, availability, mobile layout observations, broken links on the agreed scope, page titles/headings/meta basics, contact/booking path clarity, and obvious performance signals.
2. Findings ranked by impact and confidence, with evidence URLs/screenshots where permitted.
3. A prioritized list of practical fixes.
4. Explicit limitations: no guarantee of rankings, leads, revenue, security, accessibility conformance, or legal compliance; no authenticated/private-area testing; no intrusive scanning; no handling of customer data.
5. Optional repair proposal as a separate customer-approved scope. Never silently include implementation in the audit.

**Initial scope hypothesis:** one public homepage plus up to four linked public pages. This is a proposed test boundary, not an existing product commitment.

**Price hypothesis:** test a low-friction one-time price only after the report quality, delivery time, costs, and checkout path are proven. Do not publish a price or create a Gumroad listing until the owner approves the customer-facing offer. No price is validated yet.

## Go/no-go gates

1. **Safety:** remediate/mitigate DNS rebinding and enforce network egress controls before accepting arbitrary user-submitted URLs. Until then, use controlled internal test targets only.
2. **Quality:** define reproducible checks and report templates; run tests; verify findings manually; record false positives and limitations.
3. **Delivery:** produce one complete sample report using an owned/test website or an explicitly authorized target. Do not scan third-party sites beyond passive public checks and applicable terms.
4. **Economics:** measure analyst time, compute/API costs, report production time, and expected support burden. Free-first means no hidden paid API calls.
5. **Checkout:** confirm a real product permalink, exact price/currency units, Gumroad configuration, webhook secret handling, and test-mode behavior. Never treat a test sale as revenue.
6. **Customer journey:** verify product page, scope, payment, delivery, refund/support terms, and customer approval gates end to end.
7. **Launch:** owner approval is required before public publication, outbound marketing, customer contact, live payment activation, or production deployment.

## Operator backlog

| Priority | Task | Acceptance evidence | State |
|---|---|---|---|
| P0 | Recheck current deployment, public site, Gumroad product links and backend runtime | Current dated evidence; distinguish live from source-only | DISCOVERED |
| P0 | Audit URL fetcher and close DNS rebinding/egress gap | Regression tests for resolved-address pinning and blocked private/link-local destinations | BLOCKED pending implementation/security review |
| P0 | Inspect fixed rate card and existing public service claims | Exact source paths, current scope and price units | IN_PROGRESS |
| P1 | Build a repeatable safe sample audit report | Report from controlled authorized test target with evidence and limitations | PLANNED |
| P1 | Measure delivery time and free-resource cost | Reproducible timing/resource log | PLANNED |
| P1 | Verify Gumroad product mapping and sale event in test mode | Exact permalink, currency/amount contract, signed event and idempotent reconciliation test | BLOCKED pending provider configuration |
| P1 | Validate buyer demand using permitted evidence | Consented interviews or owner-approved outreach; no fabricated demand | BLOCKED pending owner approval for contact |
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

Do not fill these fields with historical counts, simulations, test transactions, or estimates. Update only from current authoritative records.

## Operating rules

- One primary offer until it has repeatable delivery and evidence of demand.
- Do not create a second company/product merely to avoid fixing the first revenue loop.
- Do not publish, message prospects, run ads, create accounts, incur fees, or move money without the required owner authorization.
- Never claim a site is secure, accessible, compliant, faster, higher-ranking, or more profitable without scope-appropriate evidence.
- Each operator run must update this ledger with new evidence and concrete work. Repeatedly restating unchanged plans does not count as progress.
