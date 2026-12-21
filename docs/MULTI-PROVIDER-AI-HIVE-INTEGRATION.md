# Multi-provider AI integration plan

**Status:** design and compatibility assessment; no provider is connected by this document.
**Goal:** add a provider-neutral AI command center to the existing GhostCorp backend and website, preserving current architecture and the $0 default spend cap.

## Executive decision

Use OpenRouter as the first remote inference adapter because it publishes a supported API and a free-model route. Build GhostCorp's own parallel-model orchestration, shared task context, agent roles, review stages, and audit trail around provider adapters.

Treat ChatHub and TypingMind as user-facing products and capability references, not backend dependencies. Do not automate their websites, scrape their sessions, reverse engineer private endpoints, or reuse subscription sessions. ChatHub's terms prohibit automated use and extraction except where expressly permitted. TypingMind is a BYOK browser workspace with local browser storage by default; its documented MCP support may be used by a person configuring a compatible client, but that is not a public TypingMind inference API.

Treat Poe as an optional provider adapter only where its current documented API and account plan permit it. Poe's published creator documentation says server/API/script bots and Canvas apps are being retired on January 10, 2027; new bots of those types can no longer be created. Do not build the core workforce on those retiring bot types. Recheck API access, subscription requirements, supported model IDs, and retirement scope before enabling it.

## Product capabilities to reproduce in GhostCorp

### ChatHub-inspired
- One prompt dispatched concurrently to multiple selected models.
- Independent response panels with per-model latency, provider, model ID, and status.
- File/context attachment only through supported provider capabilities and approved privacy classes.
- A synthesis step that compares responses and identifies disagreement.
- Conversation history, search, prompt templates, and export.
- Do not copy ChatHub's private UI, backend, account session, or undocumented endpoints.

### Poe-inspired
- A catalogue of specialist assistant profiles with stable instructions, allowed tools, and model preferences.
- Shared task context and reusable prompt profiles.
- Optional supported Poe API adapter for eligible models/bots, subject to current API terms and subscription/quota requirements.
- Do not depend on Poe server/API/script bots or Canvas apps scheduled for retirement in January 2027.

### OpenRouter-inspired
- A single adapter for multiple model families through its documented OpenAI-compatible API.
- Model discovery from the supported models endpoint; cache results with retrieval time and provider metadata.
- Free-model routing through the documented free route when available.
- Explicit model allowlists, provider fallback policy, timeout/retry limits, and attribution headers where appropriate.
- Record actual returned model/provider identifiers; never assume the requested model was the one that served the response.
- Free inference is rate-limited and availability can change. Never promise unlimited free use.

### TypingMind-inspired
- Multi-model presets and parallel responses.
- Reusable agents with model choice, scoped tools, knowledge sources, and instructions.
- Prompt library, project/workspace organization, file knowledge/RAG, and conversation memory with retention controls.
- MCP tool integration through GhostCorp's own authenticated gateway, not by trying to control the TypingMind website.
- Artifacts and structured outputs can be added as later UI capabilities.
- TypingMind's premium license is required for its own documented multi-model chat feature; it is not a free GhostCorp dependency.

## GhostCorp architecture

1. **Provider registry:** provider name, adapter type, endpoint class, supported modalities, model IDs, terms/retirement notes, configured state, and last health check. Never store secret values in registry responses.
2. **Secret boundary:** credentials only in deployment secret storage or private environment variables. Never accept API keys in ordinary chat, log them, return them, or commit them.
3. **Model gateway:** one internal typed interface for chat, streaming where supported, tool-call proposals, and capability discovery. Normalize errors without discarding provider provenance.
4. **Parallel dispatcher:** fan a task out to selected providers with bounded concurrency, per-provider timeouts, cancellation, and idempotent task records.
5. **Shared context:** pass the same approved task brief, relevant repository excerpts, and task ID to each model. Do not share all repository/customer data by default.
6. **Review stage:** a separate reviewer compares outputs against acceptance criteria, flags conflicts and unsupported claims, and requests human review where needed. A synthesis model must not silently erase disagreements.
7. **Agent/task system:** roles such as planner, researcher, coder, reviewer, security analyst, and documentation agent. Every agent has tool allowlists, privacy scope, resource quota, and revocation.
8. **Cost and rate governor:** retain the current $0 default cap; free routes only unless an owner explicitly changes the cap outside chat. Enforce daily/provider/model quotas and stop dispatch before any paid call.
9. **Audit and evaluation:** record task ID, provider, requested and actual model, timestamp, latency, status, estimated/actual usage if supplied, and result hash. Do not log secrets or unrestricted private prompts. Benchmark correctness, latency, and cost.
10. **Owner interface:** private AI Hive page on the existing GhostCorp site showing provider readiness, model selection, parallel run, output comparison, task queue, audit history, usage, and approval states.

