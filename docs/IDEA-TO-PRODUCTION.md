# GhostCorp Idea-to-Production Standard

**Authority:** This is the canonical cross-hive engineering and product governance standard for the GhostCorp backend. The website/VR repository and all six hives follow it by reference. This document governs the lifecycle of product, infrastructure, agent, revenue, security, integration, and VR ideas.

An idea is not complete because it was brainstormed, entered as an issue, prototyped, or merged. Completion requires evidence of integration, deployment where intended, verification, operational controls, and measured outcomes.

## 1. Capture and deduplicate
Every proposal records a stable issue or decision record, origin, proposing hive, problem, intended user/customer, expected outcome, and date. Search existing code, docs, issues, PRs, integrations, and backlog first. Link related work rather than creating duplicate systems. Preserve rejected ideas and reasons.

## 2. Evidence and validation
Separate verified facts, cited evidence, user-provided information, assumptions, and hypotheses. Validate the actual problem, buyer, urgency, workaround, and willingness to pay. For revenue proposals, estimate reachable buyers, acquisition channel, time to first paid pilot, fulfillment capacity, support burden, repeat potential, and contribution margin using explicit assumptions. Never invent demand, testimonials, customers, market size, or revenue.

## 3. Architecture and integration review
Inspect the latest state of affected repositories before editing. Map modules, APIs, schemas, data flows, owners, dependencies, and integration contracts. Reuse existing architecture where practical. Define compatibility, migration, rollback, idempotency, observability, failure handling, and data ownership. Identify duplicate services and avoid unnecessary infrastructure.

## 4. Security, privacy, legal, and consent review
Threat-model identity, authorization, secrets, tenant isolation, data collection/retention, abuse, and supply-chain risk. Review applicable provider terms, software licenses, IP, privacy, accessibility, consumer-protection, and regulatory obligations. Require explicit authorization before third-party testing, external customer contact, publishing, spending, account creation, payouts, or permission changes. Never bypass KYC, account ownership, identity verification, contracts, provider controls, or consent. Reject or redesign proposals requiring unauthorized access, hidden persistence, uncontrolled replication, or unbounded privileges.

## 5. Economic and operational feasibility
Estimate build and ongoing costs, free-tier limits, model/compute use, maintenance, support, recovery, and provider lock-in. State a budget ceiling and obtain owner approval before spending or enabling paid dependencies. Prefer a small, reversible experiment that can disprove a weak idea. Define support, refunds, cancellation, incident handling, and capacity before customer launch.

## 6. Explicit disposition
Every proposal must be marked:
- **ACCEPT** — evidence and controls justify implementation.
- **EXPERIMENT** — approve a bounded, low-cost validation.
- **DEFER** — valuable but blocked by dependency, timing, or capacity.
- **REDESIGN** — preserve the goal but change an unsafe or inefficient method.
- **REJECT** — insufficient value, unacceptable risk, unlawful, or infeasible.

Record rationale, evidence, reviewers, risk, dependencies, owner, budget ceiling, expected outcome, and review date. No silent disappearance.

## 7. Implementation and integration
Make small, reviewable changes in the correct existing repository. Add feature flags or staged rollout where needed. Add appropriate unit, integration, contract, security, regression, and migration tests. Update API contracts, docs, runbooks, monitoring, and UI. Integrate with shared identity, agent registry, permissions, audit, billing, and observability when relevant. A PR is a proposal, not a completed feature.

## 8. Verification and release
Run relevant checks and report exact commands and outcomes. Distinguish not run, failed, passed, and blocked. Verify deployment separately from merge. Test end-to-end with safe data and provider sandbox modes where available. Confirm monitoring, rollback, backup, and incident response before production side effects. Require owner approval for irreversible, financial, public, or customer-impacting actions.

## 9. Measure and improve
Compare actual results with the original hypothesis. Revenue work tracks provider-confirmed orders, refunds, fees, settled net funds, fulfillment costs, conversion, support load, and repeat purchases. Agent work tracks task benchmark, reliability, safety, cost per useful completion, and quality. Infrastructure tracks availability, latency, recovery, deployment failures, and operating cost. Keep, improve, limit, or retire based on evidence; feed lessons back to all six hives.

## Required lifecycle statuses
Use only: **PROPOSED, UNDER REVIEW, EXPERIMENT APPROVED, BLOCKED, IMPLEMENTING, IN REVIEW, MERGED, DEPLOYED, VERIFIED, DEFERRED, REJECTED, RETIRED**. Status must never imply a stage unsupported by evidence.

## Definition of fully integrated
An idea is fully integrated only when the implementation is merged, deployed where intended, tested end-to-end, permissioned correctly, documented, observable, recoverable, and its measured outcome is recorded. If deployment or external verification is unavailable, mark it incomplete and name the exact remaining gate.

## Six-hive accountability
- **FORGE:** architecture, implementation, CI, reliability, platform operations.
- **SWARM:** agent registry, capability evidence, safe evolution, benchmarks.
- **COMMERCE:** buyer validation, offers, checkout, fulfillment, reconciliation.
- **SENTINEL:** threat models, permissions, privacy, audit, incident response.
- **NEXUS:** integrations, provider contracts, health, revocation, portability.
- **WORLD:** VR, community, customer-facing spaces, accessibility, experience.

Every cross-hive proposal names a lead hive and all affected partner hives. The lead hive coordinates evidence and handoffs; it does not waive partner reviews.
