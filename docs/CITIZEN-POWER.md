# GhostCorp Citizen Power

**Status:** PROPOSED / DESIGN BASELINE  
**Repository:** GhostCorp  
**Branch:** feature/watchdog-data-rights-foundation

## 1. Mission

GhostCorp Citizen Power is a nonpartisan civic-access and public-accountability platform. It helps people understand public institutions, access public information, participate in public decisions, monitor public spending and commitments, and use lawful complaint, appeal, and oversight processes.

The platform does not replace elected institutions, courts, regulators, journalists, advocacy groups, or public agencies. It does not claim authority to compel government action. It makes existing rights and accountability mechanisms easier to discover, use, document, and evaluate, and supports lawful proposals to improve them.

Core principle: public power must be explainable, reviewable, and accountable to the people affected by it.

## 2. Product capabilities

### 2.1 Public information access
- Search official government websites, public records portals, public meeting archives, budgets, contracts, procurement awards, policies, reports, and legislative materials.
- Identify the correct agency and applicable access law.
- Draft jurisdiction-specific records requests using the user's stated scope.
- Track request acknowledgements, deadlines, fees, responses, partial releases, denials, and appeals.
- Preserve original source links, downloaded records, retrieval timestamps, and document hashes.
- Explain exemptions and distinguish public records from protected or confidential records.

### 2.2 Government decision transparency
- Index public agendas, minutes, ordinances, rules, notices, hearings, and consultation periods.
- Summarize decisions with citations to primary documents.
- Track proposals through committee, hearing, vote, adoption, and implementation where public records support those statuses.
- Provide calendars and alerts for public participation opportunities.
- Preserve the difference between a proposal, a vote, an adopted rule, and an implemented policy.

### 2.3 Public spending and procurement observatory
- Ingest published budgets, appropriations, contracts, grants, bids, amendments, vendor disclosures, and audit reports.
- Normalize agency, vendor, contract value, dates, funding source, scope, and procurement identifiers when available.
- Compare planned budgets with published expenditures and project milestones where data supports comparison.
- Flag anomalies or missing disclosures for human review; never label an anomaly as fraud without verified evidence.
- Link every displayed figure to its source and disclose missing or incompatible data.

### 2.4 Public commitments and service performance
- Track official service standards, published project goals, public commitments, and reported progress.
- Show source-backed timelines, status changes, responsible agencies, and unanswered questions.
- Let residents submit corrections or additional public evidence.
- Label estimates, incomplete datasets, disputed claims, and unverified submissions clearly.

### 2.5 Citizen casework and administrative navigation
- Explain available administrative routes for complaints, appeals, ombudsman referrals, public-access complaints, inspectors general, regulators, and courts.
- Generate drafts from user-provided facts and official instructions.
- Maintain private case files, evidence, deadlines, receipts, and correspondence.
- Require user review and explicit authorization before submitting any request, complaint, appeal, petition, or other filing.
- Never impersonate a resident, fabricate evidence, or submit legal declarations without the required authorization.

### 2.6 Public participation
- Explain how to attend or comment at public meetings.
- Find official petition and consultation processes.
- Help users prepare concise, evidence-based public comments.
- Provide accessible explanations of proposed policies and documented arguments on different sides.
- Support transparent, lawful civic coalitions without deceptive identities, fake grassroots activity, spam, intimidation, or harassment.

### 2.7 Legislative and policy reform
- Maintain a public proposal library with problem statements, draft language, evidence, costs, trade-offs, implementation options, and legal review status.
- Track public bills, amendments, hearings, votes, and enacted text using official sources.
- Support public consultation and transparent disclosure of GhostCorp's role and funding.
- Distinguish advocacy proposals from current law.

## 3. Citizen Power dashboard

The main dashboard should include:
- Search public records and government documents.
- Track my requests and appeals.
- Upcoming public meetings and comment deadlines.
- Government spending and contract explorer.
- Legislative and policy tracker.
- Public commitments and project status.
- Report a public-service issue or submit public evidence.
- Learn my rights and find the responsible agency.

Public information must remain accessible without unnecessary account creation. Personal case management requires a private account and strict access controls.

## 4. AI Hive responsibilities

Specialized agents may:
- Discover official sources and identify responsible agencies.
- Extract and classify public documents.
- Summarize records with citations and quoted passages where appropriate.
- Compare versions of policies, budgets, contracts, and reports.
- Draft records requests, public comments, and complaint templates.
- Calculate dates from verified statutory or agency rules, with jurisdiction and assumptions displayed.
- Detect missing fields, inconsistent totals, unusual changes, and broken public links.
- Translate public information and support accessibility.
- Prepare evidence packets and timelines for human review.

