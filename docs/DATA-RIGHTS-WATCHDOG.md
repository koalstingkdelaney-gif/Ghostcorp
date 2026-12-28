# GhostCorp Watchdog — Data Rights and Market Transparency Foundation

**Status:** PROPOSED / DESIGN BASELINE  
**Branch:** `feature/watchdog-data-rights-foundation`  
**Scope:** Commercial data and metadata markets, independent public-interest research, consumer data rights, and legislative advocacy.

This document establishes the initial product and governance boundary for GhostCorp Watchdog. It is a design specification, not evidence of a deployed service, a legal opinion, a licensed data subscription, or an active investigation.

## 1. Mission

GhostCorp Watchdog is an independent, evidence-driven public-interest watchdog focused on how organizations collect, derive, package, license, buy, sell, share, retain, and monetize data and metadata.

It has two linked missions:

1. **Operational mission:** build research, market-observation, provenance, evidence, reporting, and consumer-rights tools.
2. **Public-policy mission:** document industry practices and develop evidence-backed proposals for stronger transparency, privacy, accountability, and redress.

The system is not a police force, intelligence service, credit bureau, data broker, or people-search product. It must not become a tool for covert surveillance or targeting private individuals.

## 2. Product pillars

### 2.1 Data Market Observatory

Track organizations and market-level activity using lawful, documented sources:

- Public company filings, earnings materials, investor presentations, and acquisition announcements.
- Publicly disclosed data products, broker catalogues, pricing pages, terms, privacy notices, and opt-out procedures.
- Government procurement records, contracts, regulatory filings, enforcement actions, and court records.
- Public research, journalism, academic work, and industry reports.
- Licensed commercial datasets and market intelligence where the contract permits the intended use.

Each observation records source, collection time, publication time when known, access method, applicable licence or terms, geographic scope, confidence, and review status.

### 2.2 Metadata Intelligence

Analyze metadata that is lawfully public or appropriately licensed, including:

- Dataset schemas, field descriptions, update cadence, and provenance.
- Corporate ownership and documented business relationships.
- Aggregate market trends, product changes, and disclosure patterns.
- Publication timestamps, version histories, and public document relationships.
- Aggregated statistics that do not expose or reconstruct private individuals.

Do not infer a person's home, routine, precise location, identity, associations, health, or other sensitive traits from metadata. Do not join datasets to create individual dossiers or enable re-identification.

### 2.3 Corporate Accountability Research

Support documented investigations into organizational practices:

- Compare privacy notices, terms, and actual public product descriptions over time.
- Map documented data-sharing and commercial relationships at the organization level.
- Record claims made by companies and compare them with primary-source evidence.
- Track complaints, enforcement actions, settlements, court findings, and company responses.
- Distinguish allegations, reported claims, regulator findings, court findings, and verified facts.

Every public report must include evidence links, dates, methodology, limitations, confidence, and a right-of-reply process where practical.

### 2.4 Data Rights Monitor

Provide educational and practical tools for people seeking to understand and exercise applicable data rights:

- Explain access, correction, deletion, portability, and opt-out rights by jurisdiction.
- Generate user-reviewed request templates and track user-authorized request status.
- Maintain a directory of broker privacy pages and opt-out procedures.
- Explain eligibility thresholds, exemptions, identity verification requirements, and response windows without promising a result.
- Keep personal request records private and separate from public investigations.

The platform must not submit requests, impersonate people, or disclose personal information without the individual's explicit authorization.

### 2.5 Licensed Dataset Audit Lab

Support independent audits using commercial data only when acquisition and use are lawful and contractually authorized.

Before purchase, upload, or processing, record:

- Vendor and dataset identity.
- Contract, licence, permitted purpose, redistribution restrictions, retention terms, and deletion obligations.
- Data categories and sensitivity assessment.
- Geographic and population coverage.
- Provenance, collection methods if disclosed, and known limitations.
- Approval owner, review date, and permitted users.
- Secure storage, access controls, retention schedule, and deletion evidence.

No dataset is to be purchased or subscribed to automatically. No personal or sensitive dataset may be acquired until a documented legal, privacy, security, and procurement review approves the specific use.

### 2.6 Evidence Archive

Preserve a tamper-evident record of source material and research decisions:

