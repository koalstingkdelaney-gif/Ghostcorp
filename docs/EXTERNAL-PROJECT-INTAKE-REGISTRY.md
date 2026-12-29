# External Project Intake Registry

Last reviewed: 2026-12-29

This registry supplements [OPEN-SOURCE-CATALOGUE.md](OPEN-SOURCE-CATALOGUE.md), which already tracks infrastructure such as Qdrant, LangGraph, Temporal, LiteLLM, and other tools. This document adds a GitHub-first intake view with upstream maintainer/creator attribution, inspected license signals, project-specific fit, and integration status. A listing is an evaluation record, not an endorsement, dependency approval, deployment, or claim that the project is integrated. Keep upstream ownership and attribution visible.

## Intake rules

1. Preserve the canonical upstream repository, maintainer/creator identity, license, and source date.
2. Read the full license and any directory-level or third-party notices before copying, vendoring, modifying, or redistributing code.
3. Review maintenance activity, security posture, dependencies, architecture fit, resource requirements, and operational cost.
4. Prefer a narrow adapter or optional service boundary over importing a large framework into the core backend.
5. Pin versions/commits, record provenance, add tests, and maintain an upgrade/removal path.
6. Do not grant repository write access as a condition of using a project. Invite maintainers only through a separate, explicit collaboration process.
7. Do not describe a candidate as integrated until a tested implementation exists and its status is recorded.

## Candidate portfolio

| Priority | Project | Upstream creator / maintainer | License signal | Potential GhostCorp use | Intake status |
|---|---|---|---|---|---|
| High | [Qdrant](https://github.com/qdrant/qdrant) | Qdrant organization | Apache-2.0 in upstream LICENSE | Vector retrieval for agent knowledge, semantic search, and memory indexes. Evaluate as an optional retrieval backend; do not assume it replaces existing storage. | Evaluated candidate; not integrated |
| High | [Graphiti](https://github.com/getzep/graphiti) | Zep / getzep organization | Apache-2.0 in upstream LICENSE | Temporal knowledge graph with provenance and changing facts. Strong fit for event/entity history and agent context, subject to a small proof of concept. | Evaluated candidate; not integrated |
| High | [Langfuse](https://github.com/langfuse/langfuse) | Langfuse organization; now part of ClickHouse per upstream README | MIT for the core portions; enterprise directories and some components have separate licensing terms | Trace model calls, agent steps, prompts, evaluations, latency, and usage. Assess self-hosting footprint and exact directory license before reuse. | Evaluated candidate; not integrated |
| High | [Haystack](https://github.com/deepset-ai/haystack) | deepset organization | Apache-2.0 in upstream LICENSE | Modular retrieval pipelines and agent orchestration. Compare with the existing FastAPI architecture before adopting; likely start with a bounded pipeline experiment, not a rewrite. | Evaluated candidate; not integrated |
| Medium | [Browser Use](https://github.com/browser-use/browser-use) | Browser Use organization; upstream MIT notice credits Gregor Zunic | MIT in upstream LICENSE | Browser automation for approved research and business workflows. Requires strict domain allowlists, user-approval gates for consequential actions, isolated browser profiles, and secrets handling. | Evaluated candidate; not integrated |
| Review required | [Firecrawl](https://github.com/firecrawl/firecrawl) | Firecrawl organization | AGPL-3.0 in upstream LICENSE | Website ingestion and conversion to structured/clean content for research and knowledge ingestion. Network-service and distribution obligations need legal/license review before deployment or modification. | Evaluated candidate; not integrated |

## First integration sequence

1. **Qdrant proof of concept:** define a small retrieval interface and test tenant separation, metadata filters, backup/restore, and deletion behavior. Keep the current store as the system of record until measurements justify a change.
2. **Langfuse instrumentation spike:** trace a single non-sensitive development workflow first. Redact secrets and personal data; measure self-hosting resource requirements.
3. **Graphiti experiment:** model a small, synthetic event timeline with source provenance and temporal validity. Validate correction, contradiction, and deletion behavior before any real data is ingested.
4. **Haystack comparison:** benchmark one existing retrieval/agent task against the current implementation. Adopt only if it improves measurable quality or maintainability without duplicating the core.
5. **Browser Use sandbox prototype:** limit to a test site and read-only tasks initially. No account creation, purchases, messages, permission changes, or other consequential actions without explicit human approval.
6. **Firecrawl legal and technical review:** determine whether AGPL-3.0 is compatible with the intended GhostCorp deployment and distribution model before any implementation.

## Attribution and contributor relationship

- Keep the upstream repository link and upstream license notice with every accepted integration.
- Preserve copyright headers and required NOTICE files.
- Record the upstream project maintainers separately from GhostCorp's own contributors.
- Do not imply that an upstream maintainer endorses GhostCorp or has agreed to collaborate.
- Where useful, open a respectful upstream issue or propose a focused pull request; do not mass-message maintainers.
- A GitHub collaborator invitation is separate from an upstream contribution and must be accepted by the invitee.

## Verification boundary

This initial portfolio is based on repository metadata, README content, and the root LICENSE files inspected on the review date. It is a shortlist for deeper technical review. It does not establish current release compatibility, complete dependency security, production suitability, cost, or deployment status. Re-check upstream docs, release notes, security advisories, full license scope, and transitive dependencies before implementation.

## Status vocabulary

- **Discovered:** found through public repository search.
- **Evaluated candidate:** README, repository metadata, and root license inspected.
- **Approved for prototype:** architecture, license, and security review passed for a bounded test.
- **Integrated:** code and tests merged into GhostCorp.
- **Verified deployed:** deployment and runtime checks provide evidence.
- **Rejected / deferred:** reason and review date recorded.

