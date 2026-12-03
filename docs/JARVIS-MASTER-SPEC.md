# Jarvis — Master System Specification

**Status:** canonical target specification; implementation must be tracked separately.
**Purpose:** define Jarvis as GhostCorp's first-party, model-independent AI operating system and governed autonomous workforce.

## 1. Product definition

Jarvis is not a chat wrapper. It is the orchestration, memory, execution, governance and operator interface for GhostCorp. It must coordinate the existing GhostCorp backend, website, VR environment, business workflows and future operating-system modules through stable, documented APIs. Build on the existing repositories; do not create duplicate replacement products.

Jarvis must be useful in stages: a reliable owner-controlled assistant first, then supervised tools, bounded autonomous workers, and finally a federated agent network. No stage may be represented as deployed until its code, tests, configuration and runtime evidence exist.

## 2. Owner goals and hard constraints

- Free-first operation. Default personal/paid-provider spend cap is USD $0 until revenue or explicit owner authorization.
- No assumed owner computer, dedicated server, physical hardware, paid API credits or always-on host. Existing hosted resources, GitHub, Wi-Fi-connected devices and Quest 3 are the starting constraints.
- Model-provider independence: support local/open-weight models and optional external providers behind interchangeable adapters. No silent cloud fallback in local-only mode.
- Private business operations are owner-only. Public games/community spaces must not expose business data, private agent controls, customer records, financial records or secrets.
- Third-party compute is opt-in only. Every host/contributor must explicitly consent, see resource limits and data handling, receive a revocable scoped identity, and be removable without disrupting GhostCorp's core.
- Do not bypass identity verification, account ownership, provider onboarding, payment authorization, contracts, rate limits or third-party consent.
- Never place credentials, private keys, tokens, customer personal data or payment-card data in Git.
- No agent may silently spend, contact customers, publish, sign terms, change payout details, move money or deploy production changes.
- Report planned, implemented, tested, configured, deployed and verified-live states distinctly. Never claim sentience, 24/7 uptime, revenue or external connections without evidence.

## 3. System architecture

### 3.1 Control plane
- Owner authentication and session management.
- Policy engine and capability registry.
- Mission planner, task scheduler and durable queue.
- Agent registry, roles, lifecycle and workload governance.
- Approval inbox, global pause/kill switch and audit journal.
- Health, readiness, resource and deployment status.

### 3.2 Intelligence plane
- Provider-neutral model gateway and model registry.
- Task-to-model routing by capability, privacy class, latency, quality and cost.
- Local inference adapter with explicit local-only enforcement.
- Optional remote-provider adapters, disabled unless configured and approved.
- Prompt/context construction, structured outputs, tool-call validation and independent result checks.
- Evaluation harness, regression sets and quality/cost telemetry.

### 3.3 Memory and knowledge plane
- Owner preferences and durable instructions.
- Business knowledge and operating records.
- Repository/code/architecture knowledge.
- Research sources with provenance, timestamps, licenses and confidence.
- Per-agent private working memory and shared, explicitly publishable knowledge.
- Persistent world state and event history.
- Searchable vector plus relational/document storage, with retention, export, deletion, backup and restore controls.
- Memory writes must be attributable, scoped, versioned and auditable. Secrets and sensitive customer/financial data must not be embedded in general-purpose model context.

### 3.4 Execution plane
- Typed tools with JSON schemas, input validation and output limits.
- Agent-specific isolated workspaces.
- Artifact quarantine, inspection, scanning and owner review.
- Sandboxed code execution with resource, filesystem and network restrictions.
- Durable jobs with leases, retries, idempotency and dead-letter handling.
- Signed workload manifests, per-agent quotas and revocation.
- Human approval gates for irreversible or high-impact operations.

### 3.5 Interfaces
- Private web command center on ghostcorpnet.com.
- Native immersive VR client for Quest 3, plus desktop/mobile fallback.
- Developer workbench, task console, agent roster, memory explorer, approvals, model fleet and operations dashboards.
- Voice interface as an optional client capability, not a privileged security boundary.
- Consistent APIs and identity across web, VR and future clients.

## 4. Agent workforce

Initial departments:
1. Executive/strategy
2. Research/intelligence
3. Engineering/QA
4. Security/privacy
5. Infrastructure/reliability
6. Product/design/creative
7. Sales/CRM
8. Marketing/content
9. Customer support/community
10. Commerce/operations
11. Finance/treasury
12. Legal/compliance operations
13. VR/world operations
14. Data/analytics
15. Learning/documentation

Every agent has a stable ID, declared role, owner, goals, permitted tools, data scope, model policy, memory namespace, resource quota, lifecycle state, audit identity and revocation path. Agents can collaborate through explicit task handoffs and scoped artifacts, not unrestricted shared access.

Agent lifecycle states include INITIALIZING, WORKING, SLEEPING, DREAMING, PAUSED and REVOKED. Dream/simulation outputs are untrusted proposals. They enter review and cannot self-approve production changes.

Large populations must use persistent agent profiles and a scheduler that time-slices a bounded number of model instances. Do not imply that millions of agents each run an independent model or that software agents are conscious.

## 5. Model strategy

- Start with one small, useful model that fits the available runtime; benchmark before adding models.
- Maintain a model catalogue with exact revision, license, source, hash, format, capabilities, context size, hardware requirements, download size and status.
- Distinguish discovered, approved, downloaded, loaded, tested and ready models.
- Verify hashes and licenses before use.
- Route private workloads only to approved local or explicitly authorized providers.
- Keep local-only mode network-isolated from inference providers.
- Use provider adapters so models can be replaced without rewriting agents or tools.
- Cache/download only within owner-approved storage and bandwidth policy.
- No promise of unlimited free model usage. Respect provider terms, quotas and attribution.

## 6. Security and governance

- Deny by default; least privilege; short-lived scoped credentials.
- Separate owner, agent, contributor, customer and public identities.
- Strong owner authentication; CSRF/origin protections for browser sessions.
- Secrets manager or private runtime environment only.
- Tenant/division and agent-level data isolation.
- Signed artifacts and workload manifests; content hashes and provenance.
- SSRF defenses, safe URL validation, dependency/license review and malware scanning.
- Sandboxed execution with no default secrets, host filesystem or outbound network.
- Approval gates for spend, publication, outreach, legal acceptance, payout changes, financial movement and production deployment.
- Append-only audit events, tamper-evident records where feasible, and emergency global pause.
- Contributor compute: explicit enrollment, transparent CPU/GPU/storage/network/time caps, no access to private business data, revocation and safe uninstall.

## 7. GhostCorp business and treasury capabilities

Jarvis may research, draft, analyze, reconcile and prepare business actions. External side effects remain governed:
- Customer payments may use supported fiat methods and optional crypto rails without requiring customers to own crypto wallets.
- Any fiat-to-crypto conversion, treasury allocation, custody, exchange, refunds and owner USD distributions require compliant, provider-supported integrations and owner-approved configuration.
- Owner identity cannot be bypassed where law or provider rules require verification.
- The ledger must distinguish simulations, pending events, provider-confirmed events and settled funds.
- No private keys or custody secrets in model prompts or repository files.
- Marketing, calls, SMS and email remain disabled until consent, compliance, provider configuration and explicit activation are verified.

## 8. VR and virtual operating environment

