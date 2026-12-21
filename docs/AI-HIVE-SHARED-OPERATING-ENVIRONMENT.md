# GhostCorp AI Hive: Shared Operating Environment

**Status:** target architecture and implementation requirements; not a claim that the complete system is implemented or deployed.
**Scope:** the common collaboration and operating layer for GhostCorp's website, backend, Jarvis, Spectre Android client, and Quest VR interface.
**Policy:** preserve the existing repository architecture, free-first operation, and $0 default external spend cap.

## Product decision

GhostCorp is the home environment for its AI workforce. It is not merely a multi-model comparison page and must not depend on users opening separate provider websites to coordinate work. People and authorized AI agents collaborate inside shared GhostCorp workspaces. The same underlying conversations, tasks, learning records, memory, artifacts, permissions, and audit events are available through each approved client.

The system is one operating environment with multiple interfaces:
- Web owner console and team workspaces.
- Jarvis orchestration and agent services.
- Spectre Android client for text, voice, notifications, and task control.
- Quest VR spaces for immersive presence, meetings, visualization, and approved controls.
- API and event interfaces for other authorized GhostCorp services.

## Core experience

A user sends one message to a room or selected agent group. GhostCorp creates a durable conversation event and a correlated task. The dispatcher delivers the approved message and context to each selected agent/provider. Each response is published back into the same visible timeline. Agents can reference and critique other published responses, ask questions, revise proposals, and contribute work products.

The collaboration loop is:
1. **Intake:** Jarvis records the user's request, intended outcome, constraints, privacy class, and acceptance criteria. If critical information is missing, it asks one focused question.
2. **Broadcast:** send the same approved task brief to the selected agents. Record delivery, provider/model, and failure states.
3. **Plan publication:** each agent returns a structured plan: objective, steps, dependencies, proposed tools, expected outputs, risks, and estimated resource use. Publish this plan to the shared room.
4. **Peer discussion:** agents can respond to published plans, identify conflicts, request evidence, and submit revisions. Use bounded rounds and a deadline to prevent endless debate.
5. **Decision:** Jarvis publishes the selected approach, unresolved disagreements, rationale summary, and approval requirements. It must not conceal material dissent.
6. **Task decomposition:** convert the approved approach into a dependency graph with named owners, isolated workspaces, deadlines, and acceptance tests.
7. **Execution:** agents perform only authorized actions through scoped tools and sandboxed workloads. Stream task state, safe progress summaries, artifacts, and logs to the room.
8. **Verification:** independent reviewer agents run tests, validate evidence, check security and policy, and report pass/fail with reproducible evidence.
9. **Delivery:** publish the consolidated result, changed files/commit references, tests, limitations, and any remaining owner actions.
10. **Memory update:** propose durable lessons, decisions, and facts for the relevant memory spaces; apply retention and access rules.

The user can address the whole room, a role, or one agent; inspect each agent's published plan and status; interrupt or cancel work; and approve or reject gated actions.

## System pillars

### 1. Shared conversation and collaboration
- Persistent rooms for projects, departments, education, operations, and private owner work.
- Human and agent identities with role labels and verified provenance.
- Broadcast-to-all, mention-one, mention-role, and direct-message semantics.
- Shared timeline with threaded replies, attachments, citations, artifacts, and decision records.
- Agent-to-agent replies are visible to authorized room members.
- Bounded discussion rounds, duplicate suppression, cancellation, and conflict escalation.
- Room membership and data scopes are enforced server-side, not by prompt instructions.
- Support text first; add streaming voice/audio sessions through supported provider capabilities and client hardware.

### 2. Agent identity and model routing
- Provider-neutral model gateway and registry.
- Specialist roles such as planner, researcher, educator, developer, reviewer, security analyst, business operator, memory curator, and accessibility assistant.
- Separate the agent profile (role, instructions, allowed tools, memory scopes) from the model/provider that runs it.
- Support remote providers and optional local inference through explicit capability adapters.
- Track discovered, configured, verified, disabled, rate-limited, and retired states.
- Never imply a subscription grants API access. Each provider needs a documented supported interface and required credentials/plan.
- Use deterministic mock adapters for development and tests before live inference is configured.