- Original source URL or provider reference.
- Retrieval timestamp and source publication timestamp when available.
- Cryptographic content hash where technically appropriate.
- Archived source or permitted excerpt, respecting copyright and licence terms.
- Analyst notes, transformations, and derived outputs.
- Verification history, corrections, and reviewer identity.
- Public/private classification and retention/deletion schedule.

A hash proves that a stored file has not changed since hashing; it does not prove that the source was true or authentic.

### 2.7 Legislative and Public Policy Division

Develop and advocate for reforms based on documented evidence, public consultation, and legal review.

Potential policy areas:

- Clear definitions and registration or disclosure requirements for covered data brokers.
- Disclosure of categories and sources of collected data, recipient categories, and retention practices.
- Practical access, correction, deletion, and opt-out mechanisms.
- Stronger protections for sensitive data and precise location information.
- Restrictions on undisclosed onward transfers and incompatible secondary uses.
- Independent audits, regulator access, and meaningful enforcement.
- Notice and redress when data is exposed or unlawfully transferred.
- Anti-retaliation protections for good-faith reporting and lawful public-interest research.
- Clear exemptions and safeguards for journalism, research, security, public records, and other legitimate uses.

These are policy options for analysis, not a statement that every proposal is legally necessary or constitutionally valid. Counsel must review draft language before introduction or publication as a model bill.

## 3. Source and acquisition policy

Use a tiered source model:

1. **Tier A — Public primary sources:** official filings, statutes, regulations, court records, regulator notices, public company disclosures, and government datasets.
2. **Tier B — Public secondary sources:** reputable reporting, academic studies, nonprofit research, and documented industry analysis.
3. **Tier C — Licensed commercial sources:** datasets and market products acquired under reviewed contracts for a specific approved purpose.
4. **Tier D — User-submitted evidence:** accepted only with clear provenance, consent/authority checks, malware scanning, and restricted access.

Publicly accessible does not mean unrestricted. Before collection or reuse, check copyright, database rights where applicable, privacy law, terms of service, robots.txt where relevant, rate limits, and contractual restrictions. Do not bypass authentication, paywalls, technical controls, or access restrictions.

Do not scrape private accounts, buy leaked datasets, use stolen credentials, obtain intercepted communications, or use data whose provenance is materially unclear.

## 4. Core system architecture

The initial architecture should extend the existing GhostCorp backend rather than create a replacement project.

Proposed bounded modules:

- `source_registry`: source identity, category, terms, licence, access mode, review and expiry.
- `organization_registry`: companies, agencies, brokers, subsidiaries, and verified relationships.
- `dataset_registry`: dataset descriptions, sensitivity, provenance, licence, permitted purpose, and retention.
- `observation_ingest`: controlled import of public and licensed records with validation and deduplication.
- `provenance_ledger`: source references, timestamps, hashes, transformations, and review history.
- `market_monitor`: scheduled checks of approved public sources with rate limits and change detection.
- `rights_directory`: jurisdiction-specific rights explanations and broker request links.
- `case_workspace`: private research cases, evidence references, claims, counterclaims, and review.
- `publication_review`: legal/privacy review, factual verification, right of reply, correction and takedown process.
- `policy_lab`: legislation versions, citations, stakeholder comments, impact analysis, and bill tracking.
- `audit_events`: immutable or append-only records for access, imports, exports, approvals, and administrative actions.

All modules must have explicit ownership, API contracts, migrations, tests, access policies, and operational status. Avoid premature microservices. Begin with the current FastAPI and SQLite foundation, then evaluate existing persistence and hosting plans before any migration.

## 5. Governance and safety controls

- Default to organization-level and aggregate analysis.
- Do not create person-search, facial-recognition, location-tracking, or individual profiling features.
- Apply data minimization, purpose limitation, retention limits, and deletion workflows.
- Separate public research from private consumer request records.
- Require least-privilege access, owner approval for licensed-data intake, and logged exports.
- Encrypt sensitive data in transit and at rest where supported; never place secrets in source code or public logs.
- Quarantine and inspect user-submitted files; never execute uploaded content.
- Require human review before publishing allegations or naming individuals.
- Provide correction, dispute, and removal channels.
- Keep an auditable record of methodology changes and corrections.
- Fail closed when source permission, licence, provenance, or authority is unclear.

## 6. Delivery phases and acceptance gates

### Phase 0 — Governance and source foundation

Deliver:
- Source policy and source registry schema.
- Data classification and retention schedule.
- Threat model and privacy impact assessment template.
- Research methodology and evidence standards.
- Jurisdiction matrix for Indiana and federal U.S. law.

