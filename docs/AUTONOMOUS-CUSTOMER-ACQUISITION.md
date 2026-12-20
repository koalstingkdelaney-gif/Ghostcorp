# Autonomous customer acquisition: first implementation milestone

## Status

This milestone extends GhostCorp lead scoring with cybersecurity and AI-agent security service categories and explicitly typed public business signals. It does not create a second CRM or replace existing lead, suppression, proposal, audit, or job tables.

## Supported service fit

- Cybersecurity Assessment
- AI Agent Security Review
- API Security Assessment
- Vulnerability Management
- Security Automation

Existing website and agency services remain supported.

## Evidence and scoring rules

Lead scores are prioritization hints only. A supplied email is not proof that it is verified, belongs to a decision maker, or permits marketing contact. A source URL is provenance, not proof that every statement is true. Public security job postings, public security notices, and technology expansion signals add points only when a source adapter explicitly classifies them. Unknown signal types add no score.

Website audit findings must be independently verified before being described as vulnerabilities. A lead score never authorizes scanning, outreach, contracts, payment, or access to customer systems.

## Existing workflow integration

The existing owner-gated `/api/discovery/import`, `/api/leads`, audit, proposal, job runner, suppression list, and dashboard remain the pipeline. The discovery importer accepts structured results from an approved provider adapter; it does not itself search the public internet. The current lead schema requires an email address, so prospects with only a public contact form or no published email cannot yet be represented without a schema migration. Do not insert fabricated placeholder addresses.

## Autonomy boundary

Autonomous work may include public-source research through a configured, terms-compliant provider, deduplication, evidence capture, qualification, drafting, and pipeline status updates. Before live provider integration, deployment needs an approved provider, credentials or a documented credential-free source, quota/rate limits, terms and retention review, and freshness/provenance tests.

Outbound email, calls, SMS, social messages, contracts, pricing changes, spending, and customer-system testing remain disabled or approval-gated. No autonomous outbound campaign is enabled by this scoring change.

## Not yet verified

No live prospect provider is configured by this change. It does not discover new companies by itself, send messages, acquire customers, generate revenue, or prove 24/7 background execution. Those require separate provider, scheduler/worker, deployment, UI, and end-to-end verification milestones.
