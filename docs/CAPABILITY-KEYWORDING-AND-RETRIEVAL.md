# Capability keywording and retrieval standard

**Status: DESIGN / NOT IMPLEMENTED.** This defines how capability records should be indexed. It does not claim that keyword extraction, a search index, or automatic task retrieval is currently running.

## Purpose

Keywording must make a capability findable when a user describes the desired outcome in different words from the capability's canonical name. Keywords are metadata, not separate capabilities and not evidence that a workflow works.

## Required keyword fields

Every capability record should contain:

| Field | Type | Rule |
|---|---|---|
| `keywords` | string[] | 3–20 concise, meaningful terms; lowercase normalized form |
| `aliases` | string[] | Common alternate names and abbreviations, not invented synonyms |
| `task_intents` | string[] | Controlled action labels such as diagnose, design, implement, verify |
| `domain_terms` | string[] | Discipline-specific terminology grounded in the capability |
| `entities` | string[] | Relevant standards, formats, protocols, platforms, or technologies |
| `negative_terms` | string[] | Known misleading terms that should reduce or exclude a match |
| `language` | string[] | BCP 47 language tags for supported names and descriptions |
| `keyword_sources` | object[] | Term, source, source type, reviewer, and recorded timestamp |

Do not store credentials, personal data, private prompts, or confidential source text in keyword fields.

## Normalization

1. Unicode-normalize to NFKC and trim surrounding whitespace.
2. Case-fold for matching while preserving the display spelling separately.
3. Normalize repeated whitespace and punctuation separators.
4. Preserve meaningful technical punctuation in canonical tokens where it changes meaning, including `C++`, `C#`, `IPv6`, `OAuth 2.0`, and version identifiers.
5. Store both a canonical term and safe normalized search form.
6. Do not stem or singularize technical identifiers blindly.
7. Deduplicate case-insensitively within each field.
8. Enforce bounded lengths and counts at the API boundary.

## Keyword quality rules

- Prefer specific terms over broad filler such as "technology", "system", or "management".
- Include common abbreviations only when their meaning is clear in the record's domain.
- Include spelling variants and user-facing synonyms when they are genuinely used.
- Include adjacent concepts only when the capability actually supports them.
- Never add a term merely to attract unrelated searches.
- Keep source-backed terms separate from machine-suggested candidates.
- Suggested terms remain pending until reviewed.
- A keyword never changes permissions, lifecycle state, or execution eligibility.

## Search and ranking

A first implementation should use SQLite full-text search (FTS5) if the deployed SQLite build supports it, with a tested fallback to bounded literal matching. Semantic embeddings can be added later as a separate, optional ranking signal. Search must remain useful without a paid model or external API.

Suggested ranking order:

1. Exact capability ID or canonical name.
2. Exact alias or exact keyword.
3. Phrase match in name, summary, task intent, or domain terms.
4. Token match across the indexed fields.
5. Optional semantic similarity, only when a configured and approved embedding runtime is available.

Apply hard filters before ranking: authorization, lifecycle state, safety class, required tools, data permissions, freshness, and explicit user constraints. Do not let a high text score override a failed policy check.

Return a bounded result set with:
- capability ID and version;
- lifecycle status;
- matched fields and terms;
- short match explanation;
- required prerequisites;
- evidence and freshness indicators;
- policy exclusions where useful and safe to disclose.

## Query expansion

For each task, derive a small query set from:
- the user's original wording;
- a concise intent phrase;
- known domain terms;
- approved aliases and abbreviations from the registry.

Do not use unconstrained generative synonym expansion as authoritative metadata. A model may suggest query alternatives, but only registry-backed terms should be used to claim that a capability supports a term.

## Duplicate and ambiguity controls

- A synonym is an alias, not a new capability.
- A keyword is not a capability.
- Two records are duplicates when their outcomes, inputs, outputs, constraints, prerequisites, and evaluation criteria are materially equivalent.
- Similar names do not prove duplication.
- Different wording does not prove distinctness.
- Route ambiguous queries to a short clarification or return clearly labeled alternatives rather than silently selecting a risky workflow.
- Preserve merged IDs as redirects so old references remain resolvable.

## Safety and permissions

Keyword matching is discovery only. It must not invoke tools, access systems, start agents, or grant access. Every retrieved capability must pass the same authorization and safety checks as a direct request. Capabilities involving security testing, surveillance, physical systems, finance, identity, or third-party communications require explicit scope and the relevant approval gates.

## Acceptance tests for the future implementation

1. Case and whitespace variants resolve to the same canonical term.
2. Technical identifiers such as C++, C#, IPv6, and OAuth 2.0 remain searchable.
3. Duplicate aliases are rejected or normalized deterministically.
4. Unknown generated synonyms do not become approved aliases.
5. Exact-name matches rank above broad token matches.
6. Search pagination and query length are bounded.
7. Inactive, stale, blocked, or unauthorized capabilities are excluded by policy.
8. Keyword matches never alter capability lifecycle state or permissions.
9. Search results include matched terms and record versions.
10. Search remains operational when semantic/embedding services are unavailable.

## Implementation order

1. Extend the capability record schema with bounded keyword fields.
2. Add deterministic normalization and validation helpers with unit tests.
3. Add indexes and a bounded search endpoint behind existing owner authorization.
4. Import the existing planned catalogue without promoting its lifecycle status.
5. Add reviewed alias dictionaries by department.
6. Add optional semantic retrieval only after baseline search tests and policy filters pass.
7. Measure precision, recall, zero-result rate, stale-result rate, and unsafe-result exclusion rate against a reviewed query set.

**Current state:** bounded keyword and alias fields, normalization, literal term search, ranking, taxonomy filters, and a permission-filtered retrieval endpoint have been added on the implementation branch. The importer preserves the existing source IDs and keeps imported entries in PROPOSED. Semantic search, automatic Jarvis task-start integration, relevance evaluation against a reviewed benchmark set, and dashboard reporting remain unimplemented. See `docs/ai-intelligence/STATUS.md` for verification status.