## Privacy and authority

- Default to $0 external spend and deny-by-default provider access.
- Do not send financial, credential, restricted, or customer-confidential data to external models unless a reviewed policy and explicit provider configuration permit it.
- Keep local-only mode separate; it must never silently fall back to remote providers.
- Agents may research, draft, analyze, and prepare code. Spending, publishing, outbound communications, account changes, payout changes, and production deployment remain approval-gated.
- Treat model output as untrusted input. Validate tool calls against schemas and permissions.
- Do not claim a provider is connected until a real authenticated health check and an end-to-end inference test succeed.

## Phased implementation

### Phase 1 — provider-neutral foundation
- Inspect existing AI catalog, task queue, spend governor, auth, audit, and local model adapter.
- Add provider adapter interfaces and a mock adapter.
- Add provider/model registry states: discovered, configured, verified, disabled, rate-limited, retired.
- Add unit tests for timeouts, malformed responses, cancellation, concurrency limits, redaction, and $0 spend blocking.

### Phase 2 — OpenRouter
- Add server-side OpenRouter adapter behind a disabled feature flag.
- Discover model IDs and free-model availability without treating the catalogue as a guarantee.
- Add free-only policy and per-day request caps.
- Verify an end-to-end call only after an owner configures the secret in the deployment environment.

### Phase 3 — multi-model collaboration
- Add parallel dispatch, per-model response panels, task-level shared context, reviewer stage, disagreement report, and final synthesis.
- Persist results and provenance using existing durable task/audit infrastructure.
- Add regression tests with deterministic mock models.

### Phase 4 — Poe optional adapter
- Verify current API eligibility and terms. Do not build around retiring bot types.
- Implement only supported model calls after the owner configures a private key and confirms any required subscription/quota.
- Add a retirement kill switch and provider health checks.

### Phase 5 — GhostCorp AI Hive interface
- Add private owner-only model presets, specialist agents, prompt library, project context, usage dashboard, and MCP tool gateway.
- Preserve existing site/backend separation and use documented APIs.
- Add mobile-friendly layout for Android and a VR-friendly read-only/control surface after web controls are tested.

## Acceptance criteria

- A single GhostCorp task can be sent to at least two independently configured providers in parallel.
- Every result records the actual provider/model, latency, status, and task correlation ID.
- A reviewer identifies disagreement and missing evidence before synthesis.
- A disabled/unconfigured provider is clearly shown and never falsely reported as connected.
- Free-only mode rejects paid model requests before network dispatch.
- Rate limits and provider failures do not break the task queue.
- Secrets never appear in Git, API responses, logs, audit events, or model prompts.
- Restricted data is blocked from external inference by default.
- Tests pass with mocks without requiring provider credits.
- A real provider is labeled verified only after an authenticated end-to-end test.
- Documentation separates implemented, configured, tested, deployed, and verified-live status.

## Current verified baseline and blockers

The repository README and AI intelligence status document describe a manual model catalog, not a live connected inference fleet. The local Ollama adapter is optional, loopback-only, disabled by default, and not a cloud provider. No real external model provider is declared connected by the checked-in configuration. The current environment template has no provider API secrets, and the default spend cap is zero.

Therefore this plan does not claim that ChatHub, Poe, OpenRouter, or TypingMind are integrated or operational. Provider credentials, plan eligibility, deployment secret configuration, and end-to-end verification are still required. ChatHub and TypingMind do not expose a supported public backend inference API in the documentation reviewed for this plan; their user-facing features should be recreated using supported provider APIs rather than automated through their websites.
