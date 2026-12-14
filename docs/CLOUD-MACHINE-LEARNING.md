# Cloud-ready machine learning: first foundation

## What is implemented

The existing owner-only AI registry now exposes `POST /api/v1/ai/classifier/preview`. It fits a **multinomial naive Bayes** classifier with Laplace smoothing to supplied labeled text examples for that request, then classifies the submitted queries. It is a small, real supervised machine-learning baseline—not a large language model, autonomous agent, general-purpose intelligence system, or pre-trained solution. Its training data, labels and usefulness must be chosen for a particular problem. It does not browse, access outside machines, send data to an AI provider, create a cloud service, or train persistently in the background.

The endpoint uses the existing owner auth gate (including browser-session CSRF/origin checks), global pause gate, no-store responses, bounded examples and queries, and sanitized request-validation errors. It requires an explicit `data_use_authorized: true` attestation; that is not proof of rights or consent. Training inputs and the fitted model are request-scoped and not deliberately written to GhostCorp's database or audit log. However, the backend process, reverse proxy, cloud host, diagnostics, browser or network infrastructure **may** see or log data; do not submit secrets, customer data, personal data or sensitive information without an approved host, data handling agreement, and appropriate controls. Do not put data in URLs.

Use only synthetic or explicitly authorized examples. This example is illustrative, not a quality benchmark:

```json
{
  "data_use_authorized": true,
  "examples": [
    {"label": "security", "text": "security patch needed"},
    {"label": "security", "text": "vulnerability security report"},
    {"label": "hosting", "text": "volunteer cloud host"},
    {"label": "hosting", "text": "cloud hosting resources"}
  ],
  "queries": ["security vulnerability", "cloud hosting"]
}
```

Use 2–10 lowercase alphanumeric/underscore/hyphen labels, at least two examples per label and 4–100 examples total. Each example/query is at most 2,000 characters; at most 20 queries. The response includes a normalized model score for each label, not a calibrated probability, and returns `label: null` when no known vocabulary appears. Prediction ties use alphabetical label order. Scores are not evidence of correctness. Do not use it to make decisions about people, enforce security policy, send messages, select bounty targets, or move money without separate review and safeguards.

The model is re-fit for each request and is not stored or wired into queue execution, automatic routing, site/VR UI, or unattended learning. Evaluate with independently held-out, representative labeled data before production; compare against existing rules and track class-level performance, drift, bias and errors. The example data in tests is synthetic and is **not** evidence of accuracy.

## Cloud hosting and permission requirements

Nothing has been deployed or connected. This software runs wherever the existing Python/FastAPI backend runs; without an authorized cloud host, no running service exists. It does not rely on the owner's personal device as a server. The existing `LocalModelGateway` remains separately disabled by default and loopback-only; this classifier does not activate it.

A donated host must **affirmatively agree** to the specific code, resources, duration, security duties and permitted workload. Record a way to withdraw consent; never auto-discover or use other people's machines. Obtain owner approval before deployment or transferring business data. Host operators can access data processed on their machines; transport encryption cannot protect against a hostile host. Review isolation, provider/subprocessor terms, retention, jurisdiction, incident handling, encrypted backups, deletion and access to logs before processing private data.

Before any real cloud connection: require TLS 1.2+ with valid hostname/certificate verification for every external hop (including browser-to-proxy, proxy-to-app and worker-to-API), disable redirects of credentials and proxies where not explicitly reviewed, use dedicated least-privilege revocable credentials, protect secrets outside Git and prevent service exposure. Verify encryption at rest and backups, firewall/egress restrictions, endpoint access controls, rate limits, request-body limits **before JSON parsing**, uptime monitoring, and a tested restore procedure. The Python API itself does not supply a public TLS termination service or complete network isolation. Existing worker HTTPS transport is documented in [LOCAL-MODEL-GATEWAY.md](LOCAL-MODEL-GATEWAY.md); no claim is made about any deployment's configuration. Never disable certificate verification to make a connection work.

## Potential hosted inference (separate from this classifier)

[Cloudflare Workers AI](https://developers.cloudflare.com/workers-ai/platform/pricing/) documents a daily free allocation and usage/model limits; [some models require paid plans](https://developers.cloudflare.com/changelog/post/2026-07-28-models-require-workers-paid/). Eligibility, quota, model licenses, rate limits, privacy, account status and any paid exposure are not verified. The no-spend requirement requires a genuinely enforced budget/entitlement, not merely a warning. No account, API key, connection or integration has been created. A remote inference adapter requires a separately approved provider and model, fixed trusted destination and TLS, limited credentials, privacy and cost controls, explicit owner consent to data transfer, robust timeouts and independent evaluation. Do not extend the loopback-only Ollama gateway with arbitrary remote URLs.

For a volunteer infrastructure path, see [VOLUNTEER-HOSTING-REQUEST.md](VOLUNTEER-HOSTING-REQUEST.md). [OSUOSL's policy](https://osuosl.org/services/hosting/policy/) requires an OSI-approved project license and other eligibility; GhostCorp's backend has no declared license, and no host has accepted this workload. No volunteer has agreed to run this system.
