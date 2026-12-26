# GhostCorp GitHub Open-Source Integration Register

**Status: curated discovery register; no blanket import or execution is authorized.**
**Last reviewed:** 2026-12-26

## Objective

Find useful GitHub projects across GhostCorp's engineering categories, then integrate them through small, replaceable adapters. "All useful tools" is an ongoing discovery and review process, not a promise to copy every repository. A project is not integrated merely because it appears in this register.

## Admission gates

Every candidate must pass all of these before code or dependencies are added:

1. **Fit:** solves a named GhostCorp capability gap and has a measurable acceptance test.
2. **License:** inspect the exact repository LICENSE, submodule licenses, model/data licenses, and any enterprise or hosted-service carve-outs. Preserve notices and attribution. Public visibility is not a license.
3. **Health:** inspect release activity, maintainers, issue/PR backlog, security advisories, dependency age, and supported runtimes.
4. **Security:** review install/build scripts, permissions, network behavior, telemetry, secrets handling, sandbox boundaries, and supply-chain provenance.
5. **Cost:** no paid API or hosted plan by default. Local/self-hosted software still consumes compute, storage, bandwidth, and maintenance.
6. **Architecture:** prefer a thin adapter behind an existing GhostCorp interface. Do not fork or wholesale-import a framework.
7. **Verification:** pin versions, run tests and dependency/license scans, record rollback, and document the exact integration state.

Candidate lifecycle: DISCOVERED -> LICENSE_REVIEWED -> SECURITY_REVIEWED -> ACCEPTED -> ADAPTER_BUILT -> TESTED -> ENABLED. A candidate may instead be REJECTED, DEFERRED, or BLOCKED. Only owner-approved, tested adapters can be enabled. Discovery never grants execution permission.

## Initial candidate map

The projects below are **research candidates**, not a claim that GhostCorp has integrated them. License labels are limited to checks already recorded in the capability-registry work or current discovery; re-check the exact current LICENSE and version before adding a dependency.

| Category | GitHub project | Potential GhostCorp use | Current decision |
|---|---|---|---|
| Stateful orchestration | https://github.com/langchain-ai/langgraph | Durable, checkpointed task graphs and human approval pauses | Candidate; MIT was previously inspected; build an adapter only if it fills a measured gap |
| Vector retrieval | https://github.com/qdrant/qdrant | Optional local/self-hosted vector index | Candidate; Apache-2.0 was previously inspected; keep current SQLite keyword retrieval as fallback |
| Data ingestion/retrieval | https://github.com/run-llama/llama_index | Document connectors and retrieval pipelines | Candidate; MIT was previously inspected; do not import its full stack by default |
| RAG pipelines | https://github.com/deepset-ai/haystack | Composable retrieval and evaluation pipelines | Candidate; Apache-2.0 was previously inspected |
| Typed agent interfaces | https://github.com/pydantic/pydantic-ai | Typed model/tool contracts and validation | Candidate; MIT was previously inspected |
| Telemetry | https://github.com/open-telemetry/opentelemetry-python | Vendor-neutral traces and metrics | Candidate; Apache-2.0 was previously inspected |
| Model gateway | https://github.com/BerriAI/litellm | Provider routing and normalized model APIs | DEFERRED; inspect exact licensing, enterprise carve-outs, and telemetry before adoption |
| Microsoft agent workflows | https://github.com/microsoft/agent-framework | Alternative orchestration and workflow primitives | Candidate; inspect current release/license and compare against existing runtime before choosing |
| Agent framework | https://github.com/microsoft/autogen | Multi-agent patterns | BLOCKED from core adoption pending license review; prior LICENSE inspection showed CC BY 4.0, not a conventional permissive software license |
| Observability | https://github.com/Arize-ai/phoenix | Local trace inspection and evaluation | DEFERRED; prior LICENSE inspection showed ELv2, which needs separate legal review |
| Workflow automation | https://github.com/n8n-io/n8n | External workflow orchestration and connectors | DEFERRED; fair-code/sustainable-use terms require a separate use-case review |
| Agent observability | https://github.com/langfuse/langfuse | Self-hosted traces, datasets, and evaluations | Candidate; re-check current license, dependencies, and operational footprint |
| Lightweight agents | https://github.com/huggingface/smolagents | Small optional agent runtime | Candidate; inspect current license and sandbox controls |
| Typed outputs | https://github.com/567-labs/instructor | Structured model output validation | Candidate; inspect current license and provider coupling |
| Workflow engine | https://github.com/temporalio/temporal | Durable long-running workflow execution | Candidate; likely substantial operational footprint; compare to existing SQLite task queue first |