Acceptance:
- Every source has a recorded access basis and review status.
- Unknown or disallowed sources cannot be ingested.
- No personal dataset is acquired or processed by default.
- Tests cover access control, provenance, retention, and rejection paths.

### Phase 1 — Public market observatory

Deliver:
- Public-company and organization registry.
- Public filings and enforcement-action source adapters.
- Change detection and citation-backed research views.
- Organization-level data-flow relationship map.

Acceptance:
- Every fact is traceable to a primary source or explicitly labelled secondary source.
- Source timestamps and collection timestamps are distinct.
- Rate limits and provider failures are handled safely.
- Reports distinguish facts, allegations, analysis, and unknowns.

### Phase 2 — Data rights and consumer tools

Deliver:
- Jurisdiction-aware rights directory.
- Broker request link catalogue.
- User-controlled request templates and private status tracking.
- Clear explanation of exemptions and eligibility.

Acceptance:
- Templates are reviewed for the applicable jurisdiction.
- No request is sent without explicit user action and authorization.
- Private request details never enter public reports.

### Phase 3 — Licensed dataset audit lab

Deliver:
- Vendor and contract registry.
- Dataset intake review and sensitivity classification.
- Secure, isolated audit environment.
- Reproducible aggregate analysis and deletion workflow.

Acceptance:
- Legal, privacy, security, and procurement approvals exist before acquisition.
- Licence restrictions are machine-readable where practical and visible to reviewers.
- Re-identification and sensitive inference tests are part of the review.
- Deletion obligations can be evidenced.

### Phase 4 — Investigations and publication

Deliver:
- Case workspace and evidence ledger.
- Claim verification and counter-evidence workflow.
- Independent review and right-of-reply process.
- Public report publishing and corrections register.

Acceptance:
- No publication bypasses human review.
- Every material claim has evidence and a confidence label.
- Allegations are clearly distinguished from findings.
- Corrections remain visible and linked to the original report.

### Phase 5 — Legislative advocacy

Deliver:
- Indiana and federal legal research.
- Model bill options and section-by-section commentary.
- Stakeholder consultation and public feedback process.
- Legislator briefing materials and bill tracking.

Acceptance:
- Draft language has qualified legal review.
- Claims about current law cite primary authorities.
- Policy recommendations disclose trade-offs, costs, exemptions, and enforcement implications.
- Advocacy communications are transparent about GhostCorp's role and funding.

## 7. Initial legal research workstream

Start with Indiana and federal U.S. law, then expand to other jurisdictions only after the initial legal matrix is verified.

Research and track:
- Indiana Consumer Data Protection Act and related Indiana privacy, consumer protection, public records, and breach-notification laws.
- Federal Trade Commission Act and FTC data-broker enforcement.
- Fair Credit Reporting Act applicability to consumer-reporting activities.
- Gramm-Leach-Bliley Act and other sector-specific regimes where relevant.
- Children's Online Privacy Protection Act where relevant.
- Federal rules concerning sensitive personal data and covered data transactions.
- State data-broker registration and deletion regimes, including California and Vermont, with current status checked against official sources.

Do not assume a business is a data broker, a dataset is personal data, or a transaction is covered without applying the statutory definitions and exemptions.

## 8. First engineering slice

The first code change should be deliberately narrow:

1. Add source and organization registry models with explicit review state.
2. Add owner-only read/write APIs and audit events using existing GhostCorp authentication and audit patterns.
3. Add a public-source import boundary that accepts only approved source records and records provenance.
4. Add tests for malformed URLs, private-network destinations, duplicate records, permission failures, retention fields, and audit completeness.
5. Add documentation and truthful status tracking.

Do not begin with commercial dataset purchasing, unrestricted scraping, person-level profiles, or automated publication.

## 9. Non-goals

The system will not:
- Conduct unauthorized surveillance or access private systems.
- Identify or track private individuals from metadata.
- Buy leaked, stolen, or unlawfully obtained data.
- Bypass licences, paywalls, authentication, or technical controls.
- Make accusations based solely on automated scores or correlations.
- Present itself as a regulator, law-enforcement agency, or legal authority.
- Claim that a proposed law is enacted or that a feature is deployed without evidence.

## 10. Definition of operational

A feature is operational only when its code exists in the canonical repository, relevant tests pass, access controls and audit behavior are verified, and any required deployment is independently confirmed. A design document, mock, catalogue entry, or passing unit test alone is not proof of production operation.

