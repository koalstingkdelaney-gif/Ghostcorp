# GhostCorp: legislation, VR, bounty and hosting research

Research snapshot: 2026-12-05. This is a selective starting point, not an exhaustive or continuously updated survey of every jurisdiction, bill or opportunity. Statuses, eligibility, pricing and program rules change; recheck official sources before acting. Not legal, financial or investment advice. No outside testing, submissions, account creation, donation agreement, payment or production deployment is claimed.

## Legislative watch: distinguish proposals from law

- [S.1106, United States Leadership in Immersive Technology Act](https://www.congress.gov/bill/119th-congress/senate-bill/1106): Congress.gov lists it as **introduced**, referred to committee. Its text proposes an immersive-technology advisory panel and study, not the construction or ownership of a government metaverse. We do not know if this is the bill the owner meant.
- [H.R.7757, KIDS Act](https://www.congress.gov/bill/119th-congress/house-bill/7757): Congress.gov lists **passed House, referred in Senate**, not enacted. Its provisions may affect qualifying online services, games and chatbots; scope and final text could change. [CRS analysis](https://www.congress.gov/crs-product/LSB11465) distinguishes the sections and coverage conditions. Do not treat the proposal as existing law.
- [S.1748, Kids Online Safety Act](https://www.congress.gov/bill/119th-congress/senate-bill/1748): Congress.gov reports it was **ordered reported by committee**, not enacted. Compare [CRS analysis](https://www.congress.gov/crs-product/IF12730) with the latest bill text; different versions and definitions matter.
- **Existing law:** The FTC's [COPPA guidance](https://www.ftc.gov/business-guidance/resources/complying-coppa-frequently-asked-questions) explains when child-directed services or services with actual knowledge of collection from children under 13 are covered, including parental notice/consent and data protection. Indiana's [consumer data protection law](https://iga.in.gov/legislative/2023/bills/senate/5) was enacted with a 2026 effective date; applicability depends on the statutory thresholds, definitions and exceptions. Check the [current code](https://iga.in.gov/ic/2025/Title_24.html) and relevant jurisdictions. These notes do not establish whether GhostCorp is covered or compliant.

**Design direction, not a compliance claim:** minimize data collection, keep accounts private by default, add clear blocking/reporting and moderation workflows, accessible parental controls where applicable, explicit AI identity, retention/deletion and incident-response procedures. Do not collect identity documents or enable child-facing accounts as a shortcut without a privacy and legal review. Track the bill identifier, exact text version, latest action, jurisdiction, scope and owner decision before translating any proposal into a requirement.

## Original VR world: next reviewable milestone

The separate `ghostcorpnet-site` repository already contains WebXR and world-related code. It was inspected at site `main` commit `409188f09bb17018a7eacc2fecb765e0886d06ef`; overlapping VR and auth pull requests remain open. This backend branch does **not** modify the site, demonstrate a live multiplayer world, or establish Quest hardware performance. Do not replace the existing site or duplicate those PRs.

1. Reconcile the existing site VR branches, choose one authenticated backend/data authority, and write an end-to-end contract for public versus private events, tenant scope, and offline/disconnected state.
2. Build one original, accessible shared-world vertical slice in the **existing site repository**: a navigable district with locomotion choices, comfort settings, object interaction, and a truthful connection indicator. Use original or properly licensed assets, not copied Ready Player One characters or branding. No fake live players or private agent events in public sessions.
3. Before inviting users: test session authorization and cross-user privacy, moderation/reporting, accessibility, frame-time budgets and recovery. Verify in supported desktop browsers and on real Quest hardware. A graphics concept or CI test is not proof of a deployed world.
4. Owner chooses the initial audience and whether minors are supported; privacy and safety requirements follow from that decision. No public launch or third-party data transfer without explicit owner approval.

## Paying bounty opportunities: candidates, not permission

- [GitHub public program](https://hackerone.com/github): program describes paid severity tiers and specific in-scope assets. It prohibits excessive automated traffic; read the current program policy and eligibility before any activity.
- [Cloudflare public program](https://hackerone.com/cloudflare): lists production and open-source tiers, requires a working proof of concept for eligible reports, and prohibits testing customers and other third parties. Open scope is not third-party permission.
- [Microsoft Copilot bounty](https://www.microsoft.com/en-us/msrc/bounty-ai): reports must meet its stated severity, product and account requirements, use owned test tenants where applicable, and go through MSRC. Rewards are discretionary.
- [Internet Bug Bounty](https://hackerone.com/ibb?type=team) explicitly says **new submissions are paused** in the source checked; do not treat it as an active income source.

The existing advisory collector finds public vulnerabilities, **not** active bounty invitations. The manual program and case registry provides drafts only. Automatic or large-scale scanning, unverified AI reports, emailing findings, accepting agreements, payout onboarding, or collecting money are not implemented. Even an eligible and valid finding can be a duplicate or unpaid; no income is guaranteed. Before any automated testing, require verified program-specific permission for the exact asset, account, method, rate and timing; stop on encountering others' data; submit only independently verified findings through the specified channel. Review current scope and program terms immediately before testing and reporting.

## Permission-based free hosting

- [OSU Open Source Lab](https://osuosl.org/services/hosting/policy/) offers donated infrastructure to qualifying open-source projects, with an OSI-approved license and open development model among its conditions. The backend repository currently has no declared license; eligibility and whether a particular commercial use is allowed are unverified. See the [unsent inquiry](VOLUNTEER-HOSTING-REQUEST.md).
- A private individual or organization may choose to offer infrastructure, but no donor has agreed and no automatic connection is authorized. Document the exact owner, permitted workload, cost, isolation, access, withdrawal, storage, backup and data-handling terms before starting an isolated synthetic-data trial. Host administrators can inspect secrets and data; owner approval is required before transferring business data or deploying production.
- Existing Supabase is a database project, not a verified replacement for the SQLite backend or an always-on app server. [Hosting research](HOSTING-RESEARCH-2026-12-05.md) records other options and limits. No host, fleet or free 24/7 uptime is established.

## Building real code value

A repository's value cannot be guaranteed or inferred from lines of code. Work toward it with demonstrable outcomes: a unique product and original assets; clear code and asset ownership/licensing; a working, secure, tested deployment; reliable recovery and documentation; consented customers; and evidence of demand or revenue. Do not claim a valuation, users, payments, ownership of third-party works, or a license that has not been selected. Keep paid plans, financial accounts and production changes behind owner approval.

## Security automation in this branch

The backend CI now has a `pip-audit` job over resolved Python development and optional Meshtastic requirements and pins its GitHub Actions to reviewed source-repository commit IDs. A Dependabot configuration proposes weekly dependency and action update PRs after it reaches the default branch and GitHub enables/runs it. See [dependency-audit notes](SECURITY-AUTOMATION.md). These controls detect some known dependency issues; they do not test the deployed site or prove freedom from vulnerabilities. No settings or permissions were changed on GitHub and the separate site is not covered by this backend workflow.
