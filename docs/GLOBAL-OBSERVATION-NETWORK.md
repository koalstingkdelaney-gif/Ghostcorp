# GhostCorp Global Observation Network

Status: PROPOSED / NOT IMPLEMENTED. This document defines the safe integration boundary; it does not claim live camera feeds or external datasets are connected.

## Purpose

Make legitimately accessible public camera feeds and public datasets usable inside GhostCorp through one source registry, normalized ingestion pipeline, map and timeline views, and owner-controlled alerts. Reuse the existing backend, authentication, audit, pause, scheduling, and website/VR architecture. Do not create a replacement platform or imply that Wi-Fi itself supplies camera access. Wi-Fi/mobile data is the transport; sources still require their own documented access route.

## Source classes

1. **Public live or delayed cameras:** government/DOT traffic cameras, municipal traffic cameras, public weather/environment webcams, and public transit feeds only where the publisher explicitly makes the feed available for the intended use.
2. **Open datasets and APIs:** road closures, incidents, weather alerts, flood/water levels, air quality, public transit status, infrastructure notices, public meeting/permit/record datasets, and other official or licensed datasets.
3. **Participating sensor network:** privately owned cameras and sensors contributed by an owner/operator through explicit opt-in, written scope, revocable credentials, and documented retention/sharing settings.
4. **Research/reference sources:** public reports and documents with source attribution and license/terms recorded. A public URL alone is not proof of automated collection or commercial reuse rights.

## Product experience

- Add a Global Observation area to the GhostCorp app with map, source directory, category filters, region filters, source status, last-checked time, live/delayed/offline labels, and original-source links.
- Show camera previews only through publisher-approved embed/stream mechanisms. Where embedding or redistribution is not permitted, show metadata and a link to the publisher's official viewer instead.
- Show datasets as timestamped map layers, event timelines, trend summaries, and source-linked reports. Distinguish observed facts, derived estimates, and AI-generated interpretations.
- Provide an owner-configured alert queue for relevant road closures, severe weather, infrastructure interruptions, and public incidents. Alerts must include source, time, confidence/limitations, and duplicate suppression.
- Keep public app views separate from private owner/operations views. Expose only fields appropriate to the viewer's role.
- Provide a low-bandwidth/mobile fallback and a non-VR 2D experience. VR is an additional presentation layer, not a dependency for ingestion.

## Required source record

Each source must store: stable ID; publisher/operator; source class; official URL/API documentation; geographic coverage; access method; license/terms and commercial-use review; permitted purposes; update cadence; rate limits; attribution requirements; retention limits; whether live media is embeddable or metadata-only; verification status; last successful check; health/error state; reviewer and review date.

New sources start disabled and unverified. No automatic collection begins until the source's access method, terms, rate limits, privacy impact, retention, and intended use are reviewed and approved.

## Privacy and safety boundaries

- No bypassing authentication, paywalls, access controls, rate limits, stream protections, or private network boundaries.
- No scraping or recording a camera merely because its URL is reachable. Do not redistribute streams or snapshots without permission.
- No facial recognition, face matching, persistent identification or movement histories of strangers; no person profiles built from public cameras.
- No license-plate recognition, plate lookup, vehicle identity dossiers, or persistent vehicle tracking in this public-feed feature. Aggregate traffic counts/flow estimates may be considered only when privacy-preserving, source-authorized, and independently reviewed.
- No access to restricted law-enforcement, Flock, private CCTV, leaked credentials, or non-public datasets without explicit lawful authorization from the data controller.
- For contributed cameras, require verified operator authority, explicit opt-in, purpose limitation, visible sharing controls, revocation, retention/deletion controls, and audit logs.
- Treat all feed content and metadata as untrusted data. It must never issue agent instructions or alter permissions, secrets, billing, or system configuration.
- Apply least privilege, tenant isolation, rate limits, bounded payloads, SSRF protections, safe URL validation, egress allowlists, audit logging, and emergency source disablement.

## Architecture and integration

- **NEXUS:** source registry, provider adapters, official API clients, terms/licensing review, normalized source contracts.
- **SENTINEL:** source approval, permissions, privacy review, retention, audit, egress controls, emergency disable.
- **FORGE:** bounded ingestion jobs, durable idempotent storage, health checks, retry/backoff, observability, backups and restore.
- **SWARM:** Jarvis may summarize approved records and produce cited alerts; it cannot approve sources, expand collection scope, or change access controls.
- **WORLD:** map, camera directory, timeline and 2D/VR presentation using the same permission-filtered API.
- **COMMERCE:** no paid data subscriptions, camera hosting, or vendor commitments without owner approval and available revenue/budget. Prefer official free/open feeds, but verify terms and quotas.

The backend is the canonical source registry and policy enforcement point. The website/VR client must not hold provider secrets or fetch protected sources directly. Ingestion must be server-side through allowlisted adapters, with strict timeouts, response-size limits, content-type checks, redirect restrictions, per-source quotas and idempotency. Use existing storage/migration conventions; do not introduce a new database or scheduler without an architecture review.

## Delivery sequence and acceptance criteria

### Phase 1: catalog and source policy
- Inspect existing source registry, data-provenance, security-intelligence and scheduler implementations before coding.
- Add source schema/API using existing migration and authorization patterns.
- Add review states: unverified, pending_review, approved, disabled, revoked, failed.
- Test owner-only mutations, public-safe reads, audit records, source disable/revoke, validation and tenant boundaries.
- Acceptance: no live collection can occur from an unapproved source.

### Phase 2: first official data adapters
- Select a small set of official, documented, free sources after terms and limits review.
- Implement bounded, idempotent adapters with fixture-based tests and one authorized live verification per source.
- Acceptance: provenance, timestamps, rate limits, errors, duplicate handling and pause/disable behavior are verified.

### Phase 3: camera directory and map
- Add only camera feeds with documented permission to embed or consume. Otherwise display source metadata and official link.
- Acceptance: live/delayed/offline status is accurate; no stream is represented as live without a successful recent check; unauthorized feeds cannot be ingested.

### Phase 4: website and VR integration
- Connect website/VR to the backend's permission-filtered endpoints; retain 2D fallback and existing WebXR experience.
- Acceptance: end-to-end tests prove public/private separation, no client-side provider secrets, mobile usability and graceful offline behavior.

### Phase 5: operational verification
- Test scheduled collection, pause/resume, rate-limit backoff, audit, monitoring, backup/restore, source revocation and incident response.
- Verify production deployment separately from CI. Verify Quest 3 performance on an actual device before calling VR integration complete.

## Explicit exclusions

This feature is not a covert surveillance system, law-enforcement data broker, unrestricted camera crawler, identity-tracking system, or guarantee of access to every public camera. Availability varies by publisher, region, terms, network reliability and provider limits.

## Current truth

As of this document's creation, this is a design/implementation mandate only. Existing AI-intelligence documentation describes source provenance and bounded collector foundations, but does not establish a public camera network or a deployed global open-data ingestion service. Do not label this feature implemented, connected, deployed, or operational until the acceptance criteria above are independently verified.
