# GhostCorp 200K Capability Registry — Foundation

**Status: DESIGN / NOT IMPLEMENTED.** This document defines the durable capability catalogue required to make specialist knowledge discoverable across tasks. It does not claim that 200,000 capabilities already exist, that the model has been retrained, or that any capability is executable.

## Objective

Build a versioned, evidence-backed registry with a target capacity of 200,000+ distinct capability records. The registry is the persistent source of truth; model context is a runtime consumer, not the storage layer. Each task should retrieve a small, relevant, permission-filtered subset rather than load the entire catalogue into a prompt.

## Non-goals

- Rewriting model weights or claiming to install skills into a hosted model.
- Counting generated synonyms, duplicated prompts, or unvalidated combinations as distinct skills.
- Granting agents permissions merely because a capability is catalogued.
- Treating a planned capability as implemented, tested, deployed, or live.
- Enabling covert surveillance, unauthorized access, exploit execution, unsafe physical control, or bypasses of identity/payment/consent requirements.

## Capability record

Every record must have a stable ID and the following fields:

| Field | Requirement |
|---|---|
| id | Stable unique identifier, e.g. `GC-AI-RETRIEVAL-000001` |
| name | Specific, action-oriented capability name |
| summary | One-paragraph description of the outcome |
| department | Top-level discipline |
| domain | Narrower subject area |
| task_types | Supported task intents |
| prerequisites | Required knowledge, tools, data, and environment |
| procedure | Versioned workflow or linked playbook |
| inputs / outputs | Typed contract and limits |
| permissions | Least-privilege scopes; default deny |
| safety_class | Risk category and required controls |
| evidence | Source URLs, documents, benchmarks, test results, provenance |
| validation | Test suite, expected result, last result, evaluator |
| status | Lifecycle state below |
| version | Semantic version of the capability definition |
| owner | Responsible maintainer or team |
| created_at / updated_at | UTC timestamps |
| review_due_at | Date for freshness review |
| related_capabilities | Explicit links to prerequisites and complements |

## Lifecycle states

- `PROPOSED`: candidate only; not approved for use.
- `DESIGNED`: contract, prerequisites, and controls reviewed.
- `IMPLEMENTED`: code or reproducible procedure exists.
- `TESTED`: named checks passed with stored evidence.
- `DEPLOYED`: available in a named environment.
- `LIVE`: current operational evidence exists.
- `DEPRECATED`: replaced or no longer recommended.
- `BLOCKED`: dependency, permission, safety, or infrastructure blocker recorded.

A state transition must be attributable and audited. `TESTED`, `DEPLOYED`, and `LIVE` require evidence; no automatic promotion based on a generated description.

## Taxonomy and scale strategy

Start with a controlled hierarchy:

1. Discipline (e.g. computing, physical sciences, life sciences, engineering, business).
2. Department (e.g. software engineering, materials, energy systems).
3. Domain (e.g. database reliability, polymer characterization).
4. Capability family (e.g. diagnose, design, implement, verify, maintain).
5. Specific capability (one measurable outcome with its own contract and evidence).

The existing `docs/EXPANSION-CATALOGUE.md` is a seed inventory of planned entries. It currently documents 1,230 planned catalogue items; those entries are not implementation evidence. Preserve their identifiers and history when migrating.

Do not reach 200,000 by blindly multiplying every domain by generic verbs. Expansion candidates must be materially distinct: different inputs, outputs, constraints, evaluation criteria, prerequisites, or failure modes. Deduplicate semantically and require human or policy-approved review before promotion.

Suggested staged targets:
- Stage A: normalize the existing 1,230 planned entries and add metadata.
- Stage B: expand to 10,000 distinct, reviewed definitions across priority departments.
- Stage C: expand to 50,000 with domain-specific procedures and test plans.
- Stage D: reach 200,000+ only as distinct, searchable records with provenance and lifecycle states.

These are targets, not completed counts or delivery promises.

## Retrieval on every task

1. Resolve the task intent and extract its constraints.
2. Search by department, domain, task type, and semantic similarity.
3. Filter by authorization, safety class, status, freshness, and available tools.
4. Retrieve the top relevant capabilities plus prerequisites and related procedures.
5. Assemble a compact task context with record IDs and evidence references.
6. Execute only permitted workflows; ask for approval where required.
7. Store outcomes, test evidence, errors, and newly discovered gaps.
8. Re-index changed records and preserve version history.

Never inject the whole catalogue into a prompt. Retrieval should be bounded, explainable, and auditable.

## Proposed storage and API contract

This is a proposed design, not a statement that these endpoints exist:

- `GET /api/capabilities`: filter and paginate records.
- `GET /api/capabilities/{id}`: fetch a versioned record.
- `POST /api/capabilities`: create a proposed record.
- `PATCH /api/capabilities/{id}`: update with optimistic version checking.
- `POST /api/capabilities/{id}/validate`: attach validation evidence.
- `POST /api/capabilities/{id}/transition`: request a lifecycle transition.
- `POST /api/capabilities/retrieve`: return a bounded task-relevant set with reasons and evidence.

All write routes require owner authorization, schema validation, audit events, rate and size limits, and idempotency where applicable. Search results must not grant execution permissions.

## Quality gates

A capability cannot be counted as validated unless:
- It has a unique, unambiguous outcome.
- Prerequisites and permissions are explicit.
- Inputs and outputs are defined.
- At least one reproducible test or expert review criterion exists.
- Evidence provenance and freshness are recorded.
- Failure modes and rollback/stop conditions are documented where applicable.
- It passes duplication and safety review.

Metrics to report separately:
- total records;
- distinct approved definitions;
- implemented;
- tested;
- deployed;
- live;
- stale or blocked;
- percentage with provenance;
- percentage with passing validation evidence.

## Immediate implementation sequence

1. Inspect existing AI catalogue and persistence models before adding a second registry.
2. Reuse the existing model/catalogue store where suitable; do not create competing sources of truth.
3. Add additive schema migration and owner-only CRUD/search APIs.
4. Add lifecycle transitions, audit history, pagination, filters, and bounded retrieval.
5. Add tests for authorization, malformed records, duplicate IDs, stale versions, status transitions, and retrieval filters.
6. Add a migration/import for the existing 1,230 planned entries without changing their status.
7. Add CI checks and update the status document with exact test evidence.
8. Only then begin systematic, reviewed expansion toward the 200,000+ target.

## Security and governance

- Default permissions are read-only and deny execution.
- No capability may access third-party systems, devices, data, or infrastructure without explicit authorization and scope.
- No agent may bypass provider terms, identity checks, KYC, payment approval, or human safety controls.
- Physical automation requires independent safety interlocks and qualified oversight.
- External contributor skills and artifacts are quarantined, scanned, provenance-tracked, and never executed automatically.
- Secret values are never stored in capability records or prompts.

## Current status

This document is the design foundation only. A first owner-only capability API, SQLite-backed records, keyword/alias search, version-checked updates, lifecycle transitions, audit history, a seed importer, and a bounded policy-filtered retrieval endpoint have been added on the implementation branch. The initial CI run reported 481 passed and one failed assertion in the seed-importer test; that expected string was corrected. Later retrieval changes have not yet been covered by a new CI run. Semantic search, Jarvis task-start integration, a dashboard, and production deployment remain unimplemented. The next implementation PR must inspect and reuse the current AI catalog architecture and demonstrate tests before changing status.
