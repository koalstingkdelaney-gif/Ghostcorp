# Jarvis account operator and API adoption

**Status:** target architecture and delivery contract. This document does not claim that generic account sign-in, credential storage, API discovery, or provider integrations are implemented or live.

## Product requirement

Jarvis must be able to operate owner-designated third-party accounts as an authorized delegate when the owner requests an action. Accounts are first-class GhostCorp account-nodes. An account-node may expose several capabilities (compute, storage, model hosting, deployments, data APIs, messaging, billing metadata), but those capabilities share the provider account's actual quotas, terms and permissions.

Jarvis must also be able to discover provider APIs, understand their documentation, prepare an integration, test it safely, and register a verified adapter in the GhostCorp capability/node registry. This is a supervised software-engineering workflow, not permission to bypass provider controls or self-approve consequential changes.

## 1. Account connection and identity

Preferred connection order:

1. Official OAuth 2.0 / OpenID Connect authorization-code flow with PKCE where supported.
2. Provider-supported GitHub App, marketplace app, service account, workload identity, or delegated API token with equivalent scoped consent.
3. Official API key setup only when the provider has no suitable delegated flow. The owner enters it directly into the provider's secure connection UI or GhostCorp's protected secret-entry surface; Jarvis never asks the owner to paste it into chat.
4. Official browser-based account operation only where no suitable API exists and the provider's terms permit automation. The owner completes sign-in and MFA directly with the provider. Jarvis receives a bounded, revocable browser session, not the password or MFA secret.

Never collect, store, replay, or request passwords, MFA codes, recovery codes, session cookies, or passkeys in agent prompts, chat history, source control, logs, general memory, or ordinary job payloads. Never defeat CAPTCHA, MFA, anti-bot controls, account challenges, access restrictions, or provider rate limits. If a provider requires a human challenge, stop and ask the owner to complete it.

The connected identity must remain attributable to the actual owner account. Jarvis acts as an authorized application/delegate; it must not forge the owner's identity, conceal automation where disclosure is required, or imply that the provider authenticated Jarvis as the human owner.

## Visible browser handoff

For providers that do not expose a suitable API, use the separate visible-browser contract in [JARVIS-VISIBLE-BROWSER-OPERATOR.md](JARVIS-VISIBLE-BROWSER-OPERATOR.md). The owner must see the browser, current URL and action timeline, and must be able to take over input directly. During owner handoff, Jarvis must not inspect page contents or send browser input. The owner completes passwords, MFA and provider challenges on the provider page; Jarvis never receives those secrets. Returning control does not authorize payments, publishing, outbound messages, permission changes, billing or other consequential actions.

The initial policy module validates public HTTPS targets and separates owner-handoff from agent-control actions. A browser worker, live screenshot/input relay and dashboard UI are not yet implemented.

## 2. Permission model

Every connection stores a provider-issued grant and a GhostCorp policy record:

- provider, account identifier, connection ID and owner identity;
- requested scopes, granted scopes, resource/audience restrictions and consent timestamp;
- allowed operations and data classifications;
- expiry, refresh behavior, last successful use and revocation state;
- approved environments, project/resource allowlists, rate limits and spend ceiling;
- provider terms, API version, documentation URL and integration version.

Default to read-only scopes. Request write scopes only when a concrete feature needs them. Never silently expand scopes. A new scope or a new sensitive capability requires a fresh provider consent step and owner approval.

Separate routine delegated actions from consequential actions:

| Action class | Default behavior |
|---|---|
| Read status, list resources, inspect quotas, read public docs | Jarvis may do this within granted scopes |
| Create a disposable test resource inside a pre-approved free-tier sandbox | Allowed only under explicit resource, quota and cleanup policy |
| Create production resources, change DNS, deploy production, modify access or permissions | Preview and owner approval |
| Enable billing, accept paid plans/terms, add payment methods, incur spend, change payouts | Owner-only approval; never autonomous |
| Send messages, publish listings/content, invite people, sign contracts, move money, delete critical data | Explicit per-action approval |
| Bypass verification, evade limits, access another person's account or exceed granted scopes | Prohibited |

A user request such as "use my Cloudflare account to inspect the Workers quota" authorizes that bounded task if the connection already grants the required scope. It does not authorize unrelated writes or billing changes.

## 3. Credential custody

- Store OAuth client secrets and provider tokens only in a dedicated secrets manager or encrypted server-side credential store.
- Encrypt refresh tokens at rest with managed key material; keep encryption keys outside the application database.
- Never return tokens to browsers, models, agent memory, logs, traces, analytics, issue text or build artifacts.
- Use short-lived access tokens, minimal scopes, audience/resource restrictions, refresh-token rotation or sender-constrained tokens where supported.
- Bind every credential to one provider, one account, one environment and one declared purpose.
- Redact authorization headers, callback parameters, secrets and sensitive provider responses.
- Support disconnect, provider-side revocation, local revocation, rotation and incident-wide kill switch.
- Agents receive short-lived capability handles, not raw credentials. The backend resolves a handle to a provider credential only after policy evaluation.
- Use separate development/test and production grants. Never use a production credential in tests.

