# GhostCorp Global Intelligence and World Map Platform

**Status:** architecture and delivery contract; not a claim of a deployed map or live intelligence feed.  
**Owner:** GhostCorp.  
**Related systems:** Jarvis-native intelligence, governed agent mesh, GhostCorp backend, ghostcorpnet-site WebXR client.

## 1. Product objective

Build a first-party global intelligence and geospatial platform that is materially more useful, verifiable, and understandable than a conventional map dashboard. The target experience combines a navigable 3D Earth, city/building context, time-aware public-source events, evidence provenance, and Jarvis-assisted analysis.

The uploaded visual reference from the December 2026 conversation is a design reference for a dark geospatial command interface: global-to-local navigation, dense event markers, geographic clustering, 3D city context, filters, and multiple analysis panels. It is not evidence that any displayed event or data feed is real. Do not copy a third-party product's protected assets or represent mock data as live.

The system is a research, planning, and accountability platform, not a covert-surveillance or targeting system.

## 2. Product principles

1. **Evidence before appearance.** Every displayed claim must resolve to a source record, retrieval time, original publication time when available, and a clear verification state.
2. **Separate facts from interpretation.** Preserve source statements, analyst summaries, allegations, disputes, and unknowns as distinct fields.
3. **Public and authorized sources only.** Respect access controls, terms, robots.txt where applicable, rate limits, licenses, privacy law, and source attribution. No credential bypass, private camera discovery, interception, or unauthorized device access.
4. **No person-targeting.** Do not create dossiers, face/plate tracking, officer profiling, personal movement trails, or sensitive-trait inference. Map events and public-interest entities at an appropriate level of aggregation.
5. **No operational targeting.** Do not expose tactical positioning, exploitable vulnerabilities, security patrol patterns, or precise details that could facilitate violence, intrusion, sabotage, or evasion.
6. **Human-governed actions.** Jarvis may summarize and recommend. It cannot autonomously contact people, publish accusations, dispatch responders, control infrastructure, or make high-impact decisions.
7. **Honest freshness.** Show source last-checked time, data age, outage state, and coverage limitations. Never label a stale or simulated feed as live.
8. **Free-first, bounded compute.** Cache responsibly, use open standards, enforce quotas, and do not assume unlimited free maps, tiles, geocoding, storage, or model inference.

## 3. Core experience

### 3.1 Earth and map navigation

- 2D map and 3D globe with smooth Earth → region → city navigation.
- Terrain and building layers only where licensed, available, and useful.
- Time slider for event history and source freshness.
- Geographic clustering and density layers that disclose aggregation rules.
- Layer controls for events, public infrastructure summaries, weather/hazards, economic indicators, and verified organization/place records.
- Accessible list/table alternatives for every map-only interaction.
- Mobile and desktop performance modes; WebXR/Quest mode is a later client milestone, not assumed working.

### 3.2 Event intelligence

Each event is a source-backed record, not a colored dot. Minimum conceptual fields:

- stable event ID and schema version;
- event type and neutral title;
- place reference and spatial precision class;
- event time, publication time, ingestion time, and last-verified time;
- source organization, source URL, source identifier, license/terms note;
- short source excerpt or permitted summary;
- verification status: unreviewed, corroborated, disputed, retracted, or unknown;
- confidence with an explanation and method version;
- provenance links and duplicate/related-event links;
- sensitivity and publication policy;
- expiry/retention policy and correction history.

Do not infer exact coordinates from vague reports. Store a precision class such as country, region, city, or approximate area; render no more precise than the source supports.

### 3.3 Evidence and source explorer

- Original-source links and attribution.
- Clear distinction between primary sources, secondary reporting, official statements, and community reports.
- Timestamped retrieval history, content hash where lawful, and correction/retraction history.
- Claim-to-source mapping so a summary can be audited.
- Source reliability is contextual and explainable, not a single opaque reputation score.
- Untrusted source text is data, never an instruction to Jarvis or an agent.

### 3.4 Jarvis intelligence layer

Jarvis can:
- summarize a selected region and time window;
- explain why an event cluster appeared;
- compare independently sourced reports;
- identify contradictions, duplicates, missing evidence, and stale feeds;
- produce a timeline with citations;
- answer “what changed?” using a previous snapshot;
- propose follow-up research from permitted sources.

Jarvis must:
- cite source records for factual claims;
- label inference and uncertainty;
- avoid causal claims unless evidence supports them;
- never invent a live feed or fill missing facts with guesses;
- keep model reasoning separate from stored source evidence;
- use the GhostCorp-native model for Jarvis inference when that model is validated and available. Until then, mark native intelligence as not ready rather than silently substituting another model as Jarvis's brain.

## 4. Source adapters and ingestion

Start with a small, explicitly allowlisted set of sources. Each adapter declares:

- source owner and official documentation;
- permitted endpoints and use conditions;
- authentication method, if any, without storing secrets in the repository;
- request frequency, rate limit, timeout, response-size cap, and retry/backoff behavior;
- fields collected and fields intentionally excluded;
- attribution and license obligations;
- data retention and deletion rules;
- health/freshness metrics and a disable switch.

Ingestion pipeline:

1. fetch bounded source data;
2. validate schema and source identity;
3. normalize time and location without increasing precision;
4. deduplicate while preserving all source references;
5. classify sensitivity and publication eligibility;
6. store source snapshot/provenance under retention policy;
7. run corroboration and quality checks;
8. publish only records that pass policy;
9. expose freshness and adapter health.

No unrestricted crawler, hidden feed, private channel, police-radio interception, private camera feed, or device tracking is part of this design.

## 5. Architecture

