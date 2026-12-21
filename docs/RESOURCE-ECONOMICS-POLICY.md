# GhostCorp Resource Economics and Profit-Gated Execution Policy

**Status:** Policy specification committed for implementation. This document does not claim that live provider revenue, persistent resource accounting, or autonomous paid execution is active.

## Governing rule

GhostCorp must not consume paid compute, model/API credits, paid hosting, advertising budget, or other scarce resources merely because an agent has access to them. Every paid action must be justified by an approved business purpose and funded from verified, available net proceeds. Forecast revenue is not funding.

## Funding source and accounting order

Only provider-confirmed, settled funds may enter the operating-funds calculation. Exclude pending payments, disputed transactions, refunded amounts, taxes owed, provider fees, chargebacks, fulfillment obligations, and unsettled payouts. Simulated ledger entries, draft sales, projected revenue, and unverified webhook claims are never spendable funds.

Calculate:

`available_net = settled_gross - refunds - disputes - taxes_due - provider_fees - fulfillment_costs - committed_obligations - protected_reserve`

The balance must be reconciled against provider records. A payout request is not a deposit, and an agent must never represent it as one.

## Default allocation after obligations

Until the owner changes the policy through an authenticated control:

- 50% of distributable net profit: approved growth and revenue-producing work.
- 30%: protected operating and recovery reserve.
- 20%: owner distribution pool, subject to provider payout availability and reconciliation.

Taxes, refunds, disputes, fees, and already-committed customer obligations are accounted for before this split. Unused growth allocation remains unspent; it is not permission to burn credits.

## Per-task economic gate

Before a paid task starts, the scheduler must require all of the following:

1. A specific, auditable business purpose and task owner.
2. A cost estimate covering model tokens, compute time, storage, network, hosting, and third-party charges.
3. An approved revenue path or a documented essential-control purpose (security, backups, payment verification, customer support, or recovery).
4. A positive expected contribution after direct costs and a risk margin for revenue-producing work.
5. A sufficient funded allocation, without drawing below the protected reserve or another division's allocation.
6. A bounded maximum cost, runtime, retry count, and expiration.
7. An idempotency key and audit record for authorization, actual usage, and outcome.

A forecast may prioritize work but cannot replenish the budget. For a revenue task, spending is capped by the task's approved allocation and the remaining growth pool. No task may spend against gross sales or unsettled proceeds.

## Protected operations

Security, backups, payment verification, fraud controls, customer support, order fulfillment, and recovery receive separately budgeted minimum operating allocations. These are not treated as revenue-producing tasks, but their costs still require an explicit cap and available funds. If their reserve is exhausted, the system pauses nonessential work and alerts the owner rather than silently consuming more credits.

## Agent and division limits

- Per-task, per-agent, and per-division caps.
- No borrowing between divisions or from the owner distribution pool.
- No agent may raise its own cap, alter allocation percentages, or declare revenue verified.
- No credentials or payment secrets in task payloads, logs, prompts, or mobile clients.
- Retry loops must have bounded attempts and cumulative cost ceilings.
- Stop and quarantine tasks on budget uncertainty, provider mismatch, duplicate settlement, abnormal usage, or failed reconciliation.
- The owner retains a global pause and revocation control.

## Failure behavior

Unknown cost, missing funding evidence, stale balance, unavailable provider, accounting mismatch, or policy-service failure means **deny paid execution**. Zero-cost tasks may proceed only when their declared resource class is genuinely free and still within rate, runtime, privacy, and security limits. "Free tier" does not mean unlimited or guaranteed availability.

## Required implementation sequence

1. Replace the current process-local spend counter with a durable, concurrency-safe resource ledger.
2. Add immutable funding events sourced only from authenticated provider settlement/reconciliation records; simulation mode must be categorically excluded.
3. Add reserve and allocation accounts with balanced journal entries and currency-safe integer minor units.
4. Add a task authorization record and atomic budget reservation before a worker can claim paid work.
5. Record actual usage, release unused reservations, and reconcile overages; reject retries that exceed the task's cumulative ceiling.
6. Expose owner-only budget, reserve, usage, and denial-reason endpoints; never expose secrets.
7. Add tests for concurrent claims, duplicate events, refunds, disputes, stale provider data, reserve protection, zero-revenue behavior, failed policy service, and task retry exhaustion.
8. Connect one real provider only after its supported settlement, refund, balance, payout, and webhook semantics are verified. Until then, spendable verified revenue remains zero.

## Current verified boundary

The repository's current `app/ledger.py` is simulation-only and explicitly reports `live_money_enabled: false`. The current `app/governor.py` is a process-local spend-cap counter, not a durable revenue-funded resource system. The agent task queue has durable leases and bounded retries, but it does not yet reserve or reconcile economic budgets. Therefore this policy is **not yet enforced end to end**, and paid agent execution must remain disabled until the implementation sequence above is completed and tested.
