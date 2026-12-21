# GhostCorp Commerce and Owner Payout Architecture

**Status:** Architecture committed; no live payment processing or payouts are enabled.
**Primary outcome:** verified customer sales, reconciled net proceeds, and confirmed owner deposits to the owner's Cash App account where the chosen payout partner supports that destination.

## Important boundary: build the commerce system, not a pretend bank

GhostCorp can own its storefront, catalog, order service, agent sales workflows, internal accounting ledger, reconciliation, risk controls, and provider adapters. It cannot independently create card-network access or originate ACH transfers merely by writing an API. Card acquiring and bank transfers require regulated financial institutions and/or authorized payment processors, underwriting, settlement accounts, identity checks, and compliance controls. A home-built checkout must connect to those rails through a sponsor bank or licensed provider.

Do not collect or store raw card numbers, CVVs, bank passwords, Cash App credentials, or unencrypted account/routing numbers in GhostCorp. Use hosted checkout or provider tokenization. Store provider customer/payment/payout references only.

## Commerce lifecycle

1. Agent proposes a product or service in an isolated workspace.
2. Automated checks verify provenance/licensing, product safety, truthful claims, price bounds, fulfillment plan, refund terms, and policy compliance.
3. Owner approves the product family and commercial policy. Agents may then create drafts and maintain approved listings inside those bounds.
4. A customer checks out on a hosted/tokenized payment page supplied by an approved provider.
5. Provider webhooks are authenticated and deduplicated; GhostCorp independently fetches/verifies the transaction before booking it.
6. Order fulfillment is recorded separately from payment settlement.
7. Refunds, disputes, provider fees, taxes, chargebacks, and fulfillment costs reduce the amount eligible for distribution.
8. The payout service requests a transfer only from settled, available funds and only within the approved payout policy.
9. Provider payout status is reconciled; a bank/Cash App deposit is marked confirmed only after authoritative settlement evidence is available.

## Provider adapter contract

Keep a provider-neutral interface with explicit capabilities: create hosted checkout session; retrieve and verify payment; receive and authenticate webhook events; retrieve refunds and disputes; retrieve balance/available funds; create payout to a previously verified destination if supported; retrieve payout status and settlement references.

Each adapter must declare supported currencies, countries, payment methods, payout rails, settlement delays, fee model, refund/dispute behavior, and onboarding requirements. Do not assume Cash App account-and-routing details are accepted by every provider. The destination must be added and verified through the provider's secure onboarding flow.

## Ledger and accounting

Use an append-only, idempotent, double-entry journal for real transactions. Keep simulated events in a separate namespace and never mix them with live money. Record integer minor units and ISO currency codes, provider IDs, timestamps, event provenance, and reversal links. Never treat gross sales as profit.

Minimum states: ORDER_CREATED, PAYMENT_PENDING, PAYMENT_VERIFIED, FUNDS_PENDING, FUNDS_AVAILABLE, FULFILLMENT_PENDING, FULFILLED, REFUND_PENDING, REFUNDED, DISPUTE_OPEN, DISPUTE_RESOLVED, PAYOUT_REQUESTED, PAYOUT_PROCESSING, PAYOUT_SETTLED, DEPOSIT_CONFIRMED, PAYOUT_FAILED.

A payout amount is bounded by settled available balance less refunds, disputes, taxes, fees, reserves, and approved operating costs. Preserve a reserve for refunds and chargebacks. Reconcile provider balances and payout records daily. Flag any mismatch for human review; never silently retry an ambiguous payout.

## Agent authority and safety

Agents may draft products, prepare listings, answer routine questions from approved knowledge, fulfill eligible digital orders, and prepare accounting summaries. Agents may not change payout destinations or access bank/Cash App login credentials; issue payouts, refunds, discounts, or purchases outside explicit owner-set limits; change legal entity, tax, KYC, AML, or provider settings; sell prohibited, counterfeit, unlicensed, deceptive, or unsafe products; contact people without consent or send unsolicited bulk messages; or hide fees, disputes, refunds, failed payouts, or negative balances.

Use least-privilege service identities, idempotency keys, signed webhook verification, replay protection, audit trails, rate limits, spend caps, and a global kill switch. Require owner approval for initial provider onboarding, payout destination verification, changes to payout policy, and exceptional refunds/disputes.

## Cash App destination

Cash App is a requested destination, not a confirmed integration. Treat any Cash App routing/account details as sensitive banking information. Enter them only in a secure provider onboarding flow if that provider explicitly accepts the account for ACH payouts. Never put them in chat, source code, GitHub, agent prompts, logs, or environment variables. If a provider does not support the destination, use a provider-supported alternative or a Cash App-supported deposit path; do not fabricate a direct integration.

## Current repository facts

- app/product_pipeline.py creates product drafts and records validation; publication is not automatic.
- app/gumroad.py verifies Gumroad sales read-only using the provider API; it does not create listings, process checkout, or initiate payouts.
- app/ledger.py is explicitly simulation-only and does not move money.
- PAYMENTS_MODE defaults to disabled; the spend cap defaults to zero.
- Therefore no live payment processor, autonomous selling, or Cash App payout is currently established.

## Delivery sequence

1. Finish provider-neutral commerce interfaces and tests while live payments remain disabled.
2. Add a supported hosted-checkout adapter after provider selection and account onboarding.
3. Add signed webhook verification, idempotent live ledger postings, order/fulfillment tracking, and daily reconciliation.
4. Add payout adapter only for provider-supported verified destinations; initially require owner confirmation for each payout.
5. Add bounded autonomous agent workflows for approved catalog items and routine customer support.
6. Run sandbox end-to-end tests, then request owner authorization before enabling live transactions.
7. Confirm a real low-value sale, settlement, payout, and deposit before claiming the money loop works.

**No revenue, live processor connection, or bank deposit is claimed by this document.**