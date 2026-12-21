# Video-Derived GhostCorp Requirements

Date recorded: 2026-12-20

This document translates the four video references attached in the December 20-21 project conversation into implementation requirements for the existing GhostCorp repositories. These are requirements and acceptance criteria, not claims that the features are already implemented.

## Source themes observed

1. AI agent interface / orchestration: dark, high-contrast mobile interface; agent/tool selection; task execution status; live activity and feedback; guarded actions.
2. MCP and AI agent integration: connect agents to tools through MCP-style interfaces; discover available tools; expose tool capabilities and permissions; coordinate multiple agents.
3. Forward-deployed engineer: AI-assisted research, coding, technical diagnosis, integration, and deployment workflows; connect planning to actual repository changes and verification.
4. Game-development / game reverse-engineering: game mechanics, visual systems, game logic, and technical analysis. Apply this to GhostCorp's own projects and authorized test environments, not cheating, credential theft, anti-cheat evasion, or unauthorized modification of third-party games.

## Product requirements

### A. Spectre mobile command center
- Provide a coherent mobile-first command center for Jarvis and the AI Hive.
- Show agent identity/role, current task, queued/running/blocked/completed state, last activity, and evidence of completion.
- Provide a task detail view with plan, tool calls, artifacts, logs, tests, approvals, and rollback status.
- Surface failures and missing prerequisites instead of presenting simulated success.
- Keep owner-only operational controls behind authenticated owner sessions.

### B. Governed agent and MCP tool mesh
- Add a tool registry with provider, capability, input schema, permission scope, data sensitivity, rate limit, and availability state.
- Agents request tools through a policy-enforcing broker; do not give every agent unrestricted credentials.
- Require approval for outbound communications, purchases, payments, payouts, contract acceptance, publishing, destructive changes, and access to sensitive third-party systems.
- Record append-only audit events: requesting agent, task, tool, scope, approval decision, execution result, timestamps, and provenance.
- Support timeouts, bounded retries, idempotency, per-agent quotas, kill switch, global pause, and spend cap.
- MCP integration must use documented protocols and explicit user-authorized connections. Never scrape private data or bypass authentication, robots policies, terms, or rate limits.

### C. Forward-deployed engineering workflow
- Jarvis decomposes goals into reviewable tasks and assigns isolated workspaces to specialist agents.
- Research agent gathers source-backed context; implementation agent changes existing repositories; test agent runs checks; security agent reviews; release agent prepares a release report.
- Every code change links to a commit/PR, test output, and deployment evidence where available.
- Preserve the current backend, website/VR, and product-site repositories. Do not create replacement projects.
- Maintain clear states: planned, implemented, partially implemented, blocked, verified, and deployed.
- Keep a human approval gate for production deployment and other high-impact actions.

### D. Game development and authorized technical lab
- Add a GhostCorp-owned game development workspace for prototypes, mechanics, level logic, assets, and debugging.
- Support a local/offline simulator and sandboxed test builds before deployment to Quest or Android.
- Provide code analysis and modding tools only for user-owned projects, open-source projects whose licenses permit it, or explicitly authorized test environments.
- Do not build features for cheating in public multiplayer games, bypassing anti-cheat, stealing accounts, evading access controls, or modifying third-party services without authorization.

## Integration placement

- Backend (koalstingkdelaney-gif/Ghostcorp): policy engine, agent/task registry, tool broker, audit events, job queue, quotas, approval records, artifact metadata, health and readiness checks.
- Website/VR (koalstingkdelaney-gif/ghostcorpnet-site): owner Action Center, agent activity dashboard, tool connection management, approvals, artifact/test visibility, VR operations views.
- Android/Spectre: mobile command center, notifications, voice/chat entry points, task and approval views, safe local simulator controls.
- Jarvis/Hive: planner and specialist-agent coordination using the same governed backend APIs; no parallel untracked agent state.
- Meta Quest 3: immersive visualization and approved controls, while core jobs remain server-side and observable. Quest/browser sessions must not be represented as 24/7 compute.

## Ordered implementation and acceptance gates

1. Backend foundation: define agent, task, tool, approval, audit, and artifact schemas; enforce owner authentication and authorization on every owner endpoint.
2. Tool broker: implement capability allowlists, schema validation, secret isolation, per-tool policy, bounded retries, idempotency, quotas, and kill/pause controls.
3. Agent orchestration: implement task lifecycle and agent leases; isolate agent workspaces; persist checkpoints and outputs; recover safely after worker restart.
4. Action Center: show live persisted state from backend APIs; no hardcoded or fabricated agent activity.
5. Spectre: consume the same APIs; show offline/online and stale-data states honestly; add approval and audit views.
6. Engineering pipeline: connect repo inspection, branch/PR changes, automated tests, security review, and release evidence.
7. Game lab: build a clearly isolated, authorized project sandbox with simulator and Quest-compatible preview path.
8. Release verification: test authentication, access control, policy denials, audit completeness, worker restart, rate limits, secret redaction, mobile UI, and Quest compatibility.

## Non-goals and operating constraints

- These clips do not authorize unrestricted autonomy, spending, external outreach, contracts, payouts, private camera/device access, or access to third-party accounts.
- No claim of thousands of live agents, 24/7 execution, live MCP connections, or Quest compatibility until measured and verified.
- Free-first: no paid service or usage commitment without explicit approval. Keep the existing zero-dollar spend cap and paused agency posture during initial deployment.
- Do not place secrets in Git, documentation, chat, client apps, logs, or agent prompts.

## Current status

- Requirements captured from four video attachments.
- Implementation status: planned / not yet verified.
- Next engineering step: inspect existing agent, task, tool, audit, and Action Center code; map these requirements to existing modules; implement the smallest backend foundation first; add tests and update the project status report.