The virtual world is a first-class client and owner-facing control plane, not the only server. It includes the futuristic corporate headquarters, spaceship departments, connected business city, development/research sandbox, dream realm and isolated public social/game spaces.

- Persistent world/agent state lives in a durable backend or explicitly scoped local store.
- VR is a native WebXR/Quest experience with desktop/mobile fallbacks.
- Owner-only business zones require verified owner sessions and server-side authorization; hiding a portal is not security.
- Public spaces are isolated from private business systems.
- Quest performance, controller support, local model capability and headset compatibility must be tested on actual hardware.
- A browser tab on a headset cannot be represented as a reliable 24/7 public server. Always-on customer services require a separately approved persistent host.

## 8A. Earth digital twin — persistent evolving real-world planet

The GhostCorp VR universe must include a geographically faithful, persistent digital twin of Earth. This is a core world system, not a separate map product or a decorative globe. It must integrate with the existing Three.js/WebXR experience and Jarvis services rather than creating a disconnected replacement.

### Geographic foundation
- Represent the whole globe using geospatial coordinates and a consistent geodetic reference system.
- Stream terrain, bathymetry, coastlines, land cover, satellite/aerial imagery, roads, place names, building footprints and available 3D building geometry as independently versioned layers.
- Use level-of-detail, spatial tiling, caching and progressive loading so Quest 3 and mobile clients render only nearby detail while retaining planetary scale.
- Preserve a clear distinction between measured geometry, mapped geometry, inferred geometry and procedural visual fill. Never label estimated or generated detail as an exact real-world replica.
- Support globe-scale navigation down to street-level exploration where source data and device performance permit.

### Data source and provenance framework
- Evaluate CesiumJS/3D Tiles and compatible terrain/imagery providers for global streaming; verify pricing, quotas, attribution and commercial-use terms before production use.
- Evaluate OpenStreetMap for roads, places and building footprints, with required ODbL attribution and share-alike obligations assessed for derived databases.
- Evaluate NASA GIBS/Earthdata, USGS, NOAA, Copernicus/Sentinel and other authoritative public datasets for imagery, weather, hazards, land cover, oceans and environmental observations.
- Each ingested dataset must record provider, license, attribution, coverage, resolution, observation time, publication time, update cadence, processing version, confidence and expiration/staleness.
- Respect API quotas, provider terms, privacy rules, takedown requests and data residency requirements. No scraping or access-control circumvention.

### Evolving-world update engine
- Run scheduled and event-driven ingestion jobs with bounded retries, idempotency, checksums, schema validation and quarantine for malformed or suspicious data.
- Publish changes as versioned geospatial tiles and time-stamped events; retain historical snapshots and provenance so the world can be replayed and compared across dates.
- Update fast-changing layers (weather, selected hazards and satellite observations) at the cadence of their actual source products; update slower layers (buildings, roads, land cover and elevation) when verified source revisions arrive.
- Provide temporal controls: current available observations, historical playback, before/after comparison and clearly labeled forecast/simulation layers.
- Show data freshness and uncertainty in the UI. Never claim live or real-time updates when source feeds are delayed or unavailable.
- Preserve stable object identifiers where source systems provide them; reconcile edits, removals and conflicting sources through explicit versioning rather than destructive overwrites.

### Simulation and realism
- Add physically plausible day/night, sun position, seasons, cloud/weather visualization, water and environmental simulations as separate layers.
- Distinguish observed conditions, official forecasts, historical reconstructions and Jarvis-generated hypothetical simulations.
- Ecosystem, vegetation, erosion, flood, fire and urban-growth simulations must expose model assumptions and uncertainty and must not overwrite observed Earth data.
- No simulated people, traffic, wildlife or events may be presented as verified live observations.

### Privacy, safety and access
- Reproduce public geography and appropriately licensed public-facing structures; do not infer or expose private interiors, household routines, personal identities or sensitive facility details.
- Owner-only GhostCorp facilities and business overlays must be separate, encrypted, access-controlled layers and must never be embedded in public Earth tiles.
- Public visitors may explore approved public layers and spaces but cannot discover or enter private business locations, data, agent controls or treasury systems.
- Respect sensitive-site generalization, provider restrictions, local laws and privacy requests.

### Quest 3 and performance
- Treat the headset as a streaming client, not the authoritative database or 24/7 server.
- Use spatial streaming, frustum/visibility culling, adaptive resolution, occlusion, asset caching and graceful fallback to lower detail.
- Keep a mobile/desktop map mode for administration and data inspection.
- Verify WebXR performance and controller/navigation behavior on the actual Quest 3; do not claim headset compatibility based solely on desktop tests.

### Earth digital twin delivery milestones
1. Globe foundation: coordinate system, globe navigation, terrain/imagery source adapter, attribution and provenance.
2. Local high-detail pilot: a bounded test region with roads, buildings and terrain; validate source accuracy and Quest performance.
3. Global coverage: progressive world-scale terrain, imagery, labels, roads and available building footprints/3D structures.
4. Living layers: weather, day/night, satellite observations, environmental and hazard layers with explicit timestamps.
5. Temporal Earth: historical snapshots, change detection, playback and comparison.
6. Simulation layer: separately labeled climate/ecosystem/urban scenarios with uncertainty.
7. Persistent integration: Jarvis world services, agent activities, owner-only GhostCorp overlays, public-space boundaries and operational monitoring.

Definition of done for each layer: source and license approved, geographic accuracy assessed, freshness displayed, update pipeline tested, performance budget met on target devices, privacy boundaries tested, and rollback to a previous dataset version demonstrated.

## 9. Revenue and growth

Build a lawful idea-to-product pipeline: research real customer problems, score opportunities, create requirements, prototype, test, review licenses, prepare pricing and launch only after owner approval. Measure actual conversion, costs, retention, support burden and net revenue. Reinvestment is limited by realized available funds and explicit treasury policy. Do not promise passive income or guaranteed profit.

## 10. Existing foundation to reuse

The backend repository already contains foundations documented in README and docs/STATUS.md: FastAPI service, SQLite persistence/audit, $0 spend governor, durable agent queue, division/machine-agent registry, local model gateway adapter, agent-world profiles/lifecycle, workspaces, workload governance, artifact quarantine, simulated ledger, customer/product workflows and tests. The website repository contains a Three.js/WebXR environment and developer workbench. These are foundations, not proof that a complete Jarvis runtime is deployed.

Before implementation, inspect current main branches, latest CI, open pull requests and current status documents in both repositories. Preserve working architecture and migrate only through tested, reviewable changes.

## 11. Delivery roadmap

### Phase 0 — Inventory and safety baseline
- Reconcile current backend and website code, docs, tests, CI, deployments and blockers.
- Produce one canonical capability registry with status and evidence.
- Threat-model owner, agent, contributor, public and customer boundaries.
- Confirm no secrets or unsafe defaults are introduced.

### Phase 1 — Jarvis kernel
- Create a clean internal package for policy, typed tool registry, planner, task state machine, model router, memory interfaces and audit events.
- Define stable API contracts and schemas.
- Connect the kernel to the existing durable queue and lifecycle registry.
- Add deterministic unit/integration tests and replayable task traces.

### Phase 2 — Useful owner assistant
- Owner-authenticated chat/command interface.
- Project/repository context retrieval with citations/provenance.
- Read-only research and diagnostics tools.
- Draft-only code changes, reports and task plans.
- User-visible task status, pause and cancellation.

