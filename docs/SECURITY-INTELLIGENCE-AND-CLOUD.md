# Security intelligence, hosting, and VR status

As of 2026-12-05. This is not proof of a running 24/7 system, a customer
signup service, bug-bounty earnings, deployed upgrades, or an external account.

## Implemented in this branch

- An owner-only security intelligence API collects the **latest 25**
  GitHub-reviewed public security advisories when an authorized owner triggers
  `POST /api/v1/security/advisories/refresh`. The fixed documented
  [GitHub API](https://docs.github.com/en/rest/security-advisories/global-advisories)
  requires no token for public resources. Requests are time/size bounded, do
  not follow redirects, and do not send customer data. Rate-limited or failed
  requests fail without an automatic retry. One page is **not** full worldwide
  coverage or a breach feed. It does not fetch private leaked data or secrets.
- `GET /api/v1/security/advisories` shows persisted summaries, identifiers,
  severity, source dates and withdrawn status. GitHub Advisory Database
  attribution and original links are retained; its
  [license](https://github.com/github/advisory-database/blob/main/LICENSE)
  is CC-BY-4.0. Treat summaries as untrusted text, not instructions or proof
  of exploitation, current exposure, or program eligibility.
- `POST /api/v1/security/bounty-programs` stores owner-supplied policy links;
  `GET` lists them. Entries always start `unreviewed` and `not_granted`.
  Registration does not verify policy, give a target permission, scan, exploit,
  submit a report, or create an account. No testing against third parties has
  been performed.
- `GHOSTCORP_SECURITY_ADVISORIES_ENABLED=1 python -m scripts.refresh_security_advisories`
  runs one bounded refresh from a persistent SQLite path and honors
  `AGENCY_PAUSED`. Default is disabled; no scheduler is provisioned. A host
  may schedule it no more often than appropriate for source limits; failures
  wait for the next scheduled invocation. Don't deploy it to ephemeral storage.
  The API can also be invoked by an authenticated owner; do not expose its
  admin token in client code. Local live test against GitHub on 2026-12-05
  returned and persisted 25 records in a temporary database. Mock tests cover
  failures, old updates, pause, permissions, response bounds and transactions.

## Official bounty starting points

Read the current scope, testing rules, allowed automation, eligibility,
payout, reporting channel and safe-harbor details before doing anything.
Opportunities change, rewards are discretionary, and a public listing alone is
not blanket permission to test any domain, customer, account, or data. Seek
clarification where scope is unclear. Stop if private data is encountered.

- [GitHub's program](https://hackerone.com/github?type=team) — third-party
  assets and accounts are not automatically in scope; review its exact rules.
- [Cloudflare's public program](https://hackerone.com/cloudflare) — policy
  distinguishes products, customer assets, repositories and test accounts.
- [Microsoft Copilot bounty](https://www.microsoft.com/en-us/msrc/bounty-ai)
  — AI-related program with specific eligible services, impacts and accounts.
- [Google Cloud vulnerability rewards](https://cloud.google.com/blog/products/identity-security/google-cloud-launches-new-vulnerability-rewards-program)
  — start from official program and reporting details and recheck current scope.

These are research links, not a promise that GhostCorp has joined, is eligible,
will earn rewards, or may use unattended scanning. Account verification,
contract acceptance, payout onboarding, or identity requirements belong to the
owner; never bypass them or accept terms on their behalf.

## Current connected cloud evidence

The connected Supabase GhostCorp project reported database and REST healthy,
and two foundation migrations were visible in the prior read-only check. This
SQLite service is not proven to use it, and no data has been copied. The
connected Vercel account has a Hobby team; both personal and team project lists
were empty when checked. Vercel's [terms](https://vercel.com/legal/terms) limit
Hobby to personal or non-commercial use; its
[fair-use guidelines](https://vercel.com/docs/limits/fair-use-guidelines)
identify scraping and penetration testing as prohibited examples. Do not use
that plan for this commercial customer/bounty operation without verifying
eligibility, and do not evade quotas by creating accounts. Free tiers can sleep,
expire or impose limits. Multiple hosts without a tested shared durable database,
backup/restore, health-aware failover, split-brain controls and monitored
scheduler are **not** high availability. No paid resources, hosting, signups,
credentials, or production changes were created in this session.

## Existing VR and signup

The VR experience is in `koalstingkdelaney-gif/ghostcorpnet-site`, whose main
was inspected at `0fcad1a478db70d0836b2b7b99ad2a45bf3861cf`. It already uses
WebXR and has a public feed bridge; its private backend integration and actual
Quest performance are not verified here. The current session tracks the
backend branch only; no website/VR files were changed or deployed. A visual
upgrade needs an associated website-repository session, device testing and
performance budgets; don't replace its world or represent simulated data as
live. Existing public inquiry intake is **not a customer account signup**;
customer identity, tenant isolation, privacy, abuse prevention and real login
need a separate implementation and live verification before accepting users.

## Durable collector follow-up

An opt-in fixed-source long-running worker with owner-controlled persistent enablement, leases, rate-limit backoff, and source status is now available locally. It is not provisioned or running in production. The existing one-shot command and manual refresh do not use its schedule. See `docs/AUTOMATED-COLLECTION.md` for setup, limitations and the emergency stop.
