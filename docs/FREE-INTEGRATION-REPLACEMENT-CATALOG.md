# GhostCorp Free-First Integration Replacement Catalog

Status: inventory and implementation standard. This is not a claim that all listed services are connected or that their provider fees can be eliminated.

## Objective
Replace avoidable third-party integration, automation, orchestration, and connector costs with GhostCorp-owned adapters. Prefer documented free APIs, open-source protocols, self-hosted services, and existing free tiers. Preserve provider accounts and data. Do not uninstall or disconnect a working provider until its GhostCorp replacement passes acceptance tests and the owner approves cutover.

## Cost policy
- Default spend cap: USD 0.
- No paid trials, subscriptions, API usage, hosted browser credits, or billable infrastructure without explicit approval.
- A free integration layer does not make a provider's own subscription, API quota, model inference, hosting, storage, or payment processing free.
- Label each cost as: free/open source; free tier with limits; provider subscription required; usage-billed; or unknown pending verification.
- Use local or owner-hosted execution when practical, with hosted free tiers only after current limits and terms are verified.
- Never bypass provider plans, authentication, usage limits, CAPTCHA, MFA, identity checks, or terms.

## Confirmed or previously named service inventory

| Service | GhostCorp adapter target | Free-first path | Current evidence / limitation |
|---|---|---|---|
| GitHub | ghostcorp-github | GitHub REST/GraphQL API, GitHub App or scoped token | Existing GitHub connector is available in ChatGPT; GhostCorp adapter not yet implemented |
| Cloudflare | ghostcorp-cloudflare | Cloudflare documented APIs and open-source tooling | Existing Cloudflare connector available; backend adapter not yet implemented |
| OpenRouter | ghostcorp-model-gateway | API gateway with provider/model quota tracking | User previously created account; connection and current free quota require verification |
| Open WebUI | ghostcorp-openwebui | Documented Open WebUI API to an owner-controlled instance | User previously created account; instance URL and API access require verification |
| Poe | ghostcorp-poe | Official API only if currently documented and available | Consumer account reported; do not assume external API access |
| ChatHub | ghostcorp-chathub | Official API only if currently documented and available | Consumer account reported; do not automate private account scraping |
| Muse.ai | ghostcorp-muse-web | Existing API connector where supported; owner-controlled Playwright worker for approved UI tasks | Existing Muse bridge and draft browser worker; website selectors and live account test pending |
| Muse Composer / Sympose Studio | ghostcorp-sympose | Project exports, original MIDI assets, supported official interfaces | Existing private skill plugin; direct desktop control not verified |
| Dropbox | ghostcorp-dropbox | Dropbox API / existing free account quota | Existing connector tools available; GhostCorp adapter not yet implemented |
| Notion | ghostcorp-notion | Notion API and scoped integration | Existing connector tools available; GhostCorp adapter not yet implemented |
| Gmail / Google | ghostcorp-google-workspace | Official OAuth/API with minimum scopes | Existing Gmail connector available; owner consent and scopes govern access |
| Outlook | ghostcorp-outlook | Microsoft Graph API with minimum scopes | Existing Outlook connector available; owner consent and scopes govern access |
| Todoist | ghostcorp-tasks | Todoist API or open task protocol | Existing connector tools available; GhostCorp adapter not yet implemented |
| Metricool | ghostcorp-social-analytics | Official API where available; native platform analytics fallback | User previously wanted integration; access/plan/API terms require verification |
| TikTok / Instagram | ghostcorp-social-publishing | Official platform APIs and user-approved OAuth | Account creation/publishing requires owner consent and platform eligibility; no unofficial automation |
| TinyFish | Replace with ghostcorp-browser-worker | Open-source Playwright, local/owner-hosted worker, watched queue | Explicitly excluded by user due to cost; do not call or use |

## Do not assume every available ChatGPT connector is a user-used service
The ChatGPT environment exposes many possible integrations. Tool availability is not proof that the user has connected, authorized, or used an app. Only build adapters for services in the confirmed inventory or services the owner explicitly adds. Do not clone all marketplace integrations indiscriminately.

## Standard adapter contract
Every adapter should implement a common interface:
- manifest: stable provider ID, version, description, owner, docs URL, license, and cost class.
- discover: list supported capabilities without exposing private data.
- connect: official OAuth/API key/owner-hosted setup; never accept raw passwords or MFA codes.
- health: verify authentication and provider availability with a harmless read-only call.
- capabilities: explicit scopes and read/write action matrix.
- execute: typed, validated actions with timeouts, retries, rate limits, idempotency keys, and bounded payloads.
- audit: append actor, action, resource, outcome, provider request ID, and evidence reference; redact secrets.
- disconnect and revoke: revoke credentials or disable adapter using supported provider flows.
- cost_status: current pricing/quota source, free tier limits, usage counters if available, and hard spend ceiling.
- status: discovered, owner_action_required, connected_unverified, connected_verified, limited, blocked, failed, or unsupported.
No adapter may grant itself scopes or invoke another adapter's credentials. Keep provider tokens in deployment secrets or a secret manager, never Git or workflow notes.

## Build order
1. Core integration registry and workflow journal: shared provider metadata, bot identities, permissions, append-only workflow events, secret redaction, health status, owner-only APIs.
2. Developer and infrastructure adapters: GitHub, Cloudflare. These enable repo maintenance and deployment workflows.
3. AI model adapters: OpenRouter and Open WebUI first, then official APIs for other providers if available. Implement model routing with quota/cost ceilings and provenance.
4. Files and knowledge adapters: Dropbox and Notion, then Gmail/Outlook with scoped OAuth.
5. Task and business operations adapters: Todoist, Metricool, official social APIs, and supported payment/accounting services.
6. Browser worker: continue native Playwright worker; integrate with existing durable queue, not a competing queue. Browser automation is a fallback for permitted UI-only actions, not a replacement for a documented API.

## Acceptance criteria for replacing a provider connector
1. Provider authentication is verified through its official flow.
2. Read-only health and representative data tests pass.
3. Required write operations pass in a sandbox/test environment, if applicable.
4. Scopes, rate limits, terms, data retention, and free-tier restrictions are documented.
5. Secrets are redacted and stored securely.
6. Audit events and failure recovery tests pass.
7. Spend guard enforces USD 0 unless explicitly approved.
8. The old connector remains available until owner-approved cutover.
9. CI passes and production behavior is verified before marking active.

## Next implementation milestone
Implement the shared registry and workflow journal in the existing GhostCorp FastAPI backend. Then build ghostcorp-github and ghostcorp-cloudflare as the first concrete provider adapters, followed by the model gateway. Do not claim operational status until the API, persistent storage, auth, tests, and deployment are verified.