## 11. Public blank-form library and private filing separation

GhostCorp may generate and publish reusable blank forms from government form documents only when the source is lawfully public or GhostCorp has explicit authority to reproduce and redistribute the form. The system must never use a private person's completed application, filing, correspondence, or case record as a source for a public template.

Maintain two separately controlled storage domains:

### 11.1 Private filing vault

Store user-specific originals, completed forms, supporting evidence, identity documents, signatures, case numbers, correspondence, receipts, and submission status in a private, tenant-scoped vault.

Required controls:
- Private by default, encrypted in transit and at rest where supported.
- Strict per-user and per-case authorization, with least-privilege staff and agent access.
- No indexing into the public search catalogue, public embeddings, public caches, or public analytics.
- No use for model training or unrelated personalization.
- Explicit user authorization before an agent reads, edits, exports, or submits a filing.
- Retention and deletion controls, with legal holds handled separately and transparently.
- Access and export audit events.
- Malware scanning and quarantine for uploaded files.

### 11.2 Public blank-form library

Publish only reusable templates whose publication rights and source have been verified. A public template must be generated from an official blank form or another authorized public source, not by merely redacting a private completed record.

Required controls:
- Preserve the official source URL, issuing agency, form identifier, jurisdiction, version, retrieval date, and licence or reuse basis.
- Remove personal entries only when transforming an authorized public form that was itself distributed with example or pre-filled content; never assume redaction alone grants redistribution rights.
- Remove hidden or residual content, including PDF metadata, annotations, form values, attachments, embedded files, OCR text layers, thumbnails, and revision remnants.
- Validate that no personal data, signatures, case identifiers, or private correspondence remain.
- Compare layout, instructions, field labels, checkboxes, and required disclosures against the authorized source.
- Label recreated copies as unofficial reproductions unless official status is verified; link to the authoritative agency version.
- Track version changes and withdraw or mark superseded forms when the issuing agency changes them.
- Require automated privacy scanning plus human review before first publication or when a conversion is uncertain.

### 11.3 Publication gate and separation tests

A file cannot move from the private filing vault to the public library through a normal user or agent workflow. Public publication requires a separately sourced authorized template and a publication review record.

Acceptance tests must verify:
- Private files and metadata never appear in public search, APIs, exports, or caches.
- Public templates contain no user-specific values or hidden PDF content.
- Tenant A cannot access Tenant B's documents.
- Public conversion fails closed when source rights or provenance are unclear.
- A completed private filing cannot be selected as an input to public template generation.
- Deleting a private filing does not delete or alter an independently sourced public template.
- Public corrections and withdrawals do not modify private filing originals.


## 12. Global disclosure and all-domain observatory

GhostCorp Watchdog is intended to grow beyond commercial data markets into a broad, cross-disciplinary public-interest observatory. Its subject catalogue may cover any field that materially affects human life, public safety, rights, scientific progress, the environment, economies, institutions, or the exercise of public and private power. The catalogue is open-ended: new domains may be added through documented scope review rather than being excluded because they are unfamiliar or emerging.

### 12.1 Domain catalogue

Initial domains include, but are not limited to:

- **Warfare and defense:** military policy, budgets, procurement, research programs, arms transfers, autonomous systems, military AI, conflict impacts, international humanitarian law, and documented treaty compliance.
- **Chemical and biological research:** chemical safety, toxicology, biological research, pathogens, laboratory oversight, biosafety, biosecurity, public-health preparedness, historical programs, and treaty or regulatory compliance.
- **Surveillance and tracking:** facial and voice recognition, location-data markets, mobile and carrier metadata, biometrics, public camera systems, automated monitoring, data brokers, and the legal and social impacts of mass-surveillance programs.
- **Science and emerging technology:** space, nuclear science, energy, AI, robotics, genetics, neuroscience, nanotechnology, computing, materials science, and other emerging disciplines.
- **Government and intelligence oversight:** classified-program oversight, public budgets, intelligence and security institutions, procurement, regulatory decisions, public-records restrictions, audits, and documented accountability findings.
- **Corporate and financial systems:** ownership, supply chains, data markets, lobbying, contracts, capital flows, labor practices, environmental disclosures, and institutional influence.
- **Health and human welfare:** medicine, pharmaceuticals, public-health policy, food systems, occupational safety, pollution, and population-level outcomes.
- **Environment and infrastructure:** climate, water, energy, transport, communications, resource extraction, disaster response, resilience, and public infrastructure governance.
- **Human rights and social conditions:** civil liberties, discrimination, forced labor, displacement, censorship, detention, privacy, and documented abuses.
- **Additional and emerging domains:** any other field approved through the same evidence, legal, privacy, and safety review.

