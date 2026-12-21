# AI Hive OpenRouter dispatch — implementation status

**Status: implemented in a feature branch; CI verification pending; not deployed or provider-verified.**

Branch: `ai-hive/openrouter-free-dispatch-2026-12-21`

## Delivered in this slice

- Added a server-side OpenRouter adapter using the documented OpenAI-compatible chat-completions endpoint.
- Added owner-authenticated `GET /api/v1/ai/hive/status` and `POST /api/v1/ai/hive/dispatch` routes.
- One request can fan out concurrently to up to four explicitly selected model IDs ending in `:free`.
- Every selected model receives the same public prompt. Results retain requested and returned model IDs, status, latency, and token usage when supplied.
- Dispatch metadata is written to the existing audit log with a correlation ID. Prompts and model output are not written to that audit log.
- Remote prompts are restricted to the `public` privacy class in this first slice. Restricted, financial, and internal content are blocked.
- Model tool calls are disabled. The adapter does not execute tools, fall back to paid models, or accept credentials in request payloads.
- The adapter is disabled by default and requires a private `OPENROUTER_API_KEY` deployment secret plus `GHOSTCORP_OPENROUTER_ENABLED=1`.
- Added mocked tests for free-only enforcement, parallel dispatch, error handling, privacy restrictions, and owner-only routing.

## What is not delivered

- No OpenRouter API key was created, retrieved, or configured by this code change.
- No live OpenRouter inference has been performed.
- No provider account is considered connected or verified.
- ChatHub, Poe, and TypingMind are not backend inference providers in this implementation. Their consumer websites are not automated or scraped.
- Durable shared rooms, agent-to-agent discussion rounds, cross-provider synthesis/reviewer, shared memory, provider catalog discovery, usage dashboard, and web/Android/Quest UI are not part of this first dispatch slice.
- No production deployment or 24/7 worker is established.

## Required next engineering stages

1. Verify CI and merge only after tests and security checks pass.
2. Add a persistent conversation/task record and bounded agent discussion/review workflow using existing storage and audit foundations.
3. Add model discovery and a curated free-model selector; never assume every discovered model is free or available.
4. Add a private GhostCorp AI Hive interface and connect Spectre after the API contract is stable.
5. Deploy to a persistent host only after the existing hosting and owner-auth prerequisites are met.
6. Run a real end-to-end provider test after the secret is configured privately; label the provider verified only then.

OpenRouter's API key is a bearer credential and must be stored only in the deployment secret manager. The provider's documented free-model limits and availability can change; this implementation intentionally does not promise unlimited free inference.
