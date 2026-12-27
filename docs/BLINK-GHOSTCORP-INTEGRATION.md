# Blink + GhostCorp Integration Plan

**Status:** PROPOSED / DOCUMENTED. No Blink workspace, project, OAuth connection, deployment, or external credential has been configured by this change.

**Decision:** Blink is an optional rapid-prototyping and UI-generation tool. The existing GhostCorp backend and website/VR repositories remain authoritative. Do not replace either repository or migrate production data into Blink.

## 1. Existing system boundaries

- Backend: `koalstingkdelaney-gif/Ghostcorp` — existing FastAPI services, federation registry, agent queue, policy and audit foundations, and simulated ledger.
- Website / VR: `koalstingkdelaney-gif/ghostcorpnet-site` — existing public website, Quest-compatible VR client, and owner-authenticated gateway integration.
- Blink: optional project workspace for disposable prototypes and isolated public demos. It is not the source of truth for GhostCorp identity, permissions, business data, agent state, financial records, or VR world state.

The website must continue to call the existing backend contracts. The VR client remains a client of authenticated GhostCorp state, not a separate database or authority.

## 2. Free-first decision and known Blink constraints

The currently published Blink Free plan is $0 and advertises five build credits per day, capped at 30 per month. It supports public projects and a Blink-hosted preview URL, database and sign-in. It does **not** include private projects, production hosting, custom domains, code downloads, or GitHub synchronization. Paid tiers add those capabilities; therefore none are assumed or authorized here.

Consequences:

1. Do not enter customer records, private business data, owner-only data, access tokens, OAuth secrets, payment credentials, or production configuration into a free Blink project.
2. Do not rely on a free Blink project as a private production admin console.
3. Do not promise a direct two-way GitHub integration on the free plan.
4. Treat a Blink prototype as disposable until its generated source is independently reviewed and transferred into the existing repository through an approved path.
5. Do not purchase credits, start a paid trial, upgrade, add a custom domain, or enable a billable hosting feature. Spend cap remains USD $0 absent separate explicit approval.
6. Recheck Blink plan limits and export terms before each integration milestone because vendor terms can change.

References:
- https://blink.new/pricing
- https://blink.new/faq
- https://blink.new/docs/grow/export

## 3. Target integration topology

```text
Blink prototype (public, synthetic data only)
        |
        | reviewed UI/source concepts; no production secrets
        v
Existing GhostCorp website repository
        |
        | same-origin, authenticated, versioned API calls
        v
Existing GhostCorp FastAPI backend
        |
        +--> federation / policy / audit
        +--> durable task queue and agent runtime
        +--> existing business services and ledgers
        |
        v
Existing owner-authenticated VR client
```

Blink must not connect directly to the production database. It must not create a parallel user directory, agent registry, ledger, task queue, or VR world-state store. Any future API integration must go through the existing backend's documented, authenticated, versioned routes.

## 4. Initial useful scope

Use Blink first for a **synthetic-data GhostCorp Operations UI prototype** only:

- Read-only overview cards for service health, task counts, and public-safe milestone summaries.
- Clearly labeled simulated sample records.
- A navigation and dashboard usability experiment.
- A mock agent roster with no live controls or credentials.
- A public-safe product/demo page if desired.

Do not prototype destructive controls, payouts, customer exports, secrets management, production agent execution, or owner authentication using real data.

After review, recreate or port approved UI components into the existing website repository. Keep its current visual system, routes, authentication, VR client, build scripts, and deployment workflow.

## 5. API integration contract for a later phase

No new endpoint is authorized by this document. Before connecting any UI:

- Inventory the actual routes, request/response schemas, authentication middleware, CSRF/origin requirements, and rate limits in the current backend and website.
- Reuse the existing owner session / same-origin gateway pattern where appropriate. Never put backend bearer tokens, GitHub OAuth secrets, or admin tokens in browser JavaScript, Blink prompts, or public configuration.
- Expose a narrow read-only projection for the dashboard. Return only fields required for the screen; omit secrets, personal data, customer-level data, internal topology, and private financial details.
- Use explicit response schema versions, bounded pagination, timeouts, safe error messages, and `Cache-Control: no-store, private` for owner-only responses.
- Enforce authorization on the server for every request. Hiding a button in the UI is not authorization.
- Keep write actions disabled in the first integration. Any later mutation requires role checks, policy evaluation, idempotency, audit correlation, rate limits, and an explicit approval path for high-impact actions.
- Treat Blink-generated code, prompts, dependencies, and imported content as untrusted until reviewed.

## 6. Source-control and change-management rules

- Never replace either existing repository with a Blink-generated project.
- Never allow Blink sync to overwrite the existing backend or website architecture without a reviewed diff.
- Keep experiments in a dedicated branch or isolated prototype repository. Do not connect a public Blink project to a production repository.
- Review licenses, dependency changes, generated secrets/configuration, accessibility, performance, and security before porting code.
- Add tests to the existing website/backend workflows. Run them and record exact results; do not infer passing status from a successful commit.
- Keep production deployment, DNS, OAuth, payment-provider changes, and data migrations outside this prototype scope.

## 7. Delivery phases and acceptance criteria

### Phase 0 — repository and provider reconnaissance
- Inspect current default branches, open PRs, workflows, and architecture docs before each code change.
- Confirm the current Blink plan and whether the user has an existing workspace/project.
- No account or project is created automatically.

**Acceptance:** current source locations and plan constraints are documented; no paid action occurs.

### Phase 1 — isolated Blink prototype
- Build only a public-safe, synthetic-data dashboard.
- Use no production endpoint or secret.
- Label all values as demo/simulated.

**Acceptance:** the prototype cannot read or mutate GhostCorp production state; no sensitive information is present.

### Phase 2 — reviewed source transfer
- Obtain source through a plan-supported export method or recreate the approved components manually.
- Inspect every changed file and dependency.
- Port only the required presentation components into a feature branch of the existing website repository.

**Acceptance:** no unrelated architecture replacement, no credentials, dependency/license review complete, existing tests pass.

### Phase 3 — read-only backend integration
- Reuse existing owner authentication and narrow server-side projections.
- Add authorization-negative tests, schema tests, cache-header tests, and browser smoke checks.
- Use synthetic fixtures first, then a controlled staging environment if one exists.

**Acceptance:** unauthenticated and unauthorized requests are denied; no private data leaks; all CI checks pass.

### Phase 4 — optional controlled operations
- Consider narrowly scoped actions only after read-only integration is proven.
- Require policy checks, audit trails, idempotency, revocation, approval gates, and resource ceilings.
- Keep money movement, spending, account changes, customer communications, public publishing, and production deployment approval-gated.

**Acceptance:** security review and explicit owner approval before any live mutation.

## 8. Current implementation state

| Item | State |
|---|---|
| Existing backend repository inspected | VERIFIED |
| Existing website/VR repository metadata and recent commits inspected | VERIFIED |
| Blink published plan constraints reviewed | VERIFIED |
| Integration architecture documented | PROPOSED |
| Blink account/workspace connected | NOT CONFIGURED |
| Blink project created | NOT CONFIGURED |
| GitHub sync from Blink | NOT CONFIGURED |
| Production API connection | NOT CONFIGURED |
| UI ported into website repository | NOT IMPLEMENTED |
| Tests for Blink integration | NOT APPLICABLE YET |
| Deployment / live verification | NOT PERFORMED |

## 9. Next engineering actions

1. Inspect the website repository's active PRs and latest source tree; avoid conflicting with the current VR work.
2. Locate the existing dashboard and owner-session components before adding UI.
3. Identify a minimal read-only backend projection using existing routes; add no duplicate API until a gap is demonstrated.
4. Build the synthetic-data prototype only if the user's Blink workspace is available and the free-plan visibility is acceptable.
5. Port reviewed components into the existing website branch and run the existing CI suite.

**No production data, secrets, billing, hosting, account settings, DNS, payment systems, or live deployments are changed by this plan.**