### 12.2 Disclosure and evidence model

For each subject, the observatory should distinguish:

- Publicly disclosed and independently verified information.
- Officially classified or legally restricted information described through lawful public oversight records.
- Non-public information lawfully released through public-records processes, court proceedings, regulators, audits, or protected reporting channels.
- Reputable secondary reporting and research that still requires attribution and corroboration.
- Unverified claims, unknowns, and unresolved questions.

The system must not treat secrecy, classification, redaction, or lack of disclosure as proof of illegality. It should document the stated legal basis for withholding where available, the oversight process, evidence of compliance or non-compliance, and competing explanations. It must distinguish an absence of evidence from evidence of absence.

### 12.3 High-risk domain safeguards

Research may document the existence, history, policy, funding, governance, safety, effects, and oversight of dangerous technologies. The platform must not turn this research into operational instructions that enable harm.

In particular:

- **Warfare:** analyze public policy, procurement, history, humanitarian impact, arms control, and oversight. Do not provide attack planning, targeting, weapon construction, or tactical instructions.
- **Chemical and biological subjects:** analyze safety standards, public-health risks, historical incidents, governance, prevention, and treaty compliance. Do not provide agent synthesis, pathogen engineering, dispersal, weaponization, or optimization instructions.
- **Surveillance and tracking:** assess systems, vendors, laws, contracts, aggregate impacts, accuracy, retention, and oversight. Do not identify, locate, follow, or build dossiers on private people; do not enable covert monitoring or unauthorized camera, device, or network access.
- **Cyber and infrastructure:** study public vulnerabilities, defensive controls, incident reporting, resilience, and authorized assessments. Do not exploit systems, bypass access controls, disrupt services, or provide instructions to compromise critical infrastructure.
- **Human-subject and sensitive research:** apply consent, privacy, data minimization, ethics review, and restrictions on sensitive inference. Do not infer or expose private traits or identities from indirect data.

### 12.4 Research workflow for every domain

Each domain must have:
1. A defined public-interest question and scope.
2. A jurisdiction and applicable legal or treaty framework.
3. A source registry with provenance, access basis, licence, collection method, and freshness.
4. A risk classification covering privacy, safety, dual-use potential, and potential harm.
5. A methodology that separates facts, attributed claims, analysis, and uncertainty.
6. Independent corroboration and counter-evidence review for material claims.
7. Human review appropriate to the risk before publication or referral.
8. A corrections, right-of-reply, and source-protection process.
9. A retention and access policy proportionate to the sensitivity of the material.
10. A clear status showing whether the work is proposed, in progress, verified, published, or blocked.

### 12.5 Open-ended capability registry

Maintain a versioned domain and capability registry rather than a fixed list presented as exhaustive. Each entry should include its purpose, subdomains, permitted sources, prohibited activities, jurisdictional considerations, risk tier, required expertise, validation criteria, owner, and implementation status. New domains may be proposed at any time, but ingestion and publication remain subject to the safeguards above.

### 12.6 Acceptance tests

- The catalogue supports new domains without weakening common governance controls.
- Each high-risk domain has documented dual-use and privacy safeguards before ingestion workflows are enabled.
- Public reports distinguish verified disclosures, attributed reporting, allegations, and unknowns.
- No workflow supports private-person tracking, covert surveillance, weaponization, pathogen engineering, or unauthorized system access.
- Classified or restricted material is not solicited or accepted through ordinary upload channels.
- Every published claim has traceable sources, a review record, and a correction path.
- Domain coverage is not represented as complete merely because a catalogue entry exists.


## 13. Social conditioning and public awareness

GhostCorp Watchdog links to the dedicated [Social Conditioning and Public Awareness Observatory](SOCIAL-CONDITIONING-OBSERVATORY.md). The observatory examines how public narratives, markets, institutions, technologies, and social norms shape everyday choices, using evidence classification, counter-evidence, alternative explanations, transparent funding disclosures, and practical alternatives. It must not create ideological or psychological profiles, infer coordinated manipulation without evidence, or replace public inquiry with persuasion.
