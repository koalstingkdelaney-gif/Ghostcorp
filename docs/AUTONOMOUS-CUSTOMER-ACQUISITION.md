# Autonomous customer acquisition: first implementation milestone

## Status

Extends the existing GhostCorp lead scorer with cybersecurity and AI-agent
security service categories and explicitly typed public business signals.
It reuses the existing CRM pipeline; it does not create a second CRM.

## Supported service fit

- Cybersecurity Assessment
- AI Agent Security Review
- API Security Assessment
- Vulnerability Management
- Security Automation

Existing website and agency services remain supported.

## Evidence and scoring

Lead scores are prioritization hints only. A supplied email is not proof it
is verified, belongs to a decision maker, or permits marketing contact. A
source URL is provenance, not proof that every statement is true. Public
security job postings, public security notices, and technology expansion
signals add points only when a source adapter explicitly classifies them.
Unknown signal types add no score.

Website audit findings require independent verification before being called
vulnerabilities. A score never authorizes scanning, outreach, contracts,
payment, or access to customer systems.

## Existing workflow

The owner-gated discovery import, leads, audit, proposal, job runner,
suppression list, and dashboard remain the pipeline. The importer accepts
structured results from an approved provider; it does not itself search the
public internet. The current lead schema requires email, so prospects with
only a public contact form or no published email cannot yet be represented
without a schema migration. No placeholder addresses may be fabricated.

## Autonomy boundary

Autonomous work may include public-source research through a configured,
terms-compliant provider, deduplication, evidence capture, qualification,
drafting, and pipeline status updates. Live provider integration needs
approved source configuration, quota/rate limits, terms and retention review,
and freshness/provenance tests.

Outbound email, calls, SMS, social messages, contracts, pricing changes,
spending, and customer-system testing remain approval-gated. This scoring
change does not enable autonomous outbound campaigns.

## Not verified

No live prospect provider is configured by this change. It does not itself
discover companies, send messages, acquire customers, generate revenue, or
prove 24/7 background execution. Those require provider, worker, deployment,
UI, and end-to-end verification milestones.