### Phase 3 — Supervised engineering agent
- Isolated workspaces and artifact quarantine.
- Sandboxed tests/builds with bounded resources.
- Branch-based changes and pull requests; no automatic production merge.
- CI verification and rollback evidence.

### Phase 4 — Governed multi-agent workforce
- Department agents, scoped memories, task handoffs and scheduler.
- Quotas, lease recovery, retries, dead letters and evaluation.
- Owner approval queue and auditable external-action adapters.

### Phase 5 — Model independence and local runtime
- Model catalogue, local inference proof and provider adapters.
- Quest/desktop capability detection, model cache and actual inference test.
- Explicit network/privacy modes and model failover rules.

### Phase 6 — GhostCorp OS, VR and Earth digital twin
- Shared identity and APIs.
- Private command center, agent roster, approvals and operational dashboards.
- Integrate the Earth digital twin as the persistent geographic foundation of the existing VR universe.
- Deliver globe foundation, then a measured local high-detail pilot, then progressive global layers and versioned updates.
- Add weather/environment observations, temporal history and clearly separated simulations.
- Persistent world state and native VR controls.
- Quest hardware tests and graceful degraded modes.

### Phase 7 — Business operations and federated compute
- Customer, commerce, finance and treasury adapters under provider/legal gates.
- Opt-in contributor portal and signed, isolated node workloads.
- External nodes limited to non-sensitive jobs; no private business data or secrets.
- Measured availability, cost and resilience before scaling.

### Phase 8 — Continuous improvement
- Research/licensing intake, benchmark suite, release pipeline, backups, restore drills, incident response and capability catalogue expansion.
- Each new idea must integrate into the existing platform where appropriate, not spawn a disconnected duplicate.

## 12. Definition of done

A capability is not complete until:
1. Requirements and threat model are documented.
2. Code is integrated into the existing architecture.
3. Unit, integration and security tests are added and run.
4. CI evidence is recorded.
5. Permissions, audit events, limits and failure behavior are tested.
6. Documentation and status are updated.
7. Deployment is verified separately from code completion.
8. Owner-facing behavior is observable and reversible.

## 13. First engineering milestone

Deliver the Jarvis kernel as a small, testable internal package integrated with the existing FastAPI backend and durable queue. The first vertical slice must accept an owner-authenticated mission, validate policy and tool permissions, create a durable task, route to a configured model adapter (or return a truthful unavailable state), record an audit trail, and expose task status/cancellation. Default to read-only tools and $0 spend. No external side effects in this milestone.


## 8B. Public observation, facility overlays and country capability intelligence

These capabilities are integrated layers of the Earth digital twin and existing GhostCorp VR client. They must not become a private-camera surveillance network, a targeting database or a source of operational military intelligence.

### Public camera directory
- Provide a searchable, globally extensible directory of public, lawfully accessible camera feeds: municipal traffic cameras, public webcams, weather cameras, environmental monitoring and other feeds intentionally published for public viewing.
- Use official APIs, documented embed endpoints or provider-approved links. Do not bypass authentication, paywalls, rate limits, access controls, geoblocks or technical restrictions; do not discover or expose unsecured private CCTV.
- Store source owner, original URL, geographic precision, permitted use, license/terms, live-versus-delayed status, last successful check, update cadence and attribution.
- Respect takedown requests, retention rules, privacy law and provider terms. Do not record, archive or redistribute footage unless the source explicitly permits it.
- Mark feeds unavailable or stale when checks fail. Never label a feed live without a current verified signal. Where a feed could expose private residences or identifiable people, omit it or use a privacy-preserving official view.
- Camera pins appear only at useful zoom levels and must not reveal sensitive camera positions or coverage angles.

### Subtle global facility and property styling
- At planetary and regional zoom, keep outlines hidden or extremely faint to avoid clutter. Increase visibility progressively at neighborhood and property zoom levels.
- Use a restrained green outline for ordinary mapped civilian buildings, public-facing community facilities and ordinary urban areas; use a restrained red outline for publicly documented government facilities. Include a legend and accessible non-color labels so meaning is not color-only.
- Classify from reliable public records and licensed geospatial datasets. Every feature stores source, classification rationale, last-verified date and confidence. Uncertain classifications remain uncolored or explicitly marked unknown.
- Do not infer ownership, occupancy, household identity, private activity or sensitive function from imagery. Do not expose private interiors or household routines.
- Sensitive military, intelligence, nuclear, emergency-response and critical-infrastructure sites require safety review and source-policy review. Do not publish precise security perimeters, entrances, guard positions, camera coverage, access routes, vulnerabilities or other details that could facilitate intrusion or attack. Where appropriate, generalize or suppress the location at property zoom.
- Publicly accessible government offices may be represented as ordinary public-facing facilities; a government label must not imply that a location is a military target or reveal non-public operations.

### Country-level defense and military capability research
- Maintain country profiles based on attributable, lawfully accessible sources: official defense budgets and white papers, parliamentary records, procurement announcements, manufacturer releases, reputable journalism, academic research, arms-transfer records and established research institutes.
- Cover strategic, non-operational categories such as land, air, naval, cyber policy at a high level, space capabilities, logistics, industrial capacity, personnel estimates where publicly reported, broad equipment classes, modernization programs and defense expenditure.
- For equipment and weapons programs, report only public, strategic-level facts: broad category, public designation where appropriate, country, program status (announced, funded, ordered, delivered, retired or uncertain), public reporting date and source confidence. Do not provide site-specific inventories, real-time readiness, deployment locations, targeting data, operational schedules, exploitable weaknesses, or tactical instructions.
- Separate confirmed facts, official claims, independent estimates, allegations and analysis. Whistleblower reporting may be considered only when lawfully published by a credible source and independently corroborated; do not ingest stolen private datasets, classified material, credentials or unlawfully obtained operational documents. Do not reproduce sensitive details merely because they have leaked.
- Every claim must retain citations, publication date, source type, confidence, competing accounts and an explicit unknown/withheld state. Absence of public evidence must never be represented as proof that a capability does not exist.
- Any country comparison must be a transparent, multidimensional assessment rather than a simplistic absolute ranking. Publish the methodology, weighting, data gaps, uncertainty ranges and sensitivity analysis. Keep economic capacity, defense spending, industrial base, personnel, broad force structure, technology, logistics and sustainment as separate dimensions; do not equate spending or equipment counts with combat effectiveness.
- Show historical snapshots and trend changes, not unsupported claims of current battlefield strength. Refresh only when source data changes and display each dataset's as-of date.
- Require editorial review for high-impact claims, corrections workflow, source archive and audit trail. Commercial use of third-party datasets requires license review; for example, SIPRI states that commercial use of its arms-transfer data requires authorization.

### Safety and governance gates
- Treat this system as public-interest research and geographic context, not an operational command-and-control or targeting tool.
- No facial recognition, person tracking, home-occupant identification, private camera access, security bypass, target recommendations or automated military decision support.
- Public and private GhostCorp layers remain segregated. Agent access to research data is read-only by default; publication and external distribution require policy checks and owner approval.
- Test zoom-dependent styling, classification accuracy, stale-source handling, privacy suppression, attribution, access control and removal workflows before release.


## 8C. Satellite observation and Earth-from-orbit VR mode