### 3. Task execution and workflow engine
- Durable task records, dependency graphs, leases, retries, cancellation, idempotency, and deadlines.
- Agent-specific isolated workspaces and artifact quarantine.
- Typed tool registry with schemas, allowlists, permission scopes, and per-tool limits.
- Sandboxed execution; no arbitrary host access from model-generated code.
- Structured action proposals with preconditions, expected effects, and rollback plans where possible.
- Separate drafting/research from external side effects.
- Stream lifecycle events: queued, assigned, planning, awaiting approval, running, blocked, reviewing, succeeded, failed, cancelled.
- Persist logs and artifacts with retention limits and provenance.

### 4. Education and simulation
- Learning rooms where users and agents can teach and learn together.
- Courses, lessons, explanations, quizzes, exercises, simulations, and progress records.
- Agents can propose curriculum and peer-review educational material.
- Knowledge entries include sources, author/agent, confidence, review date, and version.
- Clearly label generated explanations versus externally verified facts.
- Simulation environments use synthetic data by default and cannot trigger real-world side effects.
- Training feedback may improve approved agent instructions or retrieval material, but must not silently rewrite policy or grant permissions.

### 5. Shared memory and knowledge
Memory is a governed service, not an unbounded transcript dump. Separate:
- **Conversation history:** messages and attachments with room-level access.
- **Task memory:** briefs, plans, decisions, progress, artifacts, and verification results.
- **Project memory:** approved requirements, architecture decisions, constraints, and current status.
- **Knowledge base:** source-backed facts, lessons, documentation, and educational material.
- **Agent working memory:** scoped, task-limited context with expiry.
- **User preferences:** only relevant, explicitly permitted preferences with correction and deletion workflows.

Every durable memory item should carry source/provenance, owner, scope, classification, created/updated times, freshness or review policy, confidence where applicable, and retention/deletion rules. Use retrieval with access filtering before ranking. Support correction, supersession, export, and deletion. Do not train or fine-tune models on private conversations by default.

### 6. Business operations
- Connect existing GhostCorp customer, product, research, proposal, commerce, and accounting workflows through documented internal APIs.
- Agents may research, draft, analyze, prepare proposals, and stage changes within their role.
- Payments, refunds, payouts, financial account changes, contracts, identity verification, external communications, public publishing, and production deployments remain gated by applicable owner authorization and provider requirements.
- Never store payment credentials or wallet private keys in conversation memory or model prompts.
- Financial and business records require provenance, idempotency, audit history, and reconciliation.
- Revenue generation is a target, not a guaranteed outcome. Track verified transactions and costs before claiming revenue.

### 7. Presence, voice, and interfaces
- One backend identity and event model across web, Android/Spectre, and Quest VR.
- Responsive shared conversation UI with per-agent plans, status, outputs, and controls.
- Voice input/output where supported, with transcripts and clear indication of which agent is speaking.
- VR spaces are visual representations of real workspaces and permissions, not separate sources of truth.
- VR must expose the same task controls and approval gates as web/mobile.
- Offline clients may cache permitted data and queue drafts, but must not claim remote execution while disconnected.
- Do not promise background operation when a phone, browser, or hosted worker is stopped.

## Transparency and safety boundaries

- Show published plans, short explanations, evidence, tool/action proposals, task status, logs, decisions, and disagreements.
- Do not expose hidden chain-of-thought or private internal model reasoning. Ask agents for concise, auditable rationales and structured plans instead.
- Treat all model output, retrieved documents, attachments, and tool results as untrusted data.
- Never put provider secrets, wallet keys, passwords, or private tokens into prompts, logs, artifacts, or shared room messages.
- Enforce authorization in backend code for every read and action. A prompt saying "owner only" is not an access-control system.
- External data sharing is deny-by-default and must respect privacy classification and provider terms.
- Use rate limits, quotas, timeouts, concurrency caps, and a global pause switch.
- Preserve a default external spend cap of $0. Reject paid inference before network dispatch unless the owner explicitly changes the policy through an authenticated control.
- Human authorization remains required for identity checks, payments, legal commitments, high-impact account changes, and other provider-required consent.
- Provide room-level retention, export, and deletion controls.

## Suggested technical architecture

Build on existing GhostCorp foundations rather than replacing them:
1. **Conversation service:** rooms, memberships, messages, threads, attachments, and durable event IDs.
2. **Event bus/outbox:** reliable publication and delivery of message, task, approval, and progress events; retries and deduplication.
3. **Agent runtime:** agent profiles, provider/model selection, context assembly, bounded discussion, and structured outputs.
4. **Task orchestrator:** task DAGs, leases, workspaces, execution lifecycle, cancellation, and review.
5. **Memory/knowledge service:** scoped storage, retrieval, provenance, freshness, and retention.
6. **Learning service:** curricula, lessons, assessments, simulations, and verified learning records.
7. **Tool gateway:** authenticated typed tools, capability grants, policy checks, sandbox integration, and audit.
8. **Policy/governance service:** privacy classes, spend governor, approval gates, quotas, global pause, and owner identity.
9. **Client adapters:** website, Spectre Android, Quest VR, and supported voice interfaces.
10. **Observability:** correlated traces, audit events, health, provider status, queue depth, latency, costs, and evaluation results.

