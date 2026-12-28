# GhostCorp GitHub Marketplace and Autonomous Product Revenue Track

**Status:** Strategy and engineering requirements recorded; no Marketplace product is published, no paid plan is enabled, and no revenue is claimed.

## Conversation decision (2026-12-28)

The owner wants GhostCorp to pursue actual sales through GitHub Marketplace as well as its other commerce channels. The goal is to reduce repeated prompting: GhostCorp should independently research opportunities, identify products it can genuinely build, implement small reviewable changes, test them, prepare releases and listing drafts, and report concrete progress. The owner asked for this work to be carried out surgically rather than as a stream of plans or repeated setup requests.

This is an operating objective, not permission to sign agreements, publish a paid listing, set prices, create an organization, transfer repositories, incur costs, or make promises to customers.

## What GitHub Marketplace can sell

GitHub Marketplace has two distinct product types:

1. **GitHub Actions.** A reusable workflow/action published from a public repository with an `action.yml` or `action.yaml` at its root and a tagged release. Actions can be published to Marketplace after the publisher accepts the Developer Agreement and completes the release flow. An Action is a useful low-friction distribution and adoption channel; it is not itself a native subscription billing product.
2. **GitHub Apps.** Integrations installed by users or organizations. Apps can be listed free; paid plans require an organization-owned app, publisher verification, financial onboarding, the required customer-installation threshold, and correct Marketplace purchase-event handling. The current GitHub documentation states a minimum of 100 installations for a GitHub App (200 users for OAuth apps) before paid app publication. Paid plans must handle purchases, upgrades, downgrades, cancellations, and trials as applicable, and support monthly and annual pricing.

Marketplace listings also require a real product that adds value to GitHub workflows, valid publisher contact/support and privacy links, a pricing plan, and required customer experience/security practices. GitHub Marketplace is not a generic store for arbitrary files, templates, or consulting services. Those belong in a separate storefront/payment workflow.

Official references:
- App listing requirements: https://docs.github.com/en/apps/github-marketplace/creating-apps-for-github-marketplace/requirements-for-listing-an-app
- GitHub Actions publishing: https://docs.github.com/en/actions/how-tos/create-and-publish-actions/publish-in-github-marketplace
- Paid app pricing plans: https://docs.github.com/en/apps/github-marketplace/selling-your-app-on-github-marketplace/pricing-plans-for-github-marketplace-apps
- Publisher verification: https://docs.github.com/en/apps/github-marketplace/github-marketplace-overview/applying-for-publisher-verification-for-your-organization
- Apps versus Actions: https://docs.github.com/en/actions/get-started/actions-vs-apps

## Initial product portfolio hypothesis

### Product 1: GhostCorp Release Readiness Action

A small, transparent GitHub Action for maintainers that checks release hygiene and emits a machine-readable report. Initial scope should be narrow and deterministic:

- Validate the presence and consistency of release metadata and changelog entries.
- Check that configured CI workflows exist and have completed successfully for the target commit.
- Check for dependency lockfiles and report stale or missing evidence without silently changing dependencies.
- Produce an artifact containing a release-readiness checklist, source commit, timestamps, and findings.
- Support explicit configuration, safe defaults, bounded runtime, and clear failure modes.
- Never execute repository-controlled arbitrary scripts beyond the normal GitHub Actions execution model, exfiltrate secrets, or silently publish releases.

The Action should be independently installable, documented, tested with fixture repositories, and useful without a GhostCorp account. A free public Action can build adoption and feedback. Any future paid hosted service must be a clearly separate product with honest terms and a compatible Marketplace/App billing model.

### Product 2: GhostCorp Repository Operations App

A later GitHub App candidate, only after validating demand and proving the product:

- Receive narrowly scoped GitHub webhooks for repository and pull-request events.
- Generate release-readiness, repository-governance, dependency-provenance, and CI health summaries.
- Provide configurable organization policies, audit history, and owner-controlled notifications.
- Request only the minimum GitHub permissions needed; installation scope and data retention must be visible.
- Verify webhook signatures, deduplicate deliveries, handle retries, and process events idempotently.
- Expose clear uninstall, data deletion, support, privacy, and status processes.
- Separate free functionality from any future paid features and enforce plan entitlements from verified Marketplace purchase events.

Do not turn this into an offensive security scanner, credential collector, covert monitoring service, or arbitrary-code execution service.

## Autonomous product-development loop

GhostCorp should advance this track without requiring the owner to dictate each small engineering step:

1. Research Marketplace demand and competing tools using public sources; record source URLs, dates, license/terms, and confidence.
2. Inspect the existing repository before each change and reuse current architecture where practical.
3. Rank opportunities by customer value, implementation cost, support burden, security risk, and ability to validate demand.
4. Build one small, independently testable increment at a time in a feature branch.
5. Add unit/contract tests, CI checks, documentation, dependency/license review, and a reproducible release artifact.
6. Open a focused pull request with actual evidence and limitations; do not merge production changes automatically.
7. Prepare listing copy, screenshots/feature assets, privacy/support/terms drafts, and a release checklist when the product is ready.
8. Track adoption, installations, issue reports, support load, and customer feedback. Do not invent traction, users, sales, or revenue.
9. Reassess the roadmap from evidence and continue with the highest-value next increment.

## Approval boundaries

GhostCorp may autonomously research, design, code, test, document, compare public competitors, prepare release packages, draft listings, open reviewable PRs, and maintain a product backlog.

Explicit owner approval is required before:
- Accepting the GitHub Marketplace Developer Agreement or other binding terms.
- Creating or transferring ownership to a GitHub organization or app.
- Requesting publisher/financial verification or submitting identity, tax, or payment details.
- Publishing a Marketplace listing or release that represents a commercial commitment.
- Setting or changing prices, enabling paid plans, starting paid infrastructure, or incurring charges.
- Sending customer messages, issuing refunds, changing payouts, or handling customer funds.
- Merging/deploying changes that alter production behavior or customer data processing.

Do not ask the owner to repeat decisions already recorded. Ask only when a genuine account, legal, financial, identity, security, or production authorization boundary is reached.

## First product prototype status (2026-12-28)

A first deterministic Action prototype now exists at `marketplace/release-readiness-action/` in this repository:

- Root metadata for the isolated package is present as `action.yml`.
- The Node.js implementation checks changelog presence/non-empty content, workflow YAML presence, and lockfile evidence for supported package manifests.
- It emits a JSON report, GitHub Actions outputs, and a step summary.
- It uses Node built-ins only, makes no network calls, reads no credentials, and does not mutate dependencies or publish releases.
- Unit tests cover clean, warning, skipped-manifest, traversal, and symlink-escape cases.
- CI has been wired to run the Node test suite when the package changes.

This is a prototype inside the backend repository, not yet a standalone Marketplace repository. The CI result must be checked before calling it tested. It does not check actual workflow run conclusions, dependency vulnerabilities, changelog correctness, or reproducible builds. The next step is to validate the prototype, then extract it into a dedicated public Action repository only after the repository/license and release approach are resolved.

## Current prerequisites and honest status

- Canonical backend: `koalstingkdelaney-gif/Ghostcorp`.
- Website/VR repository: `koalstingkdelaney-gif/ghostcorpnet-site`.
- Existing repository notes already describe product drafts, a Gumroad checkout/verifier, and guarded customer workflows. Those are not evidence of a live end-to-end sales operation.
- The backend repository currently has no declared license. Do not label its code open source or package it for resale until the owner chooses an appropriate license and third-party obligations are reviewed.
- The current GhostCorp GitHub identity is a personal-account repository. Paid GitHub App plans require an eligible organization-owned app and verified publisher status. Organization creation, domain verification, 2FA policy, and account-level actions remain owner-controlled.
- No Marketplace product has been published from this work. No paid listing, price, customer, installation count, or revenue is being claimed.
- The existing worker installer PR (#117) is a separate deployment foundation and does not provide a Marketplace integration or direct access to ChatGPT conversations.

## First engineering milestones

1. Inspect repository architecture and existing tests to select the smallest viable Release Readiness Action scope.
2. Create a dedicated action repository or isolated action package so Marketplace metadata and releases do not get mixed into the backend service.
3. Implement the deterministic local checks and fixture tests before adding any network permissions.
4. Add CI, provenance output, security review, README, examples, and a sample report.
5. Publish nothing until the owner approves the release and required Marketplace agreement steps.
6. After adoption evidence exists, evaluate the GitHub App candidate and paid Marketplace eligibility. Do not build billing first and hope customers appear later.

## Evidence standard

Every status update must distinguish **implemented**, **tested**, **released**, **Marketplace-listed**, **installed/adopted**, **paid**, and **revenue verified**. These are separate states. A passing test is not a deployment; a release is not a Marketplace listing; an installation is not a paying customer; and a payment event is not reconciled revenue.