Satellite observation is a first-class view mode inside the existing Earth digital twin and Quest 3 experience. It must reuse the same geospatial layers, identity controls, provenance framework and streaming architecture rather than creating a separate satellite application.

### Owner experience
- Provide an immersive Earth-from-orbit mode with smooth transitions between planetary, orbital-observation, regional and street-level views.
- Let the owner select available satellite-derived imagery and data layers by provider, sensor/product, region, observation date, resolution and update status.
- Support side-by-side or time-slider comparison of available historical observations, including cloud/coverage indicators and acquisition timestamps.
- Where reliable public metadata permits, show contextual information about the selected Earth-observation mission and sensor. Distinguish a satellite's published mission/orbit information from a live camera feed.
- Provide a clear visual indication when imagery is a recent observation, an older archive image, a composite/mosaic, a forecast, or a simulation. Never present a processed composite as a live continuous view.
- Keep controls usable with Quest controllers and hand interaction, with equivalent mobile/desktop controls and graceful lower-resolution fallbacks.

### Data and access
- Prioritize public, documented Earth-observation sources and services, including NASA GIBS/Earthdata, USGS Landsat, Copernicus Sentinel data services, NOAA satellite products and other sources whose access and reuse terms have been reviewed.
- Use provider-approved APIs, tiles, catalogs and download services. Record license, attribution, spatial coverage, sensor/product, resolution, acquisition time, publication time, processing level, cloud cover where supplied, latency, update cadence and confidence.
- Treat "near real time" as provider-defined and display the actual product latency. Many satellite products are snapshots or processed passes, not continuous video.
- Do not imply access to restricted commercial, military, intelligence or government downlinks. Do not bypass credentials, subscriptions, encryption, geoblocks, quotas or provider controls.
- Do not publish sensitive satellite tasking, collection plans, target monitoring, precise operational schedules or other non-public mission information. Any public orbital visualization must be limited to safe, already-public mission context and reviewed before release.
- Cache and stream only within provider terms and approved storage/bandwidth limits. Preserve source attribution and provide a source link where allowed.

### Technical and safety requirements
- Implement a provider-neutral satellite catalog and imagery adapter that feeds versioned geospatial tiles into the Earth digital twin.
- Use progressive texture loading, spatial tiling, level-of-detail, caching and adaptive resolution to meet Quest 3 and mobile performance budgets.
- Store observation metadata separately from rendered textures so the UI can expose provenance and stale-data warnings.
- Keep satellite imagery separate from public camera feeds, aerial imagery, modeled terrain and simulated views; label each source type explicitly.
- Apply privacy and sensitive-site rules from the Earth digital twin. Do not use satellite imagery to identify people, infer private household routines, or produce targeting, intrusion or vulnerability guidance.
- Tests must cover provider outages, delayed imagery, cloud-obscured scenes, mismatched timestamps, attribution, quota handling, stale-cache indicators, privacy filtering and low-bandwidth headset behavior.

### Delivery milestone
Add satellite catalog and one approved public imagery provider to the Earth digital twin's globe foundation; demonstrate a sourced, timestamped satellite layer in the existing Quest 3-compatible VR client before expanding to additional providers or claiming live satellite access.


### Government facility public-information profiles

- Selecting a government facility in the Earth digital twin opens a structured public-information profile, not an operational dossier.
- Profile fields may include official facility name, publicly documented agency/department, broad public purpose or statutory mission, publicly described services, official public contact or visitor information where appropriate, and the public source URLs supporting each field.
- Summarize activities only from official public releases, published reports, public procurement/program records, legislative documents and reputable independently corroborated reporting. Distinguish an agency-wide mission from activities confirmed at that specific site; never infer that an agency-wide program is conducted at every facility.
- Each fact carries source publisher, publication date, retrieval/verification date, confidence, and status labels such as official statement, independently corroborated reporting, disputed claim or unknown. Show corrections and conflicting accounts rather than silently resolving them.
- If public sources do not establish what a particular facility does, say "not publicly confirmed" rather than guessing. Do not treat rumors, leaked classified/private records or unverified social posts as fact.
- For sensitive government, military, intelligence, nuclear, emergency-response or critical-infrastructure locations, limit descriptions to broad publicly acknowledged mission and public-facing services. Exclude non-public operations, unit or asset inventories, deployment/readiness, schedules, personnel identities, security procedures, entrances, restricted access routes, vulnerabilities and precise operational boundaries.
- Do not enable facility-level target scoring, attack planning, surveillance tasking or recommendations to approach, enter or disrupt a site.
- Provide a clear distinction between public facility facts and GhostCorp's own simulation layers; simulated or AI-generated summaries must never appear as verified facility activity.
- Profile ingestion must use lawful public sources, respect source terms and takedown/correction requests, preserve citations and audit history, and require review before publishing high-impact claims.


## 8D. Global business atlas, geospatial news, walkable cities and inhabited-world simulation

These are integrated capabilities of the same Earth digital twin and persistent GhostCorp VR universe. They must extend the existing website, backend, world data model and WebXR client rather than create disconnected products.

### Global business and place atlas
- Build a globally extensible directory of businesses and public-facing places from lawful, licensed, attributable sources such as official business registries, open geospatial datasets, business-owner submissions and approved provider APIs.
- Each place record may include verified public name, category, public address/location, public-facing description, published services, website/contact links, source, last-verified date, opening hours where reliably sourced, and confidence.
- Distinguish registered entities, operating storefronts, public facilities, online-only businesses, closed businesses and unverified listings. Do not imply that a directory is exhaustive or current where source coverage is incomplete.
- Respect source licenses, API terms, privacy, corrections and removal requests. Do not scrape restricted directories or expose private home addresses, personal phone numbers or non-public business records.
- Render business markers and labels by zoom level to avoid global clutter. At street/property scale, link each listing to the correct building footprint only when the geospatial match is sufficiently reliable; otherwise show an approximate or unplaced status.
- Allow owners and authorized representatives to submit corrections and claim public business profiles through verified workflows. Do not allow agents or users to alter official facts without provenance and review.

### Geospatial news and media layer
- Support news feeds from lawful public feeds, publisher APIs and licensed providers, with publisher attribution, article URL, publication/update time, and correction/removal handling.
- Geocode two separate concepts: (1) the publisher's newsroom/headquarters or bureau location, and (2) the real-world event location described by an article. Never pin a story to a publisher's building merely because that organization reported it.
- Event locations must include a geocoding confidence and source basis. Use city/neighborhood-level placement when the precise location is unknown, disputed, sensitive or unsafe; do not fabricate street-level precision.
- News pins may appear above the relevant building or area at appropriate zoom levels, with a city-level feed view and a clear link to the source article. Multiple reports about one event should be clustered and deduplicated without erasing differing accounts.
- Distinguish verified reporting, publisher claims, opinion, live blog updates, official statements and unverified breaking reports. Show timestamps and stale-feed indicators; do not present old reports as live.
- Avoid exposing victims' private residences, shelters, schools, medical locations or other sensitive locations. Apply heightened review to conflict, crime, disasters and reports involving vulnerable people.

