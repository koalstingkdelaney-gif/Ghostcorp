# GitHub-Native Business Operating Model

Last reviewed: 2026-12-29

## Objective

Use GitHub as GhostCorp's primary engineering and automation control plane, and treat public GitHub projects as a governed source of reusable business capabilities. The business should learn from proven implementations, reuse compatible services, and keep a clear record of the people and organizations that created them.

GitHub is not assumed to be the only runtime. The operating model separates the control plane, execution plane, and systems of record.

## 1. What GitHub should operate

| GitHub capability | GhostCorp business use | Boundary |
|---|---|---|
| Repositories and pull requests | Source of truth for code, configuration, business playbooks, policies, integration adapters, and review history | Protect secrets and private customer data; do not put credentials in Git |
| Issues and Projects | Work intake, roadmap, owner approvals, contributor assignments, defects, and release tracking | Issues are not a substitute for a protected customer CRM or financial ledger |
| GitHub Actions | CI, tests, dependency checks, scheduled maintenance, documentation builds, release packaging, and bounded event-driven automation | Ephemeral jobs, concurrency and billing quotas apply; do not use as an always-on server |
| GitHub Pages | Public documentation, status pages, static product pages and approved marketing content | Static hosting only; no private business logic or secrets |
| GitHub Packages and Releases | Versioned internal/public packages, signed release artifacts, changelogs, and provenance | Check package storage and usage quotas; publish only approved artifacts |
| Codespaces and dev containers | Reproducible development workspaces for GhostCorp and contributors | Development compute has monthly quotas and can incur charges beyond included usage |
| Dependabot and code scanning | Dependency updates and security feedback | Findings require triage; automated updates still need review and tests |
| Marketplace and GitHub Apps | Discover business, engineering, analytics, deployment, security and collaboration tools | Review app permissions, data handling, pricing and vendor terms before connecting |

## 2. How GhostCorp should learn from GitHub

Run a repeatable discovery-to-integration pipeline:

1. **Discover:** search repositories, GitHub Marketplace, maintained SDKs, templates, Actions, and relevant public projects by capability.
2. **Identify:** record the original creator, maintainers, canonical URL, release activity, contributors, and support/community channels.
3. **Qualify:** inspect the full license (including directory-specific terms), maintenance, releases, open security advisories, dependency tree, architecture, data handling, cost, and resource requirements.
4. **Compare:** benchmark candidates against GhostCorp's current implementation and at least one alternative. Do not adopt a tool merely because it is popular.
5. **Prototype:** isolate the candidate behind an adapter or separate service. Use synthetic or non-sensitive test data first.
6. **Verify:** add tests, security controls, observability, performance checks, backup/restore and failure behavior.
7. **Integrate:** submit a small pull request that records what changed, why, source attribution, license obligations, version pin, tests and rollback.
8. **Operate:** monitor releases and security advisories, update deliberately, and remove tools that become unsafe, unmaintained or uneconomic.

The registry in [EXTERNAL-PROJECT-INTAKE-REGISTRY.md](EXTERNAL-PROJECT-INTAKE-REGISTRY.md) is the initial intake list. Existing [OPEN-SOURCE-CATALOGUE.md](OPEN-SOURCE-CATALOGUE.md) remains the broader infrastructure catalogue.

## 3. Business execution architecture

### GitHub control plane
- Repository policies and reviewed configuration.
- Issue/project queues for work and approvals.
- Actions workflows for bounded automation.
- Release records, artifacts, SBOMs and deployment provenance.
- Audit trail through commits, PRs, workflow runs and release approvals.

### Execution plane
- GitHub-hosted Actions runners for temporary jobs and CI.
- External hosting such as the already documented Render/Cloudflare/Supabase plans for persistent APIs, databases, queues and web services, only after owner approval and verification.
- Self-hosted runners only on explicitly enrolled, isolated machines with scoped tokens, patching, network restrictions and a shutdown path.
- Third-party GitHub projects run as separately governed services or libraries, not as unreviewed code inside the core backend.

### Systems of record
- Keep customer, commerce, financial and identity data in access-controlled services designed for those purposes.
- Store only references, deployment metadata, non-sensitive configuration and audit summaries in GitHub.
- Never use a public repository, issue, commit, Actions log or artifact as a place for credentials, payment data, private customer records or sensitive personal information.

## 4. Business workflows to automate first

1. **Research and opportunity intake:** scheduled discovery of public problems, customer needs and useful software; retain source links and confidence.
2. **Product development:** convert validated opportunities into issues, small PRs, tests, release notes and staged deployments.
3. **Quality and security:** run tests, linting, dependency review, secret scanning and artifact checks on every relevant PR.
4. **Content and distribution:** prepare approved release notes, documentation and marketing drafts; require human approval before publishing or contacting customers.
5. **Operations:** scheduled health checks, backup verification, integration drift checks and concise operational reports.
6. **Revenue workflows:** connect approved product listings, checkout and fulfillment services through documented APIs; keep pricing, contracts, payments, refunds and payouts behind explicit owner approval and reconciliation.

## 5. Guardrails and cost controls

- Default to $0 additional spend. Set workflow concurrency, timeouts, artifact retention and schedule limits.
- Disable or fail closed on workflows that require a paid service, new credential, external publication or customer-facing action until approved.
- Use least-privilege GitHub App tokens and short-lived credentials; avoid broad personal access tokens.
- Pin third-party Actions to reviewed immutable commit SHAs and review their permissions and supply-chain posture.
- Treat repository content, issues, PR descriptions, external Actions and downloaded artifacts as untrusted input.
- Never run untrusted pull-request code with write-capable secrets or privileged self-hosted runners.
- Require human approval for purchases, financial movement, account creation, outbound messages, access grants, legal commitments and production changes.
- Keep an emergency pause switch and documented rollback path.

## 6. GitHub's real limits

GitHub is a strong development and automation platform, not unlimited free compute. Public-repository standard Actions runners have different billing treatment from private-repository runners; private usage can draw from included allowances and then be billed. Codespaces has monthly included compute/storage quotas for personal accounts and charges beyond them. Pages is static hosting, not a backend runtime. Verify current plan limits and account budgets before enabling workflows.

Official documentation:
- [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions)
- [GitHub-hosted runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)
- [Codespaces billing](https://docs.github.com/en/billing/concepts/product-billing/github-codespaces)
- [What are Codespaces?](https://docs.github.com/en/codespaces/about-codespaces/what-are-codespaces)

## 7. Rollout sequence

1. Inventory current GhostCorp repositories, Actions workflows, secrets usage, deployment targets and existing automation. Preserve current architecture.
2. Establish a small set of reusable workflow templates: tests, dependency/security checks, scheduled repository health, release validation and deployment approval.
3. Connect each business capability to a reviewed provider or open-source project through a documented adapter and owner-controlled credentials.
4. Add an integration register showing owner, data accessed, permissions, cost model, failure mode, status and last verification.
5. Move one low-risk business workflow at a time into scheduled/event-driven Actions, measuring reliability and cost.
6. Keep persistent workloads on an approved runtime and verify end-to-end behavior before describing them as operational.

## Status boundary

This document defines the target operating model. It does not claim that GitHub Actions, Marketplace apps, external services, or business workflows have been newly configured, deployed, or authorized. Each implementation must be evidenced by its own reviewed pull request and runtime verification.
