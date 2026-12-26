# GhostCorp business operating ledger

**Record date:** 2026-12-21  
**State:** Initial operator baseline; not a claim of a launched service or revenue.  
**Canonical owner:** GhostCorp  
**Purpose:** Select and validate one practical first revenue offer using existing capabilities before expanding.

## Executive operating decision

**Primary first-revenue offer: The Playbook — Studio Edition, $29 USD one-time.**

The existing product page and Gumroad checkout were opened on 2026-12-21. The checkout displayed the correct product title, $29 price, and a 20-page instant-download PDF description. This is a real public offer and an accessible checkout path, making it a lower-delivery-cost first-sale candidate than a performed audit service.

**Status is OFFER, not revenue-validated.** No test purchase or seller-side download was performed; actual file delivery, provider fees, refund behavior, orders, and settlement remain unverified. A checkout page is not a sale.

Keep the website health/clarity audit as a secondary service hypothesis. It requires a verified production host, network egress controls, a sample report, repeatable QA, and a separately scoped customer authorization. Defer AI Break-Test and other performed security services because their authorization and delivery risks are higher.

Do not expand the catalog or launch additional offers until the flagship product has verified delivery and measurable buyer outcomes.

**Do not sell or claim capabilities that are not verified.** The audit transport already validates public DNS answers and pins each socket to the validated numeric IP; redirects are re-resolved. Existing local tests cover DNS rebinding and mixed public/private answers. Network egress controls remain defense in depth before arbitrary customer URLs are accepted. Draft PR #88 makes robots.txt handling fail closed and passed CI; it remains unmerged. A live customer workflow and deployed service remain unverified.

## Evidence and assumptions

### Verified from current repository source
- The backend contains a bounded website-audit transport with URL/redirect checks, response size/time limits, public-address validation, connection-time DNS pinning, proxy bypass, and TLS hostname verification. `tests/test_audit_transport.py` covers pinned resolution, redirects, mixed public/private DNS, proxy bypass and TLS verification. The former README DNS-rebinding warning was stale; it is corrected in PR #88. A robots.txt fail-open condition was found and is being corrected in PR #88. Network egress controls remain defense in depth before untrusted exposure.
- Proposal drafts use an existing fixed rate card; proposals are drafts and sending remains gated.
- A customer service workflow exists in source: an owner triggers an audit, drafts a proposal, and manually shares a one-time customer approval link. Delivery is gated on customer acceptance and a provider-verified Gumroad sale mapped to the exact service product.
- Gumroad checkout exists as a separate store route. The backend sales verifier is documented as read-only and requires private provider configuration. No live token, production Ping, live checkout, refunds, fee reconciliation, or payout flow has been verified.
- No production host/live URL or verified customer revenue is established by the last available status record. Recheck this on every operator run.

Source records: `docs/REAL-WORLD-PROBLEM-SOLUTIONS.md`, `docs/CUSTOMER-TO-PRODUCT-PIPELINE.md`, `docs/GUMROAD-INTEGRATION.md`, `docs/STATUS.md`, and `README.md`.

### External market observations and demand confidence

The existing buyer-demand evidence ledger was compiled 2026-09-29 and contains 25 public sources on agent governance, observability, spend control, and venture-studio tooling. It includes category-level practitioner pain signals and comparable paid products, but some sources are secondary or community posts. It does **not** prove product-specific demand, buyer intent, or sales for the Studio Edition.

The public product listing and accessible checkout establish that an offer exists, not that customers are buying it. No direct buyer interview, qualified purchase intent, order, or product-specific conversion data was verified in this run.

Website-audit competitor prices previously reviewed are secondary research only and not the selected first offer. Their scopes differ and those prices were not revalidated in this run.

## Proposed minimum viable offer

**Product:** The Playbook — Studio Edition  
**Target buyer:** venture studios, AI-native founders, and platform teams shipping multi-agent systems to production.  
**Problem:** teams need practical policy templates, approval gates, spend controls, audit schemas, and a rollout sequence before agents touch money, data, or external systems.  
**Value:** a self-serve governance toolkit with templates, validation schemas, a vendor/capability worksheet, a 14-day rollout, and a first-customer kit.

**Advertised deliverables on the public Gumroad listing (checked 2026-12-21):**
1. 20-page PDF.
2. Six fill-in policy templates.
3. Two validation schemas: plan bound and audit row.
4. Vendor matrix plus capability-tiering worksheet.
5. 14-day rollout with acceptance criteria.
6. First-customer kit with pricing guidance, funnel math, and an outreach template.

**Price:** $29 USD one-time, as displayed by the public checkout.  
**Delivery:** Gumroad instant PDF download, as stated by the seller listing; not independently tested.  
**Distribution:** existing ghostcorpnet.com product page and Gumroad checkout. The free MIT playbook and Agent Bounds Checklist are the $0 entry points.  
**Cost/margin:** digital delivery suggests low marginal fulfillment cost, but Gumroad fees, taxes, refunds, support time, and net margin are not verified.  
**Funnel stage:** public listing and checkout accessible; product file delivery, orders, and repeatability not verified.

The product is a self-serve PDF. It is not a performed security audit, custom code, consulting, legal advice, or a certification. The product page copy is being aligned with the Gumroad seller listing in draft PR #18; no public deployment was made.

**Secondary service hypothesis:** GhostCorp Website Clarity Check for small businesses with a public website and clear contact/booking path. Do not sell until the production host, egress policy, sample report, scope, delivery time, and customer journey are verified.

## Go/no-go gates