### Walkable and interactive city environments
- Support continuous navigation from globe to region, neighborhood, street and building scale, with walking locomotion and accessible alternatives in the Quest 3 and desktop/mobile clients.
- Use licensed building footprints, available 3D geometry, street networks, terrain and public-space datasets. Preserve provenance and distinguish measured geometry, mapped geometry, inferred geometry and procedural visual reconstruction.
- Make public streets, parks, plazas and other public spaces explorable where data and rights permit. Support contextual interactions such as place information, public services, business listings, public art and approved community content.
- Buildings may be entered only where there is a lawful public-access basis, licensed/authorized interior content, or a clearly labeled procedural interior that does not claim to reproduce the real private interior.
- Do not reconstruct private homes, private rooms, restricted government interiors or secure commercial spaces from inference, leaked data or surveillance. For inaccessible structures, use an exterior-only view, a generic clearly labeled interior, or an explicit unavailable state.
- Support business-owner and public-institution contributions with verification, moderation, licensing and revocation workflows. Interior submissions must not expose private people, security controls or confidential information.
- Provide a meaningful fallback when a building has no interior data; never generate a fictional interior and present it as a factual replica.

### Inhabitants, players and AI population
- Create a scalable inhabited-world simulation using a bounded pool of active AI agents, persistent agent profiles, schedules and event-driven simulation. Do not attempt to run a separate always-on model for every real-world resident.
- Population representation is synthetic and aggregate by default. Do not track or infer the real-time location, identity, home, routine or behavior of actual residents.
- AI inhabitants must be visibly labeled as AI and have stable, scoped identities, declared roles, permissions, memory boundaries, resource quotas and revocation. They may work, socialize, travel or perform simulated activities only within policy and the simulation rules.
- Human participants are actual consenting players with account controls, privacy settings, moderation, reporting and the ability to leave or hide their presence. Never fabricate a player's identity, clone a private person, or imply a synthetic character is a real resident.
- The world may offer explicit population modes: AI simulation, consenting player presence, and mixed mode. Visual cues and profile labels must make the distinction clear.
- A real building's occupancy must never be inferred from synthetic agents or game activity. Simulated activity is not evidence of real-world people or events.
- Public areas and private GhostCorp business zones remain strictly separated. Public inhabitants and players cannot access owner-only offices, customer records, treasury, agent controls or private operations.

### Multiverse and branching realities
- Build a multiverse framework as a first-class world-system architecture, connected to the same navigation and identity layer but isolated by universe and simulation branch.
- The baseline Earth digital twin is the evidence-backed reference universe. Alternate universes are explicitly labeled fictional, hypothetical, historical reconstruction, speculative simulation or user-created world.
- Support independent universe IDs, branch/version lineage, world rules, time scales, physics/environment profiles, maps, populations, assets, event histories and permissions.
- Allow portals and transitions between universes with explicit context about whether the destination is a separate simulation, a historical scenario, a creative world or a forked timeline. Never blend fictional changes into the factual Earth layer.
- Support branching and merging of compatible simulation state with conflict handling, snapshots, rollback and provenance. Merging must never overwrite the reference Earth or silently merge private data between universes.
- Permit user-created worlds, AI-proposed world branches and collaborative universes under moderation, safety rules, licensing checks and owner-defined resource limits.
- Scale universes through instancing, spatial partitioning, level-of-detail, time-sliced agents and demand-based compute. Avoid claims of infinite universes, infinite compute or unlimited simultaneous inhabitants.
- The creative design can be cosmically expansive, but simulation rules, data provenance, resource budgets and privacy boundaries remain explicit and testable.

### Acceptance tests and staged rollout
- Verify business-place provenance, duplicate resolution, stale listings, correction workflows and geographic match confidence.
- Verify news publisher/event location separation, source links, geocoding uncertainty, stale-feed handling and sensitive-location suppression.
- Test globe-to-street navigation, Quest locomotion, building entry permissions, fallback interiors and performance under low bandwidth.
- Test AI/player identity labels, consent, privacy boundaries, agent quotas, public/private world isolation and population scaling.
- Test universe isolation, branch lineage, time controls, rollback, portal permissions and prevention of fictional data contaminating the reference Earth.
- Roll out in stages: one measured pilot city; verified businesses and news locations; public-space walking; a small set of authorized interiors; a bounded AI population; then isolated multiverse prototypes. Expand only after source quality, safety and Quest performance are demonstrated.


## 8E. Shared persistent universe, member-owned businesses and universal access

GhostCorp is one shared persistent world platform. Members join the existing world and create their own independent business environments inside it; they do not need to create or host a separate VR universe. The platform must support multiple independent owners and tenants while preserving strict isolation.

### Shared world and member onboarding
- Provide a public onboarding path for people to join the shared GhostCorp universe from supported devices, subject to age, safety, service availability and account requirements.
- A new member receives a personal workspace and business tenant within the shared universe. They can create a business, configure its public presence, build private offices/departments, add products/services, configure their own AI agents and invite collaborators.
- Members can explore public areas, public business storefronts and approved demonstrations without being granted access to another member's private systems.
- Existing world infrastructure, common public spaces, shared geography, public directories and public community features are reused. Members do not create duplicate planets or separate VR worlds merely to operate a business.
- Offer a guided setup flow with clear steps, defaults and free-tier limits; do not promise free unlimited hosting, inference, storage or bandwidth.

### Visible but non-usable owner bots
- GhostCorp owner bots may appear in designated public demonstration or shared work areas with visible AI identification and clear descriptions of their public-facing roles.
- Other members may observe approved public activity and read explicitly public status summaries, but cannot message, command, assign work to, impersonate, reconfigure, inspect private memory, access private tools, or consume the quotas/resources of owner bots.
- Observation must be an explicit read-only capability enforced by backend authorization, not merely a disabled UI button. Private prompts, memory, customer data, internal plans, financial information, credentials and sensitive operational traces remain hidden.
- The owner controls which agents, activities, status fields and demonstrations are public. Default to minimal disclosure and allow immediate revocation.
- Member-owned agents are separate identities under that member's tenant and cannot inherit the owner's bot permissions, credentials, memory or tools.

### Tenant-owned business and agent operations
- Each member business receives a tenant ID, owner identity, isolated database/data namespace, file storage scope, secrets scope, agent registry, memory namespace, audit trail, quotas, billing/treasury configuration and approval policies.
- Every request and background job must be authorized against tenant, user, role, resource and action. Enforce tenant isolation in the API, database queries, object storage, search/vector retrieval, caches, logs, queues, analytics, exports and backups.
- Members can create and manage their own business profiles, storefronts, departments, virtual offices, products/services, staff/collaborators, agents, workflows and dashboards within their entitlements.
- Member agents use only their owner's approved tools, data and compute budget. No cross-tenant memory, shared secrets, agent control or customer-data access.
- Support member roles such as owner, administrator, staff, accountant, agent operator, collaborator and public visitor with least-privilege permissions and revocable invitations.
- Each tenant can choose whether to expose a public storefront, public office, hiring/community area or public agent demonstration. Private operations remain private by default.
- Provide per-tenant usage quotas, resource metering, spend caps, rate limits, abuse prevention, audit history, backups, export and deletion controls. Paid services or third-party provider costs require transparent disclosure and user authorization.
- Business creation, payment processing, tax, identity verification and financial services must follow applicable law and provider requirements. Do not promise anonymity or bypass KYC, age, sanctions, tax, or contractual obligations.

