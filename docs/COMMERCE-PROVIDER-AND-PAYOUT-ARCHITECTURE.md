# GhostCorp Commerce and Owner Payout Architecture

**Status:** Architecture committed; implementation and live payment activation remain incomplete.

## Objective
GhostCorp agents may create and operate approved products and services, find customers through permitted channels, fulfill orders, and prepare owner distributions. Customer funds must move through regulated payment providers or financial institutions that already support the relevant payment activity. GhostCorp is the orchestration, product, order, accounting, risk, and reporting layer; it is not itself a bank or card network.

## Core components
1. **Agent commerce service:** product drafts, pricing proposals, listing synchronization, customer support, fulfillment tasks, and sales attribution.
2. **Provider adapters:** separate adapters for each approved processor or marketplace. Each adapter verifies provider-signed webhooks where supported and independently fetches the provider's transaction record before treating a sale as settled.
3. **Order service:** immutable order identifiers, product/version, customer consent and delivery status, refunds, disputes, and idempotent event handling.
4. **Double-entry accounting ledger:** balanced journal entries for gross sales, taxes collected, provider fees, refunds, chargebacks, fulfillment costs, reserves, and owner distributions. Currency amounts use integer minor units and explicit currency codes.
5. **Payout orchestration:** reads provider-reported available balance, calculates policy-compliant distributable funds, and requests payout through the provider's supported payout API. It never stores bank login credentials or card data.
6. **Reconciliation:** matches provider settlement/payout references to bank-feed or provider-confirmed payout records. A requested or pending payout is never labeled as deposited.
7. **Owner dashboard and audit log:** shows gross sales, fees, refunds, taxes, disputes, net proceeds, reserves, payout requested, payout completed, and bank deposit reconciled as separate states.

## Cash App destination
Cash App account and routing details are sensitive banking information. Do not collect them in chat, commit them to Git, or place them in agent prompts. The owner must enter or confirm payout details only through a supported provider's secure onboarding or payout-destination flow. The adapter stores only provider-side destination identifiers and masked display metadata when the provider offers them. Cash App support must be verified with the chosen provider and account type before promising delivery to that destination.

## Agent permissions
Agents can autonomously research, draft, publish owner-approved listings, respond to routine customer questions, fulfill valid orders, and reconcile records within policy. They cannot change payout destinations or bank details; initiate owner withdrawals outside a fixed approved policy; increase spend limits, borrow, or move funds between unrelated accounts; issue refunds above an approved threshold; sell unlicensed, deceptive, unsafe, or prohibited products; or bypass provider onboarding, identity verification, sanctions screening, tax requirements, or fraud controls.

High-risk actions require owner approval and a durable audit record. Enforce per-agent and per-division isolation, rate limits, idempotency, least-privilege provider credentials, secret rotation, and a global pause switch.

## Provider adapter contract
Each adapter should implement health/configuration reporting; provider-hosted checkout creation; webhook signature and replay verification; authoritative payment lookup; policy-authorized refunds; provider balance lookup; policy-authorized payout requests; and provider payout-status lookup.

No adapter may claim support for a payment method or payout destination unless provider documentation and account configuration confirm it. Provider credentials are server-side secrets and must never be exposed to agents or mobile clients.

## Rollout gates
- **Stage 1 — simulation:** test orders, ledger entries, fee/refund/dispute scenarios, payout state machine, and reconciliation. No real money.
- **Stage 2 — provider sandbox:** connect one supported provider using test credentials; verify checkout, webhook signatures, duplicate delivery, refunds, and payout lifecycle.
- **Stage 3 — live activation:** owner completes provider onboarding and approves exact product, pricing, refund, tax, spend, reserve, and payout policies. Keep a zero spend cap until explicitly approved.
- **Stage 4 — limited launch:** one product, one provider, strict transaction caps, daily reconciliation, and automatic pause on anomalies.
- **Stage 5 — expansion:** add provider adapters only when they add real coverage; add agent autonomy gradually based on measured reliability.

## Current repository facts
The current code contains a Gumroad read-only sale verifier, a product draft/validation pipeline, and a simulation-only ledger. The ledger explicitly reports live money disabled. Product drafts require owner review, and the Gumroad adapter does not create checkouts or payouts. These are foundations, not a live storefront or bank-transfer system.

## Acceptance criteria
A release is not considered revenue-capable until an end-to-end test demonstrates customer checkout; verified provider settlement; balanced ledger entries; correct fees/refunds/reserves; provider payout request; provider-confirmed payout; and reconciliation to the destination account. Until then, display the system as simulation or not configured, never as earning or paying out.