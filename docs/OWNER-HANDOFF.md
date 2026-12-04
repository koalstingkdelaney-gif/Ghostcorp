# Owner handoff — only the steps GhostCorp cannot complete itself

This is the handoff checklist for the existing GhostCorp backend and ghostcorpnet.com site. Build work should continue without waiting for these steps. Do not send passwords, API tokens, recovery codes, bank details, payment-card data, or ID documents in chat or GitHub issues.

## Connected project resources

- Website repository: https://github.com/koalstingkdelaney-gif/ghostcorpnet-site
- Backend repository: https://github.com/koalstingkdelaney-gif/Ghostcorp
- Existing public site: https://ghostcorpnet.com/
- Public progress page: https://ghostcorpnet.com/changelog.html
- Backend Actions page: https://github.com/koalstingkdelaney-gif/Ghostcorp/actions

The website remains on its existing deployment. Do not create a replacement site or change domain DNS just to publish build progress.

## Handoff 1 — GitHub Actions

1. Open https://github.com/koalstingkdelaney-gif/Ghostcorp/actions
2. Select **GhostCorp agency tests**.
3. If GitHub shows **Enable workflow**, enable it.
4. Open the newest run and check whether the test job is green or red.
5. If it is red, share the run link or a screenshot of the failing step only. Do not copy secret values from logs.

## Handoff 2 — new Cloudflare account requested by owner

The owner requested a separate Cloudflare account for GhostCorp. Create only one new account; do not create extra accounts to multiply free quotas.

1. Open https://dash.cloudflare.com/sign-up
2. Register using an email address you control and complete Cloudflare's email verification and terms acceptance.
3. Use the account name **GhostCorp** where account naming is available.
4. Open https://dash.cloudflare.com/ and select **Workers & Pages**.
5. Report only the names of any GhostCorp zone, Worker, D1 database, KV namespace, or Queue already present. A screenshot is acceptable if account IDs, tokens, email addresses, and other private information are covered.

The account is not considered created or connected until the owner completes sign-up and confirms access. Do not send passwords, one-time codes, API tokens, or recovery codes in chat.

Cloudflare's Worker proxy source is already in the backend repository at `infra/cloudflare/ghostcorp-api-proxy.js`. It is only a reverse proxy, not a host for the existing FastAPI + SQLite backend. The existing backend requires durable writable storage at `/data`. A Cloudflare-native hosting route requires a separately designed and tested persistence migration; do not upload the Docker image to Workers and claim it is deployed.

## Handoff 3 — backend hosting approval

The free-first spend cap remains **$0 before revenue**. Do not buy hosting, upgrade a plan, attach a payment card, or enable automatic paid scaling without showing the exact plan, price, persistence guarantees, and owner approval first.

The existing Docker backend expects a durable volume mounted at `/data`. Never deploy its SQLite database to ephemeral storage. See `docs/DEPLOYMENT-AND-INTEGRATION.md` and `docs/DEPLOYMENT-DECISION-2026-12-04.md` for the hosting options and acceptance checks.

## Handoff 4 — owner authentication

The backend needs a GitHub OAuth application and owner allowlist configured through private deployment settings. Required values are documented in `docs/DEPLOYMENT-AND-INTEGRATION.md`. Register the exact callback only after the HTTPS backend/proxy routes are ready. Keep credentials in the provider's secure settings or the exact GitHub Actions secret form, never in chat or Git.

## Handoff 5 — payments (only after core deployment)

The existing site routes customer checkout through Gumroad. The owner must complete any provider-required seller onboarding and payout verification inside the provider's secure dashboard.

- Gumroad dashboard: https://gumroad.com/dashboard
- Gumroad help center: https://help.gumroad.com/

Keep checkout and payouts disabled until provider verification, webhook signatures, refunds, fees, and reconciliation have been tested.

## What you do not need to do

- Do not send passwords, API tokens, recovery codes, identity documents, or bank data in chat.
- Do not change domain DNS or replace the existing website.
- Do not approve spending, paid-provider activation, payouts, outreach, or customer-facing publication without seeing the exact scope and effect.

## Current deployment truth

The backend source and deployment proxy source are committed. The backend is not deployed to a production host. The new Cloudflare account has not been confirmed as created. No production persistent volume, production OAuth credentials, live payment integration, persistent 24/7 AI worker fleet, live AI executor, or Quest 3 end-to-end test is established. Change these statuses only after live checks provide evidence.