### Shared city and world ownership model
- The shared Earth/city layer remains a common geographic foundation. A member's business is represented as an authorized tenant-owned overlay or leased virtual space anchored to a verified real-world location only with appropriate rights and permission.
- Members may also create virtual-only properties and businesses in designated GhostCorp districts without claiming they exist in the physical world.
- Prevent address squatting, impersonation, unauthorized property claims and misleading representations of real businesses through verification, moderation, dispute and takedown workflows.
- A member's private rooms, records, agent workspaces and business controls must not be visible to neighboring tenants, public visitors or other businesses.
- Shared public services such as directory search, public events and marketplace discovery expose only data explicitly published by the tenant.

### Cross-device access and accessibility
- Design for progressive access from modern phones, tablets, desktop/laptop browsers and supported VR headsets, including Meta Quest WebXR where compatible.
- Provide a lightweight 2D interface for low-power devices and networks; progressively enhance to 3D city navigation and immersive VR where supported.
- Use responsive controls, keyboard/touch/gamepad/VR input, accessibility options, localization and low-bandwidth modes.
- Device capability detection must select a supported experience rather than blocking users who do not own a VR headset. Clearly document unsupported browsers, hardware requirements and feature differences.
- The platform must not claim universal compatibility; maintain a tested device/browser matrix and graceful fallback for unsupported features.

### Multi-tenant security and acceptance criteria
- Threat-model cross-tenant access, insecure direct object references, cache leakage, vector-search leakage, queue/job confusion, shared storage, analytics, logs, backups, exports and agent tool execution.
- Add automated tests proving Tenant A cannot read, modify, command, impersonate or spend Tenant B's resources, even by guessing identifiers or invoking APIs directly.
- Add tests proving a public visitor can observe only approved owner-bot demonstrations and cannot interact with the owner's bots or retrieve private agent context.
- Verify tenant creation, owner recovery, role changes, invitation revocation, agent revocation, data export/deletion and audit trails.
- Run performance and compatibility tests for phone, desktop and Quest; test degraded 2D mode and low bandwidth.
- Launch with a small number of isolated tenants and bounded quotas, then scale based on measured security, reliability, support and infrastructure costs. Do not represent a multi-tenant feature as production-ready until isolation tests and deployment evidence pass.


## 8F. Adaptive immersive rendering and network-aware device optimization

The shared universe must prioritize the most immersive experience each member's device can reliably deliver. The platform automatically detects supported capabilities and continuously adapts presentation quality to maintain stable frame pacing, responsive interaction and reliable connectivity. VR is the flagship experience where supported; 2D/mobile clients remain fully useful entry points.

### Device and capability detection
- Detect the client class and actual supported capabilities at runtime: headset/VR versus desktop, tablet or phone; browser and WebXR support; graphics API/features; GPU tier where safely exposed; CPU/memory constraints where available; display resolution and refresh rate; controller/hand-tracking support; audio capabilities; available storage and relevant codec support.
- Use feature detection and measured performance rather than trusting user-agent strings or assuming a device model guarantees a capability.
- Explain optional permissions and request only what is necessary. Do not fingerprint users or collect persistent hardware identifiers. Store only coarse capability profiles needed for performance and compatibility.
- Provide an in-world diagnostics panel showing detected device class, active quality tier, frame-rate target, current render resolution, network quality estimate, selected streaming mode and any active fallback.

### Network quality measurement and adaptation
- Measure application-level connection quality using safe, privacy-preserving telemetry: round-trip latency, jitter, packet loss where observable, throughput estimates, connection stability and recent asset/API request performance.
- Do not assume Wi-Fi signal strength or access to router RSSI is available to a browser. Use device-provided signal information only where the operating system explicitly exposes it with permission; otherwise report measured network performance, not invented Wi-Fi bars.
- Distinguish local Wi-Fi signal quality from internet path performance and server-side congestion when the data supports that distinction.
- Continuously adapt texture/mesh streaming, asset prefetch distance, level-of-detail, shadow/reflection quality, draw distance, crowd density, audio bitrate, video resolution, update frequency and optional effects to measured conditions.
- Use hysteresis and smoothing to avoid rapid quality oscillation. Prioritize interaction latency, stable frame pacing and safety-critical UI over visual effects.
- Cache permitted assets locally and progressively load scenes; support low-bandwidth mode, reconnect recovery and graceful offline/limited-connectivity behavior.
- Never silently change privacy, account, business-security or simulation-integrity settings as part of performance optimization.

### Rendering quality and immersion tiers
- Define hardware-agnostic quality tiers such as Adaptive, Performance, Balanced and Visual, with per-feature controls and an accessible manual override.
- The default Adaptive mode selects the highest sustainable quality for the current device, scene complexity and network conditions, and automatically backs off before interaction becomes unstable.
- In VR, preserve the headset's supported refresh/frame pacing target, low motion-to-photon latency and comfort. Reduce nonessential scene complexity before compromising head tracking or input responsiveness.
- Use foveation only when supported by the runtime and permitted by the platform; never assume eye tracking is available or enabled.
- Use occlusion culling, frustum culling, instancing, level-of-detail, spatial partitioning, asynchronous asset loading and bounded active-agent simulation to keep large cities usable.
- Scale population visuals by distance and available compute. Nearby interactions remain responsive; distant inhabitants may be represented by lightweight animation or aggregate simulation rather than full independent model inference.
- Keep world simulation and authoritative state on approved backend services. A headset is a client, not a server or trusted authority.

### Adaptive streaming and session continuity
- Stream geospatial tiles, building assets, interiors, avatars and audio according to current view, movement direction, user permissions, cache state and network budget.
- Use resumable requests, bounded retries, integrity checks and cache versioning. Avoid downloading an entire planet or city before the user can enter the world.
- Preserve session state across quality changes, brief disconnects and transitions between VR and 2D clients.
- Ensure the same tenant authorization and privacy rules apply across all devices and fallback modes.

### Testing and acceptance
- Maintain a real device/browser compatibility matrix including Quest 3 and representative Android/iOS phones, tablets and desktop browsers.
- Test at multiple bandwidth, latency, jitter, packet-loss and disconnection profiles, plus low-memory and thermally constrained devices.
- Measure frame-time percentiles, dropped frames, interaction latency, time-to-first-scene, asset load failures, reconnect time and battery/thermal impact where measurable.
- Verify that Adaptive mode improves or preserves interaction stability under load, avoids oscillation, and recovers visual quality when conditions improve.
- Test manual override, reduced-motion/accessibility options, privacy-safe telemetry, no-device-fingerprinting behavior and secure fallback.
- Do not claim peak performance on every device; publish tested support tiers and measured results. Roll out adaptive optimization only after automated tests and actual target-device validation.


## 8G. Privacy-preserving member metadata and identity context graph

GhostCorp may collect limited metadata to operate accounts, personalize device experiences, secure sessions, support member-owned businesses and improve reliability. It must not create covert dossiers, infer sensitive traits or monitor people outside the platform.

### Data minimization and purpose limitation
- Every metadata field must have a documented purpose, lawful basis, source, sensitivity classification, retention period, access policy and deletion/export behavior before collection.
- Collect only information necessary for a clearly stated feature. Prefer user-provided settings, coarse device capability signals and aggregated telemetry over precise identifiers or behavioral histories.
- Explain collection in plain language at onboarding and at the point a new optional category is enabled. Provide granular opt-in controls where consent is the basis; refusing optional analytics must not block core account access.
- Do not buy, scrape, enrich or combine brokered personal dossiers, leaked records, private messages, off-platform browsing histories or unrelated external datasets to profile members.
- Do not infer or store sensitive traits such as health conditions, race/ethnicity, religion, sexual orientation, political beliefs, precise home/work routines or financial vulnerability for personalization, ranking, advertising or agent decisions.
- Do not use facial recognition, biometric identification, emotion recognition, gait recognition, cross-device fingerprinting or covert location tracking. VR presence and movement data must remain session-scoped and minimized.

