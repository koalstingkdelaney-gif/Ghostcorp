# Community Mesh Problem Observatory

**Status:** design specification; no community network has been scanned, contacted, or modified by this document.

## Mission

GhostCorp should help community mesh operators identify, understand, prioritize, and solve problems they have publicly documented or explicitly asked for help with. The goal is to strengthen community-owned connectivity, not take control of networks or monetize their operational data without permission.

## Publicly documented problem signals

Initial examples from operator-published sources:

- **NYC Mesh status history:** reports hub outages, failed access points, power interruptions, weather-related antenna/link degradation, and volunteer repair coordination. Source: https://status.nycmesh.net/
- **NYC Mesh support and troubleshooting:** provides member-reported issue handling, support channels, installation help, and troubleshooting guidance. Source: https://www.nycmesh.net/support and https://wiki.nycmesh.net/books/1-introduction/page/member-connection-troubleshooting-guide
- **NYC Mesh network-protection guidance:** describes overloaded shared connections, rapidly reconnecting/flapping nodes, member equipment/configuration problems, and the need for members to respond to maintenance requests. Source: https://wiki.nycmesh.net/books/4-organization-mission/page/protecting-the-mesh
- **People's Open Network build documentation:** describes the home-node, exit-node, and mesh-node database components needed to operate a community network. Source: https://peoplesopen.net/learn/build/
- **People's Open Network FAQ:** describes donated/shared bandwidth, local mesh connectivity, volunteer training and community operation. Source: https://peoplesopen.net/learn/faqs/

These examples are an initial research baseline, not a claim that every mesh has these problems or that any operator has requested GhostCorp's involvement.

## Problem taxonomy

1. **Availability:** hub, gateway, access point, power, backhaul or upstream ISP outage.
2. **Wireless quality:** rain/wind/foliage impacts, alignment, interference, weak links and changing line of sight.
3. **Capacity:** oversubscribed links, uneven traffic, congestion and poorly bounded shared bandwidth.
4. **Routing and stability:** flapping nodes, loops, route churn, address conflicts, MTU/DNS failures and misconfiguration.
5. **Operations:** insufficient monitoring, undocumented topology, slow incident handoff, volunteer burnout and maintenance access coordination.
6. **Security and privacy:** exposed management interfaces, stale firmware, weak credentials, unsafe defaults, unclear data handling and supply-chain risk.
7. **Sustainability:** equipment replacement, power resilience, funding, skills gaps, accessible onboarding and digital inclusion.

## Evidence and permission model

- Collect only public operator status pages, published documentation, public issue trackers, and information directly submitted by authorized operators.
- Record source URL, retrieval time, exact observation, affected service/region at the coarsest useful granularity, confidence, and whether the operator confirmed the issue.
- Label every finding as **PUBLICLY REPORTED**, **INFERRED**, **OPERATOR CONFIRMED**, **PROPOSED**, **TESTED**, or **RESOLVED**.
- Never scan, probe, enumerate, or access private network devices or management interfaces without written operator authorization and an agreed scope.
- Never infer permission from an open SSID, visible radio, public IP, public status page, or open-source repository.
- Do not publish precise node locations, member identities, IP addresses, topology secrets, credentials, or sensitive incident details.
- Respect each network's privacy policy, terms, licenses, community governance and support process.

## GhostCorp solution workflow

1. **Discover:** maintain a curated directory of community mesh projects, public status pages, public docs, issue trackers and published contribution routes.
2. **Detect:** parse operator-published status and issue updates; detect repeated incidents and recurring themes without probing infrastructure.
3. **Triage:** group observations by problem category, severity, recurrence, geographic scope and evidence confidence.
4. **Understand:** compare the public evidence with relevant open-source firmware, routing, monitoring and deployment documentation.
5. **Propose:** prepare an operator-facing problem brief with impact, evidence, likely causes, options, risks, estimated effort, cost and rollback.
6. **Ask permission:** submit proposals only through the operator's published contribution route or after explicit invitation. No unsolicited changes or automatic contact campaigns.
7. **Build:** develop fixes in a sandbox or fork using synthetic/test data; add tests, documentation, threat review and reproducible steps.
8. **Validate:** test in simulation or an operator-approved lab; do not deploy to a live mesh without operator review and authorization.
9. **Contribute back:** offer patches, monitoring dashboards, documentation, training materials or hardware-neutral runbooks under the project's chosen license.
10. **Measure:** with operator consent, compare before/after availability, packet loss, latency, throughput, incident duration, volunteer effort and cost.
11. **Learn:** retain public/provided evidence provenance and update the problem taxonomy without retaining unnecessary personal or network-sensitive data.

## First solution opportunities

### A. Incident and outage intelligence
Build a status-page/RSS/Atom/GitHub issue watcher with deduplication, incident timelines, affected service labels, operator links and a human-reviewed summary. It must not claim root cause unless the operator reports or confirms it.

