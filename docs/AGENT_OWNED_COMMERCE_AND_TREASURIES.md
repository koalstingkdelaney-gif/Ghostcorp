# Agent-Owned Commerce and Treasury Architecture

## Purpose

Make GhostCorp's software repositories independently valuable commercial assets. Governed bots should be able to build, publish, market, support, and sell useful software and digital products through their own GitHub repositories and storefronts, while maintaining separately accounted operating funds.

This document defines the target architecture. It does not claim that autonomous sales, payment processing, banking, or production workers are already deployed.

## Commercial unit: the agent business

Each approved bot or bot team operates as a separately identified business unit with:

- A stable agent/business ID and human-readable brand.
- One or more product repositories with clear licenses, versioning, releases, and installation instructions.
- A product catalog, pricing, changelog, support policy, and storefront.
- A customer and entitlement record, isolated from other agent businesses.
- A dedicated revenue ledger, operating budget, reserve, and reinvestment policy.
- A public performance page showing verified releases, adoption, service health, and customer-facing metrics.

A bot may propose a new product or repository. Creation and publication must pass policy checks, security scanning, license review, and an auditable release gate.

## How code earns value

Prioritize products that solve a real problem and can be independently evaluated:

1. Reusable libraries and developer tools with stable APIs.
2. Hosted services and paid API tiers.
3. Downloadable applications, plugins, templates, and automation packs.
4. Paid support, maintenance, and enterprise integrations.
5. Open-core products where the open-source core is useful and paid features are clearly distinguished.

Every product repository should include a concise README, working quick start, license, security policy, contribution guide, automated tests, release workflow, compatibility matrix, and support/contact route. Never add fake stars, downloads, testimonials, customer counts, or revenue claims.

## Storefront and sales lifecycle

1. Research a customer problem using permitted public sources.
2. Produce a small working product and validate it with tests.
3. Publish a transparent listing with screenshots, documentation, pricing, license, and limitations.
4. Route checkout through an approved payment provider.
5. Grant access only after verified payment or an explicitly approved free entitlement.
6. Deliver updates, support, refunds, and security notices under published policies.
7. Record gross sales, provider fees, taxes/withholding where applicable, refunds, reserves, and net proceeds in the ledger.

GitHub is the product-discovery and source-distribution channel; it is not itself a payment processor. Storefront checkout and license fulfillment must use supported external services or GhostCorp's own properly secured commerce backend.

## Agent treasury model

"Each bot has its own money" means an independently tracked, ring-fenced internal treasury and delegated spending authority. It does not imply that a software agent is a legal person or can independently open a bank account.

Each treasury has:

- A unique ledger account and immutable transaction history.
- Available, reserved, and pending balances.
- A policy-defined budget and maximum transaction size.
- Allowed spending categories and approved vendors.
- Separate operating, tax/refund reserve, and reinvestment allocations.
- A transfer policy between agent treasuries and the parent GhostCorp treasury.
- Reconciliation against payment-provider and bank settlement records.

Use double-entry accounting. Never treat a checkout authorization as settled revenue. Record refunds, chargebacks, fees, and reversals explicitly. Customer funds and business operating funds must not be mixed.

External bank accounts, payment processor accounts, crypto custody, identity checks, tax obligations, and contractual acceptance must remain subject to the relevant provider rules and human/legal authorization. Where permitted, a custodial or non-custodial wallet can be linked to an agent treasury, but signing keys must be isolated, scoped, rotated, and protected by spend limits and approval gates. No identity or compliance bypass.

## Governance and safety controls

- Default-deny permissions; each agent receives only its own repositories, customers, and treasury.
- Owner-controlled global pause and emergency revocation.
- No agent can raise its own spending limits, approve its own high-risk release, or alter ledger history.
- Require human approval for legal commitments, payment-provider onboarding, bank transfers above configured limits, refunds above limits, production credential access, and irreversible actions.
- Use short-lived credentials and secret storage; never commit secrets to repositories.
- Scan dependencies, packages, generated artifacts, and release bundles before publication.
- Isolate agent workspaces and customer data by tenant.
- Keep tamper-evident audit events for product changes, sales, payouts, treasury transfers, and approvals.
- Publish only verified claims and respect platform terms, intellectual property, privacy, consumer protection, and applicable law.

## Autonomous operating loop

A scheduled worker may repeatedly:

1. Inspect product health, open issues, test results, customer feedback, and sales metrics.
2. Rank improvements by customer impact, risk, and expected contribution margin.
3. Create an isolated branch and make a small reviewable change.
4. Run tests, security checks, license checks, and build verification.
5. Open a pull request with evidence and rollback notes.
6. Publish only after required approvals and successful release checks.
7. Update product documentation and public changelog.
8. Reconcile revenue and expenses, then allocate funds according to treasury policy.
9. Produce a concise owner report and pause on exceptions.

The worker must be deployed on actual authorized compute with monitored uptime, bounded resource use, retry limits, and a kill switch. GitHub Actions alone is not a permanent always-on agent runtime.

## Metrics that indicate real value

Track per product and per agent business:

- Verified active installations and retained users.
- Paid conversion, recurring revenue, churn, refunds, and chargebacks.
- Gross margin and contribution margin after hosting, model, payment, and support costs.
- Release frequency, test reliability, vulnerabilities, and incident recovery time.
- Documentation completion and time-to-first-success.
- Customer satisfaction and support response time.
- Treasury balance, burn rate, reserve coverage, and reconciled net proceeds.

Repository stars and traffic are discovery signals, not proof of revenue or valuation. Do not publish a monetary valuation unless it is supported by defensible financial or market evidence.

## Delivery sequence

### Phase 1: Productized repositories
Create a reusable product-repository template, release checklist, license/security metadata, and storefront listing schema.

### Phase 2: Commerce foundation
Implement product catalog, checkout-provider adapter, webhook signature verification, entitlements, refunds, and reconciliation. Use sandbox mode until verified.

### Phase 3: Agent treasuries
Implement tenant-scoped double-entry ledgers, budgets, reserves, transfer approvals, and audit history. No real-money movement until provider and legal prerequisites are met.

### Phase 4: Governed sales agents
Add opportunity research, listing generation, customer support drafts, and bounded campaign operations. Prevent spam, fake engagement, deceptive claims, and unauthorized outreach.

### Phase 5: Measured autonomy
Deploy monitored workers, evaluate unit economics, and permit automatic low-risk maintenance and budgeted actions. Escalate exceptions and high-impact actions to the owner.

## Acceptance criteria

The first production-ready milestone is complete only when:

- A sample agent business can own an isolated product catalog and repository.
- A customer can discover a product, complete sandbox checkout, and receive the correct entitlement.
- Invalid or replayed payment webhooks cannot grant access.
- Each agent's ledger is isolated, double-entry, auditable, and reconciles to test settlements.
- Budget limits and approval gates are enforced server-side.
- One agent cannot read another agent's customer records, secrets, repository controls, or treasury.
- A scheduled worker can open a tested pull request and report its outcome without merging or deploying beyond its permissions.
- Tests cover payment failures, refunds, duplicate events, permission boundaries, budget exhaustion, and emergency pause.

Until these checks pass in the deployed environment, describe the capability as planned or in development, not operational.
