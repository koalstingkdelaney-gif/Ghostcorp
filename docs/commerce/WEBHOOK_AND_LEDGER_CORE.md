# Commerce Webhook and Ledger Core

**Status:** Merged into `main` on 2026-12-21. CI run 50740269161 passed all test, dependency-audit, and Meshtastic-contract jobs. The modules are still not deployed or connected to a payment provider, and are not proof of live payment handling.

## Processing order

1. Receive the raw provider request body and signature header over HTTPS.
2. Enforce request-size limits at the HTTP boundary.
3. Verify the provider signature before parsing JSON or changing state.
4. Parse the verified event and validate provider event ID and expected event type.
5. Insert the verified event into the SQLite inbox. Same event ID and same payload is ignored; same ID with a different payload is rejected.
6. For payment-success events, retrieve payment state from the provider where supported and compare provider, payment ID, order ID, amount, and currency.
7. Only after those checks may a trusted service call the order state transition.
8. Record accounting entries with a stable source reference. Identical retries are idempotent; conflicting retries are rejected.
9. Mark the inbox event processed only after state and ledger work commits successfully.

## Implemented modules

- app/webhook_security.py: timestamped HMAC-SHA256 verification, constant-time comparison, replay-window check, body-size limit, and payload digest.
- app/webhook_inbox.py: SQLite event deduplication and processing state.
- app/commerce_ledger.py: balanced USD double-entry postings with source-reference idempotency. The application API exposes no update operation, but the SQLite database is not tamper-proof against direct database access.
- Tests cover valid/invalid signatures, stale timestamps, duplicate events, payload conflicts, balanced postings, and idempotency.

## Explicit limitations

- The HMAC verifier is a generic scheme, not a universal provider signature implementation. The selected provider adapter must follow its exact signing specification.
- No HTTP webhook endpoint is added.
- No provider credentials, live checkout, card data handling, refund request, payout, Cash App transfer, or bank transfer is enabled.
- SQLite production use requires persistent storage, backup/restore testing, concurrency review, and monitoring.
- Ledger entries are accounting records, not bank statements or proof of settled funds. Clearing balances must reconcile to provider reports and actual deposits.
- Taxes, fees, chargebacks, revenue recognition, and jurisdiction-specific accounting require professional review.

## Production gates

- Use a verified provider's hosted checkout; never store raw card data.
- Keep signing secrets in a managed secret store or protected environment variables.
- Use TLS, request-size limits, rate limits, and strict input validation.
- Verify signatures before parsing or acting on event content.
- Retrieve payment state from the provider where possible; never trust a client-supplied paid flag.
- Correlate event, order, payment, refund, and ledger references.
- Reconcile gross payments, fees, refunds, disputes, and net settlement.
- Require explicit owner approval for payout destination changes and initial payouts.
- Do not initiate owner distributions until entity, processor account, identity checks, tax requirements, and destination ownership are verified.