1. **Copy accuracy:** product page, structured data, and page generator must match the public Gumroad listing; PR #18 adds a regression test.
2. **Fulfillment:** verify the actual PDF asset and download path from the owner-authorized seller view. Do not make a purchase or access seller credentials without approval.
3. **Customer journey:** confirm the product page, checkout, license, delivery, support and refund information end to end. A public checkout GET is not a test transaction.
4. **Terms:** the page currently says "All sales final — no refunds." Have a qualified advisor review this wording; do not assume it overrides mandatory consumer rights.
5. **Economics:** verify provider fees, taxes, refunds, support time, and net proceeds from provider-authoritative records before calculating margin.
6. **Acquisition:** verify an authorized GhostCorp sender and lawful public business contact provenance. Four CRM leads currently have contact permission not recorded; none is eligible for automated outreach.
7. **Launch:** owner approval remains required for public publishing, advertising, live payment activation, production deployment, account/identity changes, and financial actions. Individualized outreach is pre-authorized only through an already-connected, verified sender and permitted business contacts.

## Operator backlog

| Priority | Task | Acceptance evidence | State |
|---|---|---|---|
| P0 | Verify actual Studio Edition PDF and Gumroad delivery from authorized seller view | Asset integrity, page count, contents, successful delivery evidence; no purchase by operator | BLOCKED pending seller-side access/owner verification |
| P0 | Align product page and generator with live seller listing | Regression test passes in CI; PR #18 reviewed; no unsupported claims | IN_PROGRESS in draft PR #18; CI pending |
| P0 | Restore storefront canonical health and sitemap | Main-branch health check, canonical sitemap and robots probes pass after approved merge | CI_TESTED in draft PR #17; not merged |
| P0 | Restore website/VR repository integrity and current Admin PWA checks | Manifest and Admin PWA static checks pass after approved merge | CI_TESTED in draft PR #63; not merged |
| P0 | Verify sender and qualify current CRM leads | Sender identity verified; public business source and contact basis recorded; opt-out checks pass | BLOCKED: Gmail connector error; 4 leads have contact_permission=not_recorded |
| P0 | Verify actual backend host/runtime and durable storage | Selected Render workspace, service state, health, persistence and secret configuration verified without exposing secrets | BLOCKED: owner must select Render workspace; no production host verified |
| P1 | Validate first buyer demand through targeted, compliant outreach | Individually researched prospects, authorized sender, sent-message receipts, replies and opt-outs | PLANNED; no outreach sent |
| P1 | Reconcile Gumroad orders and financial outcomes | Provider-confirmed orders, refunds, fees, settlement and net proceeds | BLOCKED pending authorized seller/payment records |
| P1 | Prepare channel-specific educational content | Fact-checked draft, source/rights check, approval before public posting | PLANNED |
| P2 | Develop Website Clarity Check as a secondary offer | Egress controls, sample report, repeatable QA, cost/time and separate authorization | DEFERRED |
| P2 | Expand AI Hive/VR/other product lines | Only after first offer delivery and demand gate passes | DEFERRED |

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

- **Primary offer:** The Playbook — Studio Edition, $29 USD one-time. Public product page and Gumroad checkout were opened; seller page describes a 20-page instant PDF. Delivery and sales are not verified.
- **Customer funnel:** Supabase has 4 leads, all ready/email with contact_permission=not_recorded; 0 proposals, 0 jobs, 0 suppressions. No lead is outreach-eligible under current CRM state. Gmail sender lookup returned an internal connector error; 0 messages were sent.
- **Revenue:** no verified customers, orders, gross sales, refunds, provider fees, settled funds, net proceeds, or profit. No receivable was verified. No Cash App or bank payment notice was sent.
- **Product PR:** [Ghostcorpnet.com PR #18](https://github.com/koalstingkdelaney-gif/Ghostcorpnet.com/pull/18) aligns the page generator, product page, and growth engine; static content inspection passed, CI is queued. No public deployment occurred.
- **Storefront health:** [Ghostcorpnet.com PR #17](https://github.com/koalstingkdelaney-gif/Ghostcorpnet.com/pull/17) fixes the stale health-check host and legacy sitemap-index URLs; PR CI passed. Main scheduled health checks remain failing until approved merge/deployment.
- **Website/VR integrity:** [ghostcorpnet-site PR #63](https://github.com/koalstingkdelaney-gif/ghostcorpnet-site/pull/63) restores the missing manifest and replaces stale System Hub checks with Admin PWA static checks; PR CI passed. Main remains failing until approved merge.
- **Backend governance:** [Ghostcorp PR #87](https://github.com/koalstingkdelaney-gif/Ghostcorp/pull/87) updates the business/work ledgers and 17-repository inventory; repository-integrity CI passed. [Ghostcorp PR #88](https://github.com/koalstingkdelaney-gif/Ghostcorp/pull/88) fixes robots.txt fail-open behavior; full CI passed (466 passed, 2 skipped, 1 warning). Both remain drafts/unmerged.
- **Funding:** no currently open, verified grant for GhostCorp was found. Indiana SBDC offers no-cost advising; INTAP 2026 cycle closed; 2027 cycle not verified. No application submitted.
- **Hosting:** no reliable always-on $0 host for existing FastAPI plus persistent worker was verified. Cloudflare Workers/D1/Queues is a limited edge-native path, not a drop-in FastAPI worker. Oracle Always Free requires card/account verification and is not authorized. Render Free is ephemeral/sleeping and unsuitable for durable SQLite workers.
- **Other operators:** Growth and Platform schedules are enabled, but no completed run records or handoffs were available at this check; no work from them is assumed.
- **Owner actions:** select the Render workspace to inspect existing services; verify the authorized Gmail sender; review the four lead contact-basis records; verify the PDF from the seller view; review refund terms; review/approve draft PRs before merge or publication.
- **Next business action:** verify the actual product file and fulfillment, then qualify prospects and prepare compliant outreach after sender and contact provenance are established. **No sale has been verified.**