### Permitted member metadata
- Account and security: internal account identifier, user-selected display name/avatar, account creation and status, authentication events, active sessions, security alerts and recovery settings.
- Preferences: user-selected language, accessibility options, content preferences, privacy settings, notification settings and chosen VR comfort controls.
- Device compatibility: coarse device class, browser/runtime capabilities, graphics feature support, input capabilities and user-selected quality mode. Avoid persistent hardware serials and unique device fingerprints.
- Performance telemetry: coarse latency, jitter, throughput estimate, rendering tier, frame-time aggregates, error counts and connection stability, retained only as long as needed for diagnostics and reliability.
- Business membership: tenant IDs, business roles, invitations, authorized collaborators, public business profile fields and audit records of actions within that tenant.
- Social participation: memberships, follows, friend connections, messages and presence only as explicitly enabled by the user, with controls to hide, block, mute, export and delete as appropriate.
- Agent ownership: member-owned agent IDs, declared roles, permissions, resource quotas, task status and auditable actions. Private prompts and memory are not exposed to other members.
- Public profile information: only fields deliberately published by the member, with preview and visibility controls.

### Consent, access and lifecycle
- Provide a privacy dashboard showing categories collected, purposes, retention periods, connected devices/sessions, authorized apps and agent access.
- Allow members to inspect, correct, export and delete personal metadata, subject to clearly explained legal/security retention exceptions.
- Provide account/session revocation, device sign-out, agent permission revocation and tenant collaborator removal.
- Use role-based and tenant-scoped access controls. Staff and agents see only the minimum metadata needed for their assigned function; log administrative access.
- Encrypt data in transit and at rest, separate identity data from public world content, apply least-privilege access, and avoid placing personal metadata in public geospatial tiles or model training contexts.
- Use aggregated or de-identified metrics for platform analytics where feasible. Set minimum aggregation thresholds to reduce re-identification risk.
- Establish incident response, breach notification, retention enforcement, deletion verification and periodic privacy/security reviews.

### Agent use restrictions
- Agents may use member metadata only for the member-authorized task and within the member's tenant. They may not infer sensitive traits, secretly score people, target people based on vulnerabilities, or share personal data across tenants.
- Personalization should be transparent, explainable and controllable. Provide a reset option and a way to disable personalization.
- Do not use metadata to make consequential decisions about employment, credit, housing, healthcare, insurance, education, legal status or access to essential services.
- Public demonstrations and AI population simulations must use synthetic identities, not copies or inferred profiles of real people.

### Acceptance criteria
- Maintain a metadata inventory and field-level data dictionary with purpose, source, sensitivity, retention, access and deletion rules.
- Test consent withdrawal, export, correction, deletion, tenant isolation, agent access scopes and administrative audit trails.
- Test that sensitive traits and unauthorized external data are not collected or inferred.
- Verify that performance telemetry is coarse, privacy-preserving and not used for cross-site/device tracking.
- Do not launch a metadata category until its privacy review, user controls and retention/deletion implementation are verified.


## 12. Owner dashboard isolation and privacy-governed metadata

### Owner-only dashboards and control surfaces
- All GhostCorp founder/owner dashboards, command centers, analytics, treasury views, agent controls, server and infrastructure panels, customer records, audit consoles, backups, and operational logs are private to the owner identity by default.
- Authorization is enforced server-side on every API, query, export, websocket, search, cache, file, and background-job path. Hiding navigation or relying on client-side route guards is not an access-control mechanism.
- Other tenants and members may access only their own tenant dashboards and data according to explicit role grants. Cross-tenant reads, writes, discovery, aggregation, and inference are denied by default.
- Public demonstrations may expose only owner-approved, sanitized status summaries or preselected agent activity. They must never expose private prompts, memory, tools, credentials, customer data, financial information, internal plans, control actions, or detailed audit records.
- Owner bots remain owner-controlled. Tenant members cannot message, assign work to, invoke, inspect, or consume the resources of owner bots unless the owner explicitly publishes a separately scoped capability.
- Support least-privilege roles, short-lived sessions, explicit grants, revocation, access review, immutable security audit events, and owner-visible access notifications for privileged actions.
- Test direct-object-reference attacks, guessed identifiers, tenant-ID substitution, websocket authorization, search/vector retrieval, exports, background jobs, caches, storage URLs, backups, analytics, and log access. Tests must prove that a tenant cannot read another tenant's or the owner's private records.

### Privacy-governed metadata collection
- Collect only metadata necessary for stated platform purposes: account/session security, abuse prevention, reliability, product analytics, billing records where required, and user-requested features.
- Prefer pseudonymous identifiers and aggregate reporting. Keep identity mapping separate from analytics datasets and restrict re-identification to explicitly authorized security or account-support workflows.
- Permitted baseline fields may include tenant-scoped account IDs, role/permission changes, authentication and session timestamps, security events, coarse device/browser capability classes, application performance, coarse connection quality, feature interactions, consent state, and service usage needed for quotas.
- Do not collect by default: passwords or authentication secrets in telemetry, private message contents, keystrokes, clipboard contents, unrelated browsing history, precise continuous location, biometric identifiers, sensitive personal traits, or inferred sensitive characteristics. Do not build covert personal dossiers or track people outside GhostCorp.
- Explain each collection purpose, field category, retention period, sharing scope, and available controls in a clear privacy notice. Obtain consent where required and provide appropriate opt-out, access, correction, export, and deletion mechanisms subject to legal retention duties.
- Apply data minimization, purpose limitation, encryption in transit and at rest, role-based access, tenant isolation, retention/deletion schedules, audit logging, and incident response. Do not retain raw event-level data indefinitely.
- Agents and analytics services receive aggregated or minimized metadata by default. Access to identifiable records requires a documented purpose, narrow scope, explicit permission, and audit trail. Metadata must not silently expand an agent's permissions or be used for consequential profiling or automated eligibility decisions.
- Do not use metadata to infer or classify protected or sensitive traits, determine a person's home/routine, or expose a person's real-world movements. Public-world presence must be opt-in and represented with the minimum precision needed for the feature.
- Define separate schemas and retention policies for security logs, product analytics, billing/audit records, and public presence. Never combine them into a universal people-tracking profile.

### Acceptance criteria
1. Automated authorization tests demonstrate owner dashboard isolation across all listed access paths and tenant boundaries.
2. A member account cannot discover the existence or contents of owner-only dashboard resources through UI, API errors, search, exports, caches, or analytics.
3. Every metadata field has a documented purpose, source, sensitivity class, retention period, access policy, and deletion behavior.
4. Default analytics are pseudonymous and aggregate; identifiable access is exceptional, permissioned, and audited.
5. Privacy controls and notices accurately reflect actual collection behavior. No feature is marked implemented until code, tests, and deployed configuration are verified.


## 13. Tenant vaults, agent wallets, and memory custody