AI agents must not:
- Invent misconduct or assert guilt from correlations.
- Impersonate constituents, officials, journalists, or organizations.
- Create fake public support, fake comments, or fake identities.
- Threaten, harass, dox, or target officials or private individuals.
- Bypass access controls or obtain confidential records unlawfully.
- Automatically file legal complaints, appeals, declarations, or petitions without explicit user approval.

## 5. Evidence and publication standards

Every public claim must include:
- Primary-source citation where available.
- Source agency, publication date, retrieval date, and jurisdiction.
- Clear claim type: verified fact, official allegation, third-party allegation, analysis, estimate, or unresolved question.
- Methodology and calculation details for derived figures.
- Known limitations, missing data, and relevant corrections.
- A correction and right-of-reply channel where practical.

Public submissions are unverified until reviewed. Keep the original source separate from AI-generated summaries and derived analysis. Do not publish personal data that is not necessary and legally appropriate for the public-interest purpose.

## 6. Privacy and security

- Keep private user case files separate from the public document index and public analytics.
- Apply tenant isolation, least privilege, encryption, retention limits, and access logs.
- Do not expose requesters' identity or contact details in public dashboards.
- Redact personal information from public evidence copies where required and legally permitted.
- Preserve source originals in restricted evidence storage where lawful.
- Require human review before publishing allegations naming identifiable people.
- Provide export and deletion controls subject to applicable retention and legal obligations.

## 7. Jurisdiction model

The system must use jurisdiction-specific rules and must not treat one country's public-records law as universal.

Initial U.S. scope:
- Federal FOIA applies to federal executive-branch agencies, not state/local governments, Congress, or federal courts.
- State and local public-records and open-meetings laws require separate jurisdiction profiles.
- Indiana starting profile: Access to Public Records Act (IC 5-14-3), Open Door Law (IC 5-14-1.5), and Indiana Public Access Counselor procedures.
- Indiana Public Access Counselor formal complaint workflows must display applicable subject-matter and filing deadlines, and explain the limits of advisory authority.
- Court proceedings and litigation are separate routes; the platform must not promise a complaint will compel disclosure or resolve a dispute.

For each jurisdiction, store:
- Official law and regulator/oversight source links.
- Covered entities and records.
- Exemptions and appeal routes.
- Required form or submission channel.
- Fees, response periods, filing deadlines, and last legal-review date.
- Whether legal review is required before generating guidance.

## 8. Proposed backend modules

- `civic_jurisdiction_registry`
- `government_agency_registry`
- `public_source_catalogue`
- `public_records_search`
- `records_request_manager`
- `appeal_and_complaint_navigator`
- `public_meeting_calendar`
- `legislation_tracker`
- `public_spending_observatory`
- `contract_and_grant_registry`
- `public_commitment_tracker`
- `citizen_case_vault`
- `evidence_provenance_ledger`
- `public_submission_review`
- `correction_and_right_of_reply`
- `civic_audit_events`

Extend the existing FastAPI backend and its authentication, audit, job, and storage patterns. Do not create a replacement project or premature microservices.

## 9. Delivery plan

### Phase 0 — Indiana and federal foundation
- Verify official public-records and open-meetings sources.
- Build jurisdiction and agency registry.
- Publish rights explanations and source citations.
- Create a private request tracker and records-request drafting workflow.

Acceptance: every legal explanation has an official source, jurisdiction, review date, and visible limitations.

### Phase 1 — Public document access
- Connect official public document repositories and feeds.
- Search, OCR, classify, translate, and cite documents.
- Maintain source provenance and public/private separation.

Acceptance: public search never exposes private case files or user-submitted private documents.

### Phase 2 — Citizen casework
- Add request, acknowledgement, response, denial, appeal, and deadline tracking.
- Require explicit user approval for each submission.
- Add exportable evidence packets.

Acceptance: no legal filing is sent without user review, authorization, and a stored receipt or a clear submission failure state.

### Phase 3 — Spending and decision transparency
- Ingest published budgets, contracts, grants, minutes, and legislation.
- Add traceable comparisons and human-reviewed anomaly flags.

Acceptance: all financial figures and status claims link to source records and disclose gaps.

### Phase 4 — Public participation and policy lab
- Add meeting calendars, consultation notices, comment drafting, petition guidance, and bill tracking.
- Publish transparent model policy proposals and impact notes.

Acceptance: no fake participation, hidden sponsorship, or automated mass-comment campaigns.

### Phase 5 — Multi-jurisdiction expansion
- Add state, municipal, national, and international legal profiles.
- Localize languages, forms, deadlines, and official submission connectors.

Acceptance: each jurisdiction is reviewed independently before its guidance or automated workflow is enabled.

## 10. Definition of success