### B. Mesh health dashboard
Offer an opt-in adapter for operator-exported metrics such as gateway reachability, link quality, packet loss, latency, route changes, interface errors, power state and capacity. Use aggregate/coarse views and operator-controlled retention.

### C. Flapping-node and congestion diagnostics
Create read-only analysis tools that work on operator-provided logs/configuration exports. Suggest likely causes and safe checks; never change routing, disconnect members or throttle traffic automatically.

### D. Weather and power resilience
Create weather-aware maintenance notices and checklists, backup-power sizing worksheets, hub dependency maps supplied by operators, and safe post-storm inspection procedures. Never encourage rooftop work during dangerous weather.

### E. Volunteer operations toolkit
Build incident templates, shift handoffs, equipment inventories, configuration backups, onboarding guides, repair runbooks and searchable knowledge bases to reduce volunteer workload.

### F. Reproducible configuration and upgrade checks
Provide offline linting and compatibility tests for operator-supplied configurations and firmware manifests. Require signed releases, rollback plans and operator approval for all live changes.

## Initial pilot

Start with public information only. Create a small reviewed directory beginning with NYC Mesh and People's Open Network because both publish operational/support or build documentation. Generate a weekly public-issues digest and two or three concrete, non-invasive solution proposals. Do not contact or submit work to either organization until the user explicitly authorizes the outreach or the operator invites collaboration.

## Acceptance criteria

- Every finding has a source, timestamp, evidence label and confidence.
- No private network scanning or access occurs.
- No operator is represented as a GhostCorp partner without explicit agreement.
- Every proposed fix includes a test plan, risks, rollback and cost.
- No live configuration change occurs without operator approval.
- Sensitive topology and member information remain private.
- The dashboard distinguishes observed incidents from inferred causes and confirmed resolutions.
- Success is measured by operator-validated improvements, not number of alerts or AI-generated recommendations.

## Current state

This document defines the proposed observatory and contribution workflow. It does not yet implement a crawler, dashboard, monitoring integration, operator partnership, or network fix. The initial public evidence links are research leads and must be rechecked before each report.

## Implemented first tool component

The repository now contains a working parser and command-line entry point:

- `app/community_mesh_observatory.py` parses caller-supplied RSS 2.0 and Atom XML bytes.
- `scripts/community_mesh_observatory.py` reads a saved feed file and emits JSON incident records.
- `tests/test_community_mesh_observatory.py` covers RSS/Atom parsing, duplicate suppression, invalid input, URL validation, size limits, and markup stripping.

Run from the repository root:

```bash
python scripts/community_mesh_observatory.py --feed ./mesh-status.xml --source-url https://example.org/status.xml --output ./mesh-incidents.json
```

The tool accepts a local feed file and records the canonical public source URL for provenance. It does not fetch URLs, contact operators, scan devices, or change network configuration. The parser limits input to one megabyte and 200 entries, sanitizes summaries, ignores non-HTTPS incident links, and labels records `PUBLICLY_REPORTED`; category matches are keyword triage, not verified diagnoses.

**Implementation status:** parser and local-file CLI committed; automated test execution and real operator-feed compatibility still need verification. Live feed fetching, source allowlisting, scheduled polling, persistent incident history, dashboard/API integration, and operator-approved metric adapters are not yet implemented.
## Executable collection status

The repository now includes:

- `config/community_mesh_sources.json`: curated public-source registry with exact source IDs, formats, provenance defaults, and collection limits.
- `app/community_mesh_sources.py`: allowlist lookup and a manual collector for the verified NYC Mesh public HTML status history. It rejects unlisted sources, non-HTTPS URLs, non-public DNS answers, redirects, unexpected content types, and responses larger than one megabyte. DNS answers are pinned for the TLS connection.
- `scripts/collect_community_mesh_status.py`: run one manually requested collection by source ID and emit JSON.
- `app/community_mesh_observatory.py` and `scripts/community_mesh_observatory.py`: parse locally supplied RSS/Atom XML where an operator-published feed is available.
- `tests/test_community_mesh_sources.py` and `tests/test_community_mesh_observatory.py`: parser and allowlist tests.

Example command from the repository root:

```bash
python scripts/collect_community_mesh_status.py --source-id nyc-mesh-status --output mesh-status.json
```

The initial registry deliberately does not invent RSS endpoints. NYC Mesh has a verified public HTML incident history, so the first collector reads that page. OKI Mesh's public documentation specifies aggregate health endpoints, but the actual API base URL and permission for GhostCorp collection are not yet verified; its entries remain documentation-only. People's Open's public monitor is listed for manual review because its machine-readable interface could not be confirmed.

**Not yet implemented:** recurring scheduler, database persistence, incident deduplication across polling runs, dashboard/API integration, and operator-approved data adapters. The source registry is curated, not an assertion of partnership.