### Vault architecture
Each tenant receives a logically and cryptographically isolated Vault. The founding GhostCorp owner Vault is private and owner-controlled. A Vault is a set of separated services and key domains, not a single shared database or an unrestricted AI-accessible folder.

The Vault contains distinct compartments:
1. **Memory Vault:** tenant-owned agent memories, working context, approved knowledge, embeddings, version history, retention rules, export and deletion controls. Memory access is scoped by tenant, agent, project and purpose.
2. **Secrets Vault:** API credentials, service tokens, signing credentials and integration secrets. Secrets are encrypted, never returned in logs or ordinary prompts, and exposed to workloads only through short-lived, narrowly scoped grants.
3. **Wallet Vault:** wallet metadata, public addresses, chain/network identifiers, key custody references, policy configuration and transaction history. Private keys and seed phrases are never stored in plaintext, Git, ordinary agent memory, logs or analytics.
4. **Treasury and Ledger Vault:** append-only accounting records for deposits, withdrawals, transfers, fees, refunds, allocations, pending settlements and reconciliations. Every entry has asset, network, amount, timestamp, source, destination, status and provenance. Simulated, pending, provider-confirmed and settled balances are distinct.
5. **Business Records Vault:** contracts, invoices, customer and supplier records, tax documents and operational records, each with its own access and retention policy.
6. **Audit Vault:** tamper-evident records of access, policy decisions, wallet creation, signing requests, approvals, key rotation, exports and administrative changes. Audit access is separately permissioned.

### Tenant and owner isolation
- Vaults are tenant-isolated at the API, database, object-storage, encryption-key, vector-search, cache, queue, backup, analytics and audit layers.
- Tenant members can administer their own Vault only within their role grants. They cannot discover or access the founding owner's Vault, dashboards, keys, memories, ledgers or private agents.
- The founding owner has owner-level control of the GhostCorp Vault. Owner privileges do not grant access to other tenants' private Vaults without an explicit lawful support or consent workflow.
- Support staff and AI agents receive no standing blanket access. Break-glass access, if implemented, must be narrowly scoped, time-limited, justified, notified and audited.
- Backups preserve tenant separation and encryption. Restore tests must prove that one tenant's restore cannot expose another tenant's records.

### Private wallet creation and custody
- Support generation of self-custody wallets for supported chains and networks where lawful and technically available. A wallet can be private in the sense of tenant-controlled keys and restricted disclosure; public blockchains still expose transaction data and addresses to observers.
- Prefer established, audited wallet/key-management libraries and supported hardware-backed or managed key custody where available. Use per-tenant keys, envelope encryption, rotation, recovery design and documented threat models.
- The system must clearly distinguish a self-custody wallet, a custodial account, a smart-contract wallet, an exchange account and an internal ledger balance. Never call an internal balance a blockchain wallet.
- Never place seed phrases or private keys in prompts, agent memory, logs, source control, browser storage or ordinary application databases. Provide encrypted backup/recovery with user-controlled recovery material and clear loss-of-key warnings.
- Wallet generation does not inherently require personal identity verification on every network. Do not require personal KYC merely to create a locally controlled keypair where not legally required. However, do not bypass identity checks, sanctions screening, licensing, or provider terms where they apply.
- AI agents may create wallet proposals and, under a tenant's explicit policy, generate scoped wallets through approved signing infrastructure. Key creation and signing must be isolated from general agent execution environments.
- Agents must never receive unrestricted raw private keys. Prefer policy-enforced signing services that validate chain, asset, destination, amount, contract, fee ceiling, nonce, rate limits and allowlists before signing.
- High-risk actions (external transfers, contract approvals, bridge operations, key export, recovery changes, treasury sweeps and policy changes) require human approval by default. Low-risk actions may be automated only within explicit per-agent and per-wallet limits.
- Include transaction simulation where available, chain/network validation, replay protection, destination screening where legally required, spending caps, velocity limits, emergency pause, revocation and key-rotation procedures.
- No automatic movement of customer funds, owner funds or tenant treasury assets outside the configured authorization policy. No agent may expand its own permissions or approve its own privileged transfer.

### AI-available financial and business tools
- Maintain a provider-neutral integration catalogue. Each integration records whether it is API-accessible, agent-compatible, free or paid, available by region, custodial or non-custodial, identity requirements, supported assets/networks, limits, fees, uptime, terms, licensing and last verification date.
- Prefer documented APIs, open standards, self-hostable tools and providers that explicitly permit automated business or agent use. A website being publicly accessible does not mean its terms permit bots or automated transactions.
- Separate tools into read-only research, wallet creation, quote/estimation, transaction preparation, signing, broadcast, fiat on/off-ramp, custody and accounting categories. Grant each agent only the categories it needs.
- Use public chain data and non-custodial wallet functionality where available without KYC, while clearly stating that public-chain activity is not anonymous. Do not claim privacy or anonymity that the underlying chain does not provide.
- Fiat payment processors, exchanges, custodians, banking services and regulated ramps may require business verification, beneficial-owner information, sanctions checks or other compliance steps. If a provider requires these, mark it blocked pending legitimate onboarding; never fabricate identities, use another person's identity, evade controls or misrepresent the business.
- If a provider is not genuinely agent-accessible, lacks a documented API, prohibits automation, or requires unavailable credentials, label it unsupported or owner-action-required. Do not simulate a successful connection.
- Free-first policy: no paid service, transaction, subscription, API usage or network fee may incur owner spending without explicit budget authorization. On-chain transactions may have unavoidable network fees even when wallet software is free.

### Permissions and operational model
- Define granular grants such as memory.read, memory.write, secrets.use:<integration>, wallet.create, wallet.view, transaction.prepare, transaction.sign:<policy>, transaction.broadcast, ledger.read, ledger.propose, and vault.admin.
- Grants are scoped by tenant, agent, wallet, asset, chain, amount, destination, time window and purpose. Default deny; short-lived grants; immediate revocation.
- Separate proposer, approver and signer roles. An agent must not approve its own transaction or change the policy governing its own authority.
- Public demo spaces may expose only owner-approved wallet addresses or sanitized activity summaries. Never expose seed phrases, private keys, balances, transaction details, memory contents or controls by default.
- Provide a human-readable activity feed showing which agent requested what action, under which policy, what was approved or denied, and the resulting transaction identifier when broadcast.
- Support tenant export, backup, recovery, retention and deletion. Legal financial-record retention obligations may limit deletion and must be explained.

### Acceptance criteria
1. Automated cross-tenant tests prove that tenant A cannot read, infer, search, export or restore tenant B's Vault data, keys, wallet metadata, memories or ledgers.
2. Secret scanning and runtime tests prove that seed phrases, private keys and service secrets never enter source control, prompts, ordinary memory, logs or analytics.
3. Wallet creation, signing and broadcasting are separate capabilities with independently testable policy gates.
4. Tests reject unauthorized destinations, chains, assets, amounts, fees, expired grants, replayed requests and self-approved privileged transfers.
5. Ledger balances reconcile against supported chain/provider observations and clearly label unconfirmed or simulated amounts.
6. The integration catalogue records verified agent-accessibility, identity requirements, terms, costs and last-checked dates. Unsupported providers are not represented as connected.
7. Recovery, key rotation, emergency pause, tenant export and restore procedures are tested before production custody or funds are enabled.
8. No production financial capability is marked implemented until security review, integration tests, operational monitoring and deployment verification are complete.
