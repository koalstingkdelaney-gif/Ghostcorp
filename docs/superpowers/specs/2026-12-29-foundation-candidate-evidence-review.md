# GhostCorp foundation candidate evidence review

**Date:** 2026-12-29  
**Status:** RESEARCH EVIDENCE — CANDIDATES ONLY  
**Related design:** [Comprehensive foundation design](2026-12-29-comprehensive-foundation-design.md)

This note records a narrow first-party-source check of four high-value candidates. It does not authorize dependency installation or adoption. Upstream branch metadata can change; re-check exact release tags and licenses before implementation.

## 1. LangGraph — candidate agent/workflow runtime

**Upstream:** https://github.com/langchain-ai/langgraph  
**Evidence inspected:** upstream libs/langgraph/pyproject.toml on the upstream default branch.

**Observed facts:**
- Package metadata reports LangGraph 1.3.6.
- Declares MIT license.
- Requires Python >=3.11, compatible with the GhostCorp backend's documented Python 3.11+ baseline.
- Depends on LangChain Core, checkpoint packages, SDK/prebuilt packages, xxhash, and Pydantic.
- Declares checkpoint integrations for SQLite and PostgreSQL in its test dependency group.

**GhostCorp fit:** A promising candidate for stateful, resumable agent subgraphs and human approval workflows. It must sit behind the existing task and policy contracts; it must not become a second owner identity, budget, or task ledger.

**Risks / gates:** Dependency footprint and transitive package surface; checkpoint storage and replay semantics need integration tests; confirm license for all selected transitive packages. Benchmark against the existing worker pipeline and Pydantic AI before adoption. Do not adopt both frameworks for overlapping responsibilities without evidence.

Source: https://github.com/langchain-ai/langgraph/blob/main/libs/langgraph/pyproject.toml

## 2. NVIDIA SkillSpector — candidate skill/tool intake scanner

**Upstream:** https://github.com/NVIDIA/SkillSpector  
**Evidence inspected:** upstream README, pyproject.toml, and development guide.

**Observed facts:**
- Package metadata reports version 2.14.0, Apache-2.0, Python >=3.12,<3.16, and alpha development status.
- The scanner combines static pattern/AST analysis with optional LLM semantic analysis and can emit JSON, Markdown, and SARIF.
- Its dependencies include LangGraph and several provider SDKs.
- Its development guide explains that LLM analysis uses the configured provider; static mode can avoid provider initialization.
- The project explicitly states it does not sandbox scanned skills. Static analysis is not proof of safety.

**GhostCorp fit:** Strong candidate as an optional scanner for imported agent skills, MCP tool packages, workflow packs, and contributor artifacts. Its SARIF/JSON output can feed GhostCorp's existing quarantine and owner-review ledger.

**Critical constraints:**
- The Python version floor differs from GhostCorp's Python 3.11-compatible application. Prefer a separately pinned scanner environment/container or CI job, not importing it into the backend process.
- Default or configured LLM analysis may transmit scanned content to a third-party model provider. Initial integration must use static-only mode unless a separate data-egress approval is configured.
- OSV dependency lookups send dependency coordinates to OSV.dev; include that network behavior in the review.
- A scan finding is evidence for review, not a malware-clean verdict or execution sandbox.
- Pin scanner release/commit and all dependencies; cap bundle size, nesting, CPU, memory, wall time, and output size. Fail closed when scanner execution is unavailable.

Sources:
- https://github.com/NVIDIA/SkillSpector
- https://github.com/NVIDIA/SkillSpector/blob/main/pyproject.toml
- https://github.com/NVIDIA/SkillSpector/blob/main/docs/DEVELOPMENT.md
- https://docs.nvidia.com/skills/scanning-agent-skills

## 3. OpenWOP — candidate workflow interoperability protocol

**Upstream:** https://github.com/openwop/openwop  
**Evidence inspected:** upstream README and LICENSE.

**Observed facts:**
- The repository describes OpenWOP as a wire-level protocol for durable, suspendable, replayable multi-agent workflows, with human approval, idempotency, identity, secrets, versioning, events, and conformance tests.
- The README says protocol v2 is normative and v1 has reached end of support.
- The README describes a conformance suite and signed certification bundle for host implementations.
- The project explicitly says it is seeking its first independent implementation.
- The repository LICENSE is Apache-2.0; the project README states the protocol specification is CC BY 4.0. These are distinct artifacts and must be tracked separately.

**GhostCorp fit:** Evaluate as a protocol boundary only. It may help GhostCorp interoperate with external workflow hosts without adopting their internal orchestration engines.

**Risks / gates:** The "first independent implementation" statement means broad interoperability should not be assumed. Verify v2 schemas, security invariants, conformance coverage, SDK behavior, and reference-host limitations. Build a small isolated adapter and run the official conformance suite before using it for real tasks. Do not replace the existing GhostCorp task ledger with OpenWOP.

Sources:
- https://github.com/openwop/openwop
- https://github.com/openwop/openwop/blob/main/LICENSE

## 4. OpenTelemetry GenAI semantic conventions — candidate observability schema

**Upstream:** https://github.com/open-telemetry/semantic-conventions-genai  
**Evidence inspected:** upstream docs/README.md.

**Observed facts:**
- The dedicated repository covers GenAI model, agent, evaluation, MCP, A2A, and provider-specific conventions.
- Its documentation explicitly labels the conventions as Development.
- The docs describe sensitive and potentially large prompt/input/output content and the risks of recording it in telemetry.

**GhostCorp fit:** Use OpenTelemetry as the general instrumentation foundation and evaluate these GenAI conventions for model, agent, and protocol spans.

**Critical constraints:**
- Pin the exact schema/release and instrumentation version.
- Add compatibility tests and an internal normalized telemetry schema so convention changes do not break dashboards.
- Do not capture raw prompts, customer content, credentials, or full tool payloads by default. Record minimized metadata and hashes/IDs where practical.
- Treat content capture as a separate, explicit opt-in with access and retention controls.

Sources:
- https://github.com/open-telemetry/semantic-conventions-genai
- https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/README.md

## 5. Updated candidate disposition

| Candidate | Disposition | Next proof required |
|---|---|---|
| LangGraph | Benchmark candidate | Minimal adapter against current worker, checkpoint/restart tests, dependency/license review |
| SkillSpector | Security intake candidate | Isolated static-only CI job, resource bounds, SARIF ingestion, false-positive fixture suite |
| OpenWOP | Protocol research candidate | v2 schema review, official conformance run, independent adapter interoperability |
| OpenTelemetry GenAI conventions | Telemetry schema candidate | Pinned schema, privacy-safe instrumentation, compatibility tests |

## 6. Immediate implementation order after design approval

1. Build no new runtime yet. First establish a single-agent end-to-end baseline in the existing backend.
2. Add minimal OpenTelemetry traces around existing task, policy, worker, tool, and artifact boundaries, with sensitive content disabled.
3. Add SkillSpector as a separate static-only CI scanner for quarantined skill/tool fixtures, not as an always-on runtime dependency.
4. Benchmark LangGraph against the current task execution path; adopt only if it improves a measured requirement.
5. Prototype OpenWOP interoperability only after the current task/event contracts are stable and the conformance suite can run in CI.

This sequence deliberately gives security and observability earlier priority than agent-count expansion or new orchestration engines.
