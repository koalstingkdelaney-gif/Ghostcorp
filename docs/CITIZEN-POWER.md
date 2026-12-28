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
