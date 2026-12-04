# Customer Value, Feedback, and Continuous Expansion

## Purpose

GhostCorp should serve a broad market without pretending that every customer wants the same thing. The platform presents a clear, reusable catalogue of capabilities to everyone, then builds a customer-specific view from that customer's stated goals, approved data, and feedback.

The system must continuously discover useful improvements for both existing customers and the wider platform. "Always working" means durable scheduled jobs with bounded frequency, retries, budgets, monitoring, and a pause switch—not an unbounded process that burns compute or sends unsolicited messages.

## Two layers of the offer

### 1. General capability catalogue

Every visitor can browse the capabilities GhostCorp actually supports or is actively developing. Each entry must show:

- What problem it addresses and who may benefit.
- Current status: available, beta, planned, or unavailable.
- Inputs, outputs, integrations, and prerequisites.
- Price or free-tier status where known.
- Data access and privacy requirements.
- A demo, documentation, and limitations where available.

Do not list speculative features as available products. The catalogue can be broad, but status must be honest.

### 2. Customer-specific opportunity map

After a customer explains their goals, the system can show a tailored set of relevant capabilities, integrations, workflows, and proposed expansions. Each suggestion includes:

- The customer's stated need and supporting evidence.
- Proposed solution and expected outcome.
- Dependencies, delivery estimate, risks, and cost range.
- Whether it is standard, configurable, or custom work.
- What information or approval is needed from the customer.

Customer-specific ideas remain private to that customer unless they explicitly opt to share them as anonymized or public suggestions. Never expose one customer's business data, plans, pricing, or ideas to another customer or to public agents.

## Customer idea intake

Provide a public suggestion endpoint and an authenticated customer workspace for submitting:

- Problems they want solved.
- New features or integrations.
- Improvements to an existing workflow.
- Products they wish existed.
- Accessibility, device, or performance needs.
- Permission to contact them about the idea (separate, explicit choice).

Submissions should include source, time, status, tenant/customer scope, optional contact permission, and a privacy classification. Public intake must have rate limits, spam controls, retention rules, and deletion handling. Do not require an email address just to submit an idea.

Suggested lifecycle:

1. Received
2. Triaged
3. Researching
4. Needs clarification
5. Candidate roadmap item
6. Validating demand
7. Approved for build
8. In development
9. Released
10. Declined or archived with a reason

## Continuous intelligence roles

These are distinct governed workers, not one all-powerful bot.

### Customer Expansion Researcher

Runs on a scheduled cadence and whenever a new eligible customer idea arrives. It:

- Reviews customer-submitted ideas within the permitted tenant scope.
- Groups duplicate or related requests without merging customer identities.
- Researches public evidence of the problem and existing alternatives.
- Identifies affected customer segments and possible demand.
- Drafts customer-specific opportunities and cross-customer aggregate trends.
- Produces evidence links, confidence, uncertainty, and a recommended next validation step.
- Never contacts customers, changes contracts, publishes claims, or spends money without authorization.

### Platform Expansion Scout

Runs continuously on a bounded schedule independent of customer submissions. It:

- Reviews public technology changes, open-source projects, standards, and integration opportunities.
- Identifies gaps in the general capability catalogue.
- Finds reusable components and projects with explicit contribution pathways.
- Evaluates licenses, security posture, maintenance activity, compatibility, and integration cost.
- Proposes new general-purpose features and product experiments.
- Creates research records or reviewable GitHub issues/PRs within its permissions.
- Does not copy proprietary code, bypass access controls, or claim partnerships without confirmation.

### Product Validation Analyst

Reviews proposed ideas before engineering commitment. It:

- Tests whether the problem is specific and evidence-backed.
- Separates broad reusable demand from one-customer custom requirements.
- Checks feasibility, support burden, security, privacy, licensing, and unit economics.
- Recommends build, prototype, partner, defer, or decline.
- Requires evidence before describing an idea as validated demand.

### Customer Success Monitor

Tracks approved customer outcomes and support signals. It:

- Detects recurring friction and service failures.
- Suggests documentation, onboarding, and workflow improvements.
- Creates private customer-specific action items.
- Escalates sensitive or urgent issues to an authorized human.
- Does not inspect unrelated customer tenants.

## Scheduling and autonomy controls

- Use the existing durable job queue and worker architecture where suitable.
- Use scheduled, bounded jobs with jitter, leases, idempotency, backoff, maximum attempts, and dead-letter handling.
- Separate public research tasks from private customer-data tasks.
- Give every worker a narrow tool allowlist, data scope, time budget, and spend cap.
- Keep paid spend at $0 by default before revenue. Prefer public documentation, open data, and approved free-tier access.
- Do not let workers raise their own budgets, create credentials, approve their own changes, or disable monitoring.
- Require human approval for customer outreach, public publishing, purchases, contract changes, production deployments, and access to sensitive data.
- Provide global pause, per-worker pause, audit history, and a visible last-run/next-run/error state.
- If no safe model or compute capacity is available, queue work and report it as waiting; do not silently fall back to paid APIs.

## Customer-facing experience

A customer should see:

1. The general GhostCorp capability catalogue.
2. Their own private workspace and relevant capability shortlist.
3. Their submitted ideas and their current status.
4. Research summaries and proposed expansions related to their goals.
5. A clear distinction between standard features, configurable integrations, and custom projects.
6. An approval step before paid work or changes to their systems.
7. A feedback control to correct, reject, or refine recommendations.

The owner dashboard should show aggregate demand and worker health without exposing private customer content to other customers or public visitors.

## Measures of success

Track, with appropriate aggregation and privacy controls:

- Idea-to-triage time and idea-to-decision time.
- Share of ideas with evidence and clear customer value.
- Validated demand by segment, not just raw submission count.
- Proposal acceptance and delivery success.
- Customer outcome improvement, retention, and satisfaction.
- Research cost per useful finding.
- False-positive rate and duplicate suggestion rate.
- Worker uptime, missed schedules, retries, queue age, and policy blocks.
- Revenue and contribution margin only when supported by reconciled transactions.

## First implementation milestones

1. Extend the current customer problem intake with tenant scope, privacy class, category, and explicit contact permission.
2. Add a public general capability catalogue with truthful availability states.
3. Add private customer opportunity records and a review queue.
4. Add scheduled Customer Expansion Researcher and Platform Expansion Scout task definitions using the durable queue.
5. Add a Product Validation Analyst workflow and evidence requirements.
6. Add customer-facing idea status and owner-facing worker health.
7. Connect approved research providers only after checking terms, quotas, and credentials.
8. Test tenant isolation, rate limiting, deletion, schedule recovery, spend caps, and emergency pause.

## Acceptance criteria

- A visitor can browse general capabilities without seeing another customer's data.
- A customer can submit an idea without being forced to provide contact details.
- Contact permission is explicit and separate from idea submission.
- A customer's private ideas and opportunity map are visible only to authorized users in that tenant and GhostCorp owner roles.
- The Customer Expansion Researcher can process eligible customer ideas on a schedule and produce evidence-linked drafts.
- The Platform Expansion Scout can produce general expansion proposals even when no customer ideas arrive.
- Both workers use bounded schedules, durable leases, retries, budgets, audit events, and pause controls.
- No worker sends unsolicited messages, purchases services, publishes unapproved claims, or deploys production changes.
- Tests prove tenant isolation, privacy boundaries, and correct worker scheduling before production activation.

Until deployed workers and their schedules are verified, describe these roles as designed or in development, not as continuously running.