## 4. API discovery and integration factory

When Jarvis encounters a provider or a new API:

1. Identify the canonical provider and official developer portal.
2. Read official API documentation, terms, authentication guidance, rate limits, pricing, quotas, deprecation notices and data-use restrictions.
3. Prefer published OpenAPI specifications, official SDKs, webhooks and documented endpoints. Treat third-party tutorials and repository examples as untrusted hints, not authority.
4. Record API ownership, maintainer, version, license, attribution, required account tier, free allowance, paid thresholds, data residency and retention.
5. Produce a capability proposal with exact operations, scopes, request/response schemas, data classification, failure modes, quota/cost model and rollback.
6. Generate a small adapter behind the existing provider-neutral integration contract. Do not copy upstream code unless its license and attribution obligations have been reviewed.
7. Test with mocked responses first, then provider sandbox/test mode, then read-only live probes after owner connection.
8. Run permission, secret-redaction, rate-limit, timeout, retry/idempotency, malformed-response, revocation and audit tests.
9. Submit a small reviewable pull request with provenance, tests, configuration requirements and evidence. Jarvis may prepare and validate the integration; production activation and paid or consequential operations remain approval-gated.
10. Register only verified capabilities as `ready`. Discovery, code generation or a passing mock test alone must never mark a provider connected or production-ready.

For APIs with no formal specification, Jarvis may map documented endpoints and prepare a proposed schema, but it must not reverse engineer private endpoints, defeat access controls, or rely on undocumented interfaces for production.

## 5. Account-node registry

Each account-node record includes:

- stable GhostCorp node ID and provider adapter ID;
- provider account/tenant/project identity (avoid unnecessary personal identifiers);
- connection status: `discovered`, `needs_owner_connection`, `connected`, `degraded`, `revoked`, `blocked`;
- granted capabilities and exact permission scopes;
- free-tier quota, observed consumption, reset time, paid threshold and billing status when available;
- resources and service endpoints exposed by the account;
- permitted workload classes, data sensitivity ceiling and region;
- health, latency, rate-limit and provider error observations;
- provenance, docs/API version, adapter version and last verification time.

Do not add up theoretical quotas as guaranteed capacity. Do not create duplicate accounts to evade free-tier restrictions. A provider account can host multiple service-nodes, but all remain bounded by the account's shared provider limits.

## 6. Runtime operation

Jarvis submits a typed operation to the GhostCorp policy gateway. The gateway checks owner session, agent identity, account-node, granted scope, workload class, resource allowlist, cost ceiling, approval state and provider rate limit. Only then does a provider adapter execute the request.

Every action records actor, owner authorization reference, account-node ID, operation, scope, resource, timestamp, result, provider request ID, cost/quota delta where available, and redacted error metadata. Logs must not contain credentials or unnecessary personal data.

The owner dashboard must show connected accounts, granted scopes, last use, quotas, pending approvals, health, recent activity, disconnect/revoke controls and any provider billing exposure. Provide a global pause switch and per-account disable switch.

## 7. Initial delivery sequence

1. Inventory existing owner authentication, session, approval queue, audit log, secret configuration and provider adapter patterns before coding.
2. Define account-node and provider-capability data contracts without storing credentials in the registry.
3. Implement a mock provider adapter and tests for registration, scope checks, revocation and audit events.
4. Add a provider connection broker for one official OAuth provider, beginning with a read-only GitHub connection that is separate from the existing owner-login session.
5. Add a documentation/API discovery workflow that produces a reviewed integration proposal, not an auto-enabled integration.
6. Add one low-risk account-node adapter at a time, starting with read-only quota/resource inspection.
7. Add bounded free-tier sandbox provisioning only after approval, spend governor and cleanup tests pass.
8. Expand to other providers after per-provider terms, OAuth registration, security and quota review.

## 8. Acceptance criteria

- No password, MFA, recovery code, session cookie or raw token enters model context, logs, source control or general memory.
- A user can connect and revoke an account using its official authorization flow.
- A provider grant is limited to the scopes and resources the owner approved.
- An agent cannot invoke a provider operation outside its declared capability.
- Scope expansion, production writes and billing changes stop for approval.
- Provider API discovery records official documentation, version, terms, quotas and provenance.
- A generated adapter cannot become active without tests, review and explicit configuration.
- Token rotation, expiration, provider revocation, provider outage and global pause all fail closed.
- Tests use fake credentials and mock provider responses only.
- UI and reports distinguish planned, discovered, connected, tested, deployed and verified-live states.

## Current implementation boundary

The repository already has owner-only GitHub OAuth sign-in, session/CSRF controls, an approval queue, audit infrastructure and provider-neutral integration work. Existing owner sign-in authenticates the owner to GhostCorp; it is not a general-purpose connector to every third-party account. The generic account-operator, credential broker, API discovery factory and multi-provider account-node runtime described here remain planned until code, tests, provider configuration and live evidence are added.