Measure:
- Time required to find the correct public record or agency.
- Percentage of documents with verified source and version metadata.
- User success in preparing complete requests.
- Request acknowledgement and response tracking completeness.
- Accessibility and translation coverage.
- Accuracy of spending and contract data.
- Corrections and disputes resolved transparently.
- Public participation opportunities surfaced and accessed.

Do not measure success by harassment, threats, partisan outcomes, unverified accusations, or pressure against individual officials.

## 11. Operational status

This is a proposed product specification. No feature is considered operational until code, tests, access controls, source validation, and any required deployment are verified. GhostCorp Citizen Power is a civic tool for lawful public accountability, not an authority that can compel government action.

## 12. Independent investigations and protected disclosures

GhostCorp Citizen Power should support rigorous, evidence-led scrutiny of government conduct, including matters that are not voluntarily disclosed. It must distinguish legitimate secrecy (for example, protected personal information, active investigations, security-sensitive material, or legally classified information) from unlawful concealment, improper withholding, conflicts of interest, waste, abuse, or misconduct. Secrecy alone is not proof of wrongdoing.

### 12.1 Lawful investigative sources
- Public records and lawful records-request releases.
- Inspector general reports, audits, court filings, regulator findings, legislative oversight records, and public procurement material.
- Official whistleblower and protected-disclosure channels.
- Voluntarily supplied documents from sources who have authority to disclose them or are using a legally protected reporting channel.
- Reputable journalism and public-interest research, with attribution and independent corroboration where possible.
- Publicly accessible datasets and licensed material with documented provenance and permitted use.

Do not hack government systems, steal credentials, intercept communications, bypass access controls, purchase stolen records, or solicit unauthorized classified or restricted material. If a source offers potentially classified, privileged, or unlawfully obtained material, do not ingest or redistribute it automatically; quarantine access, avoid unnecessary copying, and refer the source to qualified legal counsel or an appropriate protected reporting channel.

### 12.2 Secure source intake
Provide a protected-disclosure intake path that:
- Explains that GhostCorp is not a government whistleblower authority, lawyer, or guaranteed anonymous dropbox.
- Warns sources not to submit classified, privileged, or unlawfully accessed material through ordinary upload channels.
- Collects only the minimum information needed to assess a report.
- Separates source identity and contact details from the investigative evidence workspace.
- Uses encryption, restricted access, access logging, retention limits, and a documented incident-response process.
- Allows a source to request contact through a safe method without promising anonymity or immunity.
- Offers links to relevant official whistleblower offices, inspectors general, regulators, ombudsman offices, or legal-support resources by jurisdiction.

### 12.3 Investigation workflow
1. Record the allegation as an allegation, not a finding.
2. Identify the jurisdiction, agency, conduct, date range, and potential oversight authority.
3. Preserve the original submission and provenance in restricted storage.
4. Assess authenticity, chain of custody, completeness, and potential legal restrictions.
5. Seek independent corroboration from lawful sources.
6. Identify exculpatory evidence, alternative explanations, and missing context.
7. Request comment or response from the relevant institution when safe and appropriate.
8. Obtain legal, privacy, and editorial review before publication or referral.
9. Publish only substantiated, necessary information, with clear labels for findings, allegations, uncertainty, and limitations.
10. Maintain corrections, response statements, and appeal records.

### 12.4 No automated verdicts
AI may find inconsistencies, map relationships, compare statements with records, summarize evidence, and recommend questions for human review. It must not declare a person guilty, label an official corrupt, or publish an accusation based solely on a model score, correlation, anonymous allegation, or unverified file.

### 12.5 Oversight and accountability directory
Maintain jurisdiction-specific, verified directories for:
- Inspectors general and audit institutions.
- Public-access counselors and information commissioners.
- Ombudsman offices.
- Anti-corruption and ethics commissions.
- Data-protection and civil-rights regulators.
- Legislative oversight committees.
- Courts and administrative appeal bodies.
- Official whistleblower protection offices.

For each channel, record jurisdiction, remit, eligibility, submission method, confidentiality limits, deadlines, source links, and last verification date. Do not promise that a referral will trigger an investigation or protect a source.

### 12.6 Publication and source protection gate
Before public release, require independent human review of authenticity, public interest, privacy, legal restrictions, potential harm, source safety, right of reply, and whether redaction is sufficient. Do not reveal source identity, personal contact details, home addresses, private family information, or unrelated personal data. Keep source protection separate from any public-facing claim.

### 12.7 Acceptance tests
- Private source identity cannot be accessed through public search, exports, or ordinary analyst roles.
- Every access to protected source material is logged.
- Unverified allegations cannot be rendered as established facts.
- The system refuses to ingest prohibited material through normal public upload workflows.
- Publication cannot proceed without documented human review.
- Reports preserve contrary evidence and corrections.
- The jurisdiction directory clearly states confidentiality limits and does not promise immunity or anonymity.