Use the repository's current durable jobs, audit log, spend governor, owner authentication, feature flags, and isolation work where suitable. Inspect current implementations before introducing duplicate services or schemas. Keep data migrations backward-compatible and incremental.

## Phased delivery order

### Phase 0 — inventory and design validation
- Inspect current routes, schemas, task/job store, audit, authentication, memory, AI catalog, spend governor, feature flags, and client integrations.
- Map each requirement to existing code, missing code, tests, and deployment prerequisites.
- Publish an implementation matrix; do not label planned work as implemented.

### Phase 1 — shared room foundation
- Add room, membership, message, thread, and event contracts.
- Add reliable event delivery/outbox and room authorization tests.
- Build a basic private owner room in the existing website.
- Use mock agents so the full flow can be tested at $0.

### Phase 2 — broadcast and visible agent discussion
- Dispatch one user message to selected mock/verified agents.
- Publish each response and structured plan into the shared timeline.
- Add bounded peer critique rounds, disagreement tracking, and synthesis.
- Test partial provider failure, cancellation, duplicate delivery, and context isolation.

### Phase 3 — task execution and review
- Convert approved plans into task DAGs.
- Connect existing job queue, isolated workspaces, artifact quarantine, and reviewer stages.
- Add progress events, logs, test evidence, and owner approval gates.
- Verify sandbox and authorization boundaries before enabling any external action.

### Phase 4 — memory and education
- Add scoped memory records and source-backed knowledge retrieval.
- Add lesson, quiz, simulation, and learning progress primitives.
- Add review, correction, expiry, export, and deletion behavior.
- Test that users and agents cannot retrieve data outside their scope.

### Phase 5 — provider adapters and voice
- Enable supported providers only after documented API eligibility, private credential configuration, and end-to-end tests.
- Preserve free-only routing and hard $0 blocking by default.
- Add voice interfaces using supported speech/model APIs; retain transcripts and clear speaker identity.
- Do not scrape consumer AI websites or automate private browser sessions as provider integrations.

### Phase 6 — Spectre and Quest integration
- Connect mobile and VR clients to the same authenticated APIs and event stream.
- Show rooms, agent presence, tasks, approvals, and artifacts consistently.
- Test Android lifecycle, reconnect, offline behavior, Quest performance, and accessibility.
- Do not claim 24/7 availability until a persistent hosted worker and deployment monitoring are verified.

### Phase 7 — business operations and scale
- Integrate approved existing business workflows one at a time.
- Load-test queueing, memory retrieval, concurrency, and retention.
- Add opt-in compute only with explicit contributor consent, isolation, quotas, and revocation.
- Scale agent count based on measured capacity and cost; logical agent identities do not imply thousands of concurrently running model instances.

## Acceptance criteria

- One user message can be broadcast to multiple selected agents and appears once in a durable shared room.
- Each selected agent's visible response and structured plan is available to other authorized agents in that room.
- Agents can critique one another's published work in bounded rounds.
- Jarvis produces a task graph from an approved plan and assigns scoped work.
- Progress, blockers, decisions, artifacts, and verification results appear in the same shared workspace.
- Education records and durable memory have provenance, scope, retention, and correction behavior.
- Web, Android, and VR clients use the same backend source of truth.
- Unauthorized room, memory, file, and tool access is denied server-side and covered by tests.
- Paid inference is blocked before dispatch under the default $0 policy.
- Provider failure, duplicate events, retries, and cancellation do not corrupt conversation or task state.
- No real provider is called in tests; mock adapters provide repeatable coverage.
- No capability is described as live until code, tests, deployment, and end-to-end verification support that claim.

## Current status

This document defines the target shared operating environment. It does not assert that shared agent rooms, broadcast discussion, peer critique, education services, unified memory, voice, or cross-client execution are already implemented. The repository README currently describes a manual AI catalog and no verified connected provider. Delivery must proceed in the phases above, with the implementation status updated from inspected code and test/deployment evidence.
