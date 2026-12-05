# Security

GhostCorp handles potentially sensitive business and operational data. Do not
post credentials, customer information or exploitable vulnerability details in
public issues, pull requests or logs.

## Reporting

If GitHub's **Security → Advisories → Report a vulnerability** option is
available for this repository, use it for a private report. If it is not
available, contact the repository owner privately through a trusted existing
channel and request a private reporting method before sharing details. Do not
assume an address or disclosure channel is monitored. Include affected version,
minimal reproduction, impact and suggested mitigation; redact secrets and data.
No response-time or bounty commitment is implied.

## Deployment cautions

Owner access must be configured with private deployment secrets; do not place
admin tokens in browser code or public logs. AI registry access is owner-gated,
not multi-tenant, and its entries are unverified. It does not grant inference
access. The website audit's DNS validation is separate from the network
connection, leaving DNS-rebinding/proxy risk: restrict outbound network access
and do not expose audit operations to untrusted parties until fixed. See
[threat model](docs/THREAT_MODEL.md) and [AI status](docs/ai-intelligence/STATUS.md).