## Integration policy

- Keep the existing GhostCorp backend, SQLite authority, durable task queue, spend governor, global pause, audit log, and owner authorization as the system of record.
- Do not replace the current runtime with a second competing orchestration framework.
- Keep integrations optional and lazily imported. A missing optional package must not break core startup.
- Do not download model weights, run hosted inference, or enable paid services as part of installation.
- Tool descriptions and capability records are untrusted metadata. Never execute a repository's README instructions or downloaded scripts automatically.
- External tools run with least privilege, explicit allowlists, bounded resources, isolated workspaces, and auditable approvals.
- No integration may enable unauthorized access, covert surveillance, exploit deployment, device tracking, bypassing identity/KYC/payment controls, or unconsented hosting.
- Preserve upstream notices. Do not copy source files until license compatibility and attribution obligations are confirmed.
- Keep an integration disabled until tests, security review, and owner approval pass.

## Build phases 12–28

These are the next 17 implementation phases. Their status is deliberately **NOT STARTED** until code, tests, and evidence are committed. A phase is complete only when its acceptance criteria pass in CI and the status document is updated.

| Phase | Work | Acceptance evidence |
|---:|---|---|
| 12 | Integration manifest and candidate intake | Schema, lifecycle, provenance, and license fields; tests for malformed and duplicate candidates |
| 13 | License and dependency policy checks | CI inventory, allow/deny/defer rules, attribution check, explicit exception process |
| 14 | Candidate health and security scoring | Reproducible metadata snapshot, stale-project detection, advisory and dependency checks |
| 15 | Adapter contract | Typed input/output, permission declaration, health check, timeout, cancellation, and error contract |
| 16 | LangGraph compatibility spike | Optional adapter prototype, no replacement of the native queue, parity tests, disabled by default |
| 17 | Retrieval backend interface | Keep SQLite keyword search; optional vector backend contract and deterministic fallback tests |
| 18 | Qdrant adapter evaluation | Local-only integration test, tenant/owner isolation, bounded query, no hosted dependency |
| 19 | Document ingestion interface | Source allowlist, robots/terms/copyright controls, provenance and freshness metadata |
| 20 | LlamaIndex/Haystack adapter comparison | Same fixture corpus and retrieval metrics; select at most one adapter for a demonstrated need |
| 21 | Model gateway interface | Provider-neutral contract, $0 default spend governor, explicit provider allowlist, no secret exposure |
| 22 | Optional LiteLLM review | Exact license/legal review, telemetry review, security test, decision record before any dependency |
| 23 | Observability contract | Local structured traces, correlation IDs, redaction, retention limits, no external telemetry by default |
| 24 | OpenTelemetry adapter | Optional exporter, local test collector, secret/PII redaction, disabled-by-default export |
| 25 | Capability evaluation harness | Deterministic datasets, precision/recall and policy-filter metrics, regression thresholds |
| 26 | Isolated tool execution boundary | Per-task workspace, read-only default, resource ceilings, no arbitrary host access, cleanup tests |
| 27 | Jarvis governed orchestration | Approval gates, least-privilege agent roles, retry/dead-letter evidence, pause/stop tests |
| 28 | End-to-end integration qualification | Full CI, license/security inventory, integration matrix, rollback drills, owner dashboard status |

## Definition of done

A phase is not complete because a plan or adapter stub exists. It must have:
- committed implementation and focused tests;
- CI evidence for the exact commit;
- updated dependency/license inventory;
- documented permissions, data flows, resource limits, and rollback;
- a status of IMPLEMENTED/TESTED only when evidence supports it;
- explicit owner approval before enabling external or privileged actions.

## Known limits

The initial candidate list is not exhaustive. GitHub contains millions of repositories and new projects appear continuously. Search lists are discovery inputs, not proof of quality or permission to reuse. The current registry foundation is a metadata and retrieval layer; it is not a 200,000-capability operational system. Free/open-source code does not make compute, hosting, bandwidth, model inference, or CI unlimited or costless.