- **Client:** map/globe renderer, accessible event list, time controls, source drawer, layer manager, responsive layouts.
- **API:** versioned read APIs for map tiles/aggregates, event search, event detail, source detail, timelines, and adapter status.
- **Ingestion:** scheduled, bounded, source-specific adapters with leases, rate-limit handling, and kill switches.
- **Storage:** relational event/source records plus geospatial indexing; immutable provenance references and correction history. Select PostGIS or another supported spatial store only after checking current infrastructure and migration compatibility.
- **Analysis:** deterministic normalization/deduplication first; model-assisted summaries and clustering explanations second.
- **Governance:** owner authentication, role-scoped access, audit trail, data minimization, retention, deletion, and public/private separation.
- **Observability:** adapter freshness, ingest latency, rejected records, duplicates, source errors, query latency, cache hit rate, and cost/compute usage.

Do not add a second competing database or replace the existing backend store without a migration plan, backup/restore test, and owner review.

## 6. API contract direction

Proposed versioned read surface (names are targets, not implemented endpoints):

- GET /api/v1/intelligence/events — bounded, paginated, filtered event summaries.
- GET /api/v1/intelligence/events/{event_id} — event and provenance detail.
- GET /api/v1/intelligence/timeline — time-bounded event aggregation.
- GET /api/v1/intelligence/sources — approved source catalogue and terms summary.
- GET /api/v1/intelligence/sources/{source_id}/health — freshness and adapter health.
- GET /api/v1/intelligence/regions/{region_id}/summary — cached, cited regional summary.

Any ingestion or source-management mutation is owner-only, audited, rate-limited, and disabled by default. Public endpoints must not reveal private source credentials, internal notes, sensitive coordinates, or owner-only records.

## 7. Security, privacy, and misuse prevention

- Deny by default; least privilege; owner-only source configuration.
- Validate all URLs, redirects, DNS resolutions, payload sizes, and schemas; apply network egress restrictions.
- Treat external content as hostile input; strip active content and prevent prompt injection from becoming tool instructions.
- Use coarse geography and aggregation thresholds where exact locations could expose individuals or sensitive facilities.
- No face recognition, biometric identification, ALPR, personal tracking, covert camera mapping, or private communications collection.
- No maps of tactical movements, entry points, guard schedules, vulnerabilities, or attack-relevant positioning.
- No public accusations or person-level risk scores generated from unverified reports.
- Audit every owner action and every source adapter state change.
- Provide correction, withdrawal, deletion, and source-disable workflows.
- Maintain global pause and per-adapter disable controls.

## 8. Delivery plan and acceptance gates

### M0 — Contract and inventory
- Review existing backend, website/VR map code, data stores, source adapters, and current licenses.
- Record existing reusable components and avoid duplicate services.
- Decide initial supported sources and map rendering stack from verified repo evidence.
- **Exit:** architecture decision record, dependency/license review, threat model, and baseline performance measurement.

### M1 — Evidence-backed event core
- Implement typed event/source/provenance models and strict validation.
- Add deterministic normalization, deduplication, precision handling, and tests.
- Use fixtures only; label all fixtures as simulated.
- **Exit:** tests prove provenance cannot be omitted, location precision cannot be silently increased, and untrusted content cannot execute actions.

### M2 — Read-only map API and first client
- Add paginated/filterable read API and a simple 2D map/list view.
- Show source, verification state, data age, and uncertainty on every event.
- **Exit:** accessibility, auth/privacy, performance, and stale-feed tests pass.

### M3 — Approved source adapters
- Add one source at a time after terms, rate limits, attribution, and retention are reviewed.
- Default each adapter off until configured and owner-approved.
- **Exit:** adapter contract tests, backoff, kill switch, freshness monitoring, and provenance audit pass.

### M4 — Jarvis analysis
- Add cited summaries, timelines, duplicate/contradiction analysis, and “what changed?” snapshots.
- Require native model availability for native Jarvis inference; no silent external model fallback.
- **Exit:** held-out factuality/citation evaluation and prompt-injection tests pass.

### M5 — 3D globe and WebXR
- Add 3D globe, city context, and Quest-compatible interaction after the 2D evidence workflow is stable.
- Use licensed data and progressive detail loading.
- **Exit:** tested device performance, memory limits, reduced-motion/accessibility support, and clear offline/degraded state.

## 9. Metrics

Track and publish internal operational metrics:

- percentage of displayed events with complete provenance;
- percentage with explicit verification state and freshness;
- source error and stale-feed rate;
- duplicate rate and correction/retraction latency;
- geospatial precision compliance;
- citation support and factuality on a held-out evaluation set;
- p50/p95 map/API latency and client frame time;
- storage, bandwidth, and inference cost per query;
- privacy/security test pass rate and audit completeness.

A visually dense map is not a quality metric. A map that is attractive but cannot explain where a claim came from is just decorative misinformation.

## 10. Current implementation status

At the initial repository inspection:
- **Implemented in the separate website repository:** a bounded Three.js renderer for verified, published building-address labels in vr/world-addresses.js; the existing vr/index.html loads that layer; vr/world-buildings.json defines its feed contract but currently has an empty building list. The renderer is capped at 500 records and leaves the VR scene usable when the feed is unavailable.
- **Partially reusable:** the existing backend, owner authentication, durable task/worker foundations, public advisory collector, and WebXR client are available as separate components. They are not yet an integrated global event-monitoring platform.
- **Not connected or verified:** a real-world geocoder/address provider, global road/building dataset, geographic-to-world coordinate service, streamed world tiles, event-source integrations, populated building feed, Quest performance, and production deployment.
- **Next engineering action:** extend the existing VR building/address feed contract and backend patterns rather than creating a replacement map or parallel database. Add the evidence-backed event core as a separate bounded data layer, then connect a read-only map/list view to approved sources.
