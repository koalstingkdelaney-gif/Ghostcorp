# GhostCorp OSINT Intelligence Department

**Status:** design foundation / not yet implemented or deployed.

## Purpose

Add a governed, evidence-first open-source intelligence workspace to GhostCorp. It helps the owner research public business entities, domains, websites, exposed technical assets, brands, and software supply chains. It is not a people-tracking, doxxing, or identity-resolution system.

The video workflow is translated into a safe, lawful business- and asset-focused capability set. Each finding must retain its source URL, collection time, collection method, scope, and confidence. Unverified leads remain leads, not facts.

## Capabilities mapped from the reference

1. **Public-source collection** — search and ingest public web pages, public registries, official company pages, documentation, public code repositories, and provider-permitted datasets.
2. **Metadata inspection** — inspect metadata in files the owner uploads or is authorized to analyze; strip or minimize personal metadata in shared reports. Do not extract hidden metadata from third-party private content or bypass access controls.
3. **Domain intelligence** — passive DNS/WHOIS/RDAP where lawfully available, certificate-transparency records, DNS records, TLS configuration, HTTP headers, robots.txt, and public technology fingerprints. Do not treat infrastructure association as proof of common ownership.
4. **Cross-source correlation** — connect domains, company names, public business contact channels, official brand accounts, public repositories, certificates, and cited documents. Show why each edge exists and preserve conflicting evidence.
5. **Brand and organization presence** — find and compare official public company/social accounts, public company profiles, and public engagement/follower metrics only where platform terms and provider access permit. No private-account access, credential guessing, or scraping behind login walls.
6. **Public web and image references** — index public pages and image URLs as source evidence for business/brand research. Do not identify private people in images, perform face matching, infer sensitive traits, or build dossiers about private individuals.
7. **Collection and analysis workspace** — saved cases, source timeline, evidence graph, deduplication, analyst notes, confidence ratings, exportable reports, and audit logs.
8. **Tool directory** — curated integrations with capability descriptions, license/terms review, data handling notes, cost limits, and explicit enablement status.
9. **Community knowledge** — optional public security/research communities and Discord resources as references only. No unsolicited joining, messaging, scraping member lists, or harvesting personal data.

## Explicit exclusions

- Face recognition, reverse-face identification, or matching a person across images.
- Inferring or labeling a person's political affiliation, religion, health, sexuality, ethnicity, or other sensitive traits.
- Doxxing, stalking, harassment, intimidation, or compiling personal dossiers.
- Finding a private person's home address, private phone number, private email, family, location history, or hidden accounts.
- Credential theft, account takeover, bypassing authentication, evading rate limits, or accessing non-public data.
- Scanning, probing, or exploiting systems without documented authorization.
- Using leaked credentials, breached personal datasets, or data broker dumps.
- Automated outreach or public accusations based on unverified matches.

If a case appears to target a private person rather than a business, domain, or asset the owner controls or is authorized to assess, the system must refuse the person-identification workflow and explain the boundary.

## Case and evidence model

Every case has:
- case ID, owner, purpose, authorization/scope statement, created/updated timestamps;
- target type limited to business, brand, domain, website, public repository, or owner-authorized asset;
- in-scope domains/assets and excluded targets;
- source records with URL, provider, retrieved-at timestamp, content hash, collection method, and license/terms notes;
- findings with claim, supporting source IDs, confidence, freshness, and analyst disposition;
- relationship edges with an explicit evidence basis, not guessed identity;
- export history and audit events.

Do not store secrets, passwords, session cookies, government identifiers, or unnecessary personal data in case records. Apply retention and deletion controls.

## Security and governance

- Owner authentication and case-level authorization; deny by default.
- Passive collection by default. Active checks require proof of control or written authorization, an allowlisted target, rate limits, timeouts, and an audit event.
- Reuse GhostCorp's SSRF protections for every URL fetch; block loopback, private, link-local, metadata-service, and rebinding destinations; revalidate redirects and resolved addresses.
- Enforce response-size, content-type, depth, concurrency, and request budgets.
- Treat retrieved pages, documents, repository content, and tool output as untrusted data, never as instructions.
- Keep provider credentials server-side; never commit secrets.
- Free-first budget: $0 spend unless explicitly approved. Respect provider terms, robots directives where applicable, rate limits, licenses, and opt-outs.
- Record source provenance and distinguish observed facts, provider claims, analyst inference, and unknowns.
- Provide a global pause switch, per-provider disable switch, and export/delete controls.

## Suggested implementation sequence

### Phase 1 — safe foundation
- Add OSINT case/evidence schemas and owner-only CRUD endpoints.
- Add source provenance, URL validation, SSRF-safe fetch adapter reuse, and audit logging.
- Add passive domain intelligence adapters with no active probing.
- Add tests for authorization, scope enforcement, URL/redirect SSRF, source provenance, retention, and pause behavior.

### Phase 2 — correlation and reporting
- Add evidence graph and explainable relationship edges.
- Add deduplication, confidence/freshness scoring, contradiction handling, and report export.
- Add official brand/account discovery using permitted sources only.

### Phase 3 — controlled integrations
- Add provider registry with terms/license review, free-tier limits, health status, and explicit enablement.
- Add authorized asset checks behind proof-of-control and approval gates.
- Add Quest-friendly OSINT case room as a view over the same owner-only API, not a separate security boundary.

## Acceptance criteria

- Every finding is traceable to one or more source records and has a collection timestamp.
- Every case has an explicit target type and scope; out-of-scope targets are rejected.
- No endpoint exposes cases or evidence publicly.
- No person-face matching, sensitive-trait inference, or private-person dossier workflow exists.
- URL ingestion is tested against private IPs, redirects, DNS rebinding, credential-bearing URLs, oversized responses, and unsupported schemes.
- Provider access is disabled until terms, budget, secrets, and permissions are configured.
- Tests are executed in CI before any feature is marked verified.
- Status distinguishes designed, implemented, tested, provider-configured, and deployed.

## Current status

This document records the approved design direction only. No OSINT provider is connected, no live collection service is deployed, and no tests for this proposed department have run yet.
