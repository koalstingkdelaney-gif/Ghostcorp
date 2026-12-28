# External GitHub Project Research and GhostCorp Adoption

**Status:** initial research foundation, not a complete GitHub census or implementation/deployment claim.
**Date:** 2026-12-28
**Dataset:** [GHOSTCORP-EXTERNAL-PROJECT-RESEARCH.json](../datasets/GHOSTCORP-EXTERNAL-PROJECT-RESEARCH.json)

## Purpose

GhostCorp uses public projects authored by other developers and organizations as research inputs. The goal is to understand how existing systems solve relevant problems, extract transferable design patterns, and build original GhostCorp capabilities that fit the existing architecture.

This is not limited to repositories owned by GhostCorp. The initial search sampled public repositories across AI agents, workflow automation, VR/3D, geospatial mapping, retrieval and memory, ERP, learning, API discovery and datasets.

## What was actually inspected

- Read project READMEs and root license files for the recorded repositories.
- Inspected repository root trees and selected source directory trees.
- Opened selected implementation files in nanobot, n8n, LightRAG, A-Frame, three.js and Cognee.
- Recorded specific architectural observations and mapped them to GhostCorp capability domains.
- Recorded license and reuse restrictions separately from technical usefulness.

A source-sample review is not a full code audit, security certification, production test or approval to copy code.

## First findings

| External project | What inspected material demonstrates | GhostCorp direction |
|---|---|---|
| [nanobot](https://github.com/HKUDS/nanobot) | Agent runtime separation, subagent lifecycle, bounded admission, scoped workspaces and execution policy | Strengthen Jarvis task lifecycle, per-agent isolation and cancellation |
| [n8n](https://github.com/n8n-io/n8n) | Workflow graph, integrations, separated core/workflow/frontend packages and encrypted credential abstraction | Build governed connector workflows with approvals; do not copy restricted code |
| [three.js](https://github.com/mrdoob/three.js) | Modular 3D renderer and WebXR support | Evaluate for existing web/VR client |
| [A-Frame](https://github.com/aframevr/aframe) | Declarative VR components and semantic controller input | Prototype Quest interaction components |
| [CesiumJS](https://github.com/CesiumGS/cesium) | Browser 3D globe, 2D map and open geospatial formats | Evaluate public data layers and event mapping |
| [LightRAG](https://github.com/HKUDS/LightRAG) | Retrieval architecture plus explicit API admission and input budgets | Build bounded, source-grounded research retrieval |
| [Cognee](https://github.com/topoteretes/cognee) | Memory, pipeline and migration module separation | Evaluate provenance-aware knowledge ingestion |
| [ERPNext](https://github.com/frappe/erpnext) | Accounting, inventory, buying, selling, manufacturing and project domains | Use domain coverage to check GhostCorp business-operation gaps |
| [Frappe Learning](https://github.com/frappe/lms) | Course structure, batches, assessments and certificates | Design GhostCorp Academy and agent training |
| [Public API Lists](https://github.com/public-api-lists/public-api-lists) | Curated public API discovery | Seed documented-provider discovery, then verify each provider |
| [Awesome Public Datasets](https://github.com/awesomedata/awesome-public-datasets) | Topic-based dataset discovery index | Use as a lead source only; verify publisher and dataset-specific terms |
| [Meteostat](https://github.com/meteostat/meteostat) | Weather observations normalized into time series; package, API, CLI and web app | Evaluate public weather/climate data after dataset terms review |
| [earthaccess](https://github.com/earthaccess-dev/earthaccess) | NASA Earthdata search, authentication, results and data access client | Use documented NASA access with authorized credentials only |
| [Flower](https://github.com/flwrlabs/flower) | Framework-agnostic federated AI with Python, Kotlin and Swift areas | Research opt-in federated learning and contributor-node architecture |
| [Rethink](https://github.com/celzero/rethink-app) | Android DNS privacy, firewall and user-visible connection controls | Reference user-controlled privacy features, not covert monitoring |
| [bbs-go](https://github.com/mlogclub/bbs-go) | Forum, Q&A, moderation, permission and service layers | Evaluate GhostCorp Community features under GPL-3.0 obligations |
| [MuJoCo](https://github.com/google-deepmind/mujoco) | Physics simulation with C/Python interfaces and modular engine/rendering | Evaluate safe VR/robotics simulation only, disconnected from physical actuation |

## Adoption rules

1. Do not replace GhostCorp architecture with a copied framework.
2. Prefer a small independent implementation of a useful pattern when that avoids a large dependency.
3. For dependencies or copied code, record exact upstream URL, revision, license, attribution/NOTICE obligations, dependency licenses and modifications.
4. Repository-level license does not automatically license datasets, model weights, images, maps, recordings, documentation or third-party dependencies.
5. Do not execute third-party code during discovery. Quarantine and statically inspect first.
6. Keep external source code out of production unless a specific adoption decision and review exist.
7. Keep owner approval gates, per-agent permissions, budget limits, audit, revocation and global pause as GhostCorp authority.
8. Treat privacy, human-subject consent, location sensitivity and data retention as first-class ingestion gates.

## Build sequence

### Stage 1: Research registry
This milestone. Establish machine-readable external-project records, idea-domain mapping, inspection depth, licensing status and adoption decisions. The registry now contains 17 external projects across 23 capability domains.

### Stage 2: Repeatable discovery and review
Add query families and paginated discovery runs. Deduplicate by canonical repository ID/URL. Record when each source was last seen and reviewed. Add per-category coverage counts and stale-source queues.

### Stage 3: Source inspection
For shortlisted projects, inspect architecture, tests, security policies, dependency manifests, release history, open issues and known vulnerabilities. Capture file paths and revision SHAs. Do not confuse README review with source audit.

### Stage 4: GhostCorp implementation
Map each accepted pattern to an existing module, write a short design, add focused tests, implement the smallest useful change, and record commit and test results. Keep website/VR changes in ghostcorpnet-site and backend/governance changes in Ghostcorp.

### Stage 5: Separate repositories
Create a separate repository only when a capability has an independent product boundary, API, owner, deployment lifecycle and test suite. Candidate boundaries:
- ghostcorp-research-index: public-source and dataset metadata catalogue, provenance, review and freshness.
- ghostcorp-vr-client: only if current ghostcorpnet-site VR code proves too coupled to separate cleanly.
- ghostcorp-learning: only if learning becomes an independently deployed product rather than a module of the current site.

Do not create empty repositories just to increase repository count. Keep existing canonical backend and website repositories authoritative until a real separation need is demonstrated.

## Coverage and honest status

This catalogue is an initial cross-owner public GitHub sample. It is not every public repository, every source file, or every idea ever published. GitHub search is query-driven, and a broad search result is only a candidate. Continuous coverage should be measured by query family, pages reviewed, unique repository IDs, source-review depth, license status, accepted/rejected decisions and last review time.

No third-party code was copied or executed in this milestone. No GhostCorp runtime code was changed. No integration, test run, deployment or live service activation is claimed.