## 13. Institution-First and Community Self-Governance Doctrine

### 13.1 Foundational principle

Public institutions exist to serve the people and communities from which public authority and public funding derive. The default relationship should not require residents to discover every service, repeatedly prove ordinary eligibility, chase routine disclosures, or navigate avoidable administrative barriers. Institutions should proactively explain their actions, publish information, deliver services, and seek the appropriate public authorization before actions for which law or democratic procedure requires it.

This doctrine is a policy and product direction, not a claim that every public action legally requires individual consent or that all collective institutions can be eliminated.

### 13.2 Institution-first duties

Citizen Power should support policy proposals and monitoring for institutions to:

- Publish budgets, contracts, procurement decisions, policies, performance measures, meeting materials, and legally disclosable decisions proactively in accessible formats.
- Notify affected people of material decisions, deadlines, rights, reasons, and appeal routes without requiring them to discover the information themselves.
- Proactively inform residents of public services and benefits for which they may qualify, while minimizing data collection and providing clear ways to decline optional contact or uses.
- Ask for public input, consultation, votes, or other authorization when required by law, charter, contract, or democratic process, and publish how that input was considered.
- Explain the legal authority, evidence, cost, alternatives, and expected effects behind significant decisions.
- Maintain auditable records showing compliance with legal duties, service standards, procurement rules, and public commitments.
- Publish service failures, missed commitments, corrections, and remediation plans.
- Provide accessible human assistance and non-digital routes so that people are not excluded by technology.

### 13.3 Community capacity and voluntary alternatives

Support communities and individuals who want to organize lawful alternatives or complementary services, including:

- Cooperatives, mutual-aid networks, community-owned services, and local associations.
- Community energy, broadband, transport, food, childcare, and other locally governed initiatives where lawful and feasible.
- Participatory budgeting, citizen assemblies, neighborhood councils, and public oversight boards.
- Open educational resources, independent research, local media, and community knowledge repositories.
- Transparent comparisons of public, nonprofit, cooperative, and private service models, including costs, accessibility, reliability, and accountability.

Citizen Power must not imply that essential services can be replaced without resources, expertise, safeguards, or continuity planning. It should help communities evaluate options and build capacity without coercing people to abandon services they rely on.

### 13.4 Authorization and consent boundaries

Distinguish clearly between:
- **Individual consent:** required where applicable for personal-data processing, optional participation, or other legally protected individual choices.
- **Collective public authorization:** elections, referenda, public hearings, legislative approval, budget processes, or other legally prescribed mechanisms.
- **Institutional authority:** powers lawfully delegated by constitutions, statutes, regulations, court orders, or valid local governance instruments.
- **Public accountability:** the continuing right to inspect, question, challenge, appeal, and seek independent review of institutional action.

The platform must not suggest that one individual can veto every lawful public decision, or that a private platform can itself grant or withdraw government authority. It should make the relevant authorization process visible and usable.

### 13.5 Proactive public-service interface

Proposed capabilities:
- A resident-controlled public-service inbox for notices, deadlines, consultations, and service updates.
- A public obligations register showing what each agency must disclose, deliver, explain, or review, with legal source and due date.
- A proactive eligibility information service using minimal data and user-controlled settings; no benefits application or sensitive disclosure is submitted without explicit user authorization.
- A public consultation and authorization tracker showing who requested input, the legal basis, the affected population, participation method, results, and institutional response.
- A community alternatives directory for cooperatives, public options, nonprofit services, and locally governed projects.
- An institution-to-public request register for formal consultations, public approvals, procurement notices, and other requests institutions make of residents.

### 13.6 Acceptance tests

- Publicly disclosable information can be published proactively without a resident first filing a records request, where the institution has the legal authority and duty to publish it.
- Service notices and eligibility information disclose their source, date, criteria, and limitations.
- Optional personal-data uses have clear consent and withdrawal paths where applicable.
- Public authorization workflows identify the actual legal decision-maker and do not misrepresent informal feedback as a binding vote.
- Residents can access core information and services without being forced to use a smartphone or create unnecessary accounts.
- Community alternatives are presented with evidence, trade-offs, and continuity risks rather than ideological assumptions.
- Institutions' public commitments, disclosure duties, and responses can be independently audited.


## 14. Social conditioning, public narratives, and everyday autonomy

Citizen Power links to the [Social Conditioning and Public Awareness Observatory](SOCIAL-CONDITIONING-OBSERVATORY.md), which examines how institutional practices, markets, media, technology, and social norms affect public understanding and everyday autonomy. Findings must be evidence-led, politically neutral, open to counter-evidence, and paired with practical alternatives and transition-impact analysis. The platform informs independent judgment; it does not direct citizens toward a prescribed ideology.
