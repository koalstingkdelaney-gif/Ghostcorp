# Requesting donated hosting for GhostCorp

This is an **unsent draft and checklist**, prepared 2026-12-05. No host has offered resources and no application or outreach was sent. A donor's consent and a separate owner authorization are required before using their infrastructure, deploying to production, changing critical permissions, or transferring business data. Do not promise payment or provider resources.

## Real candidate to investigate

[Oregon State University Open Source Lab](https://osuosl.org/services/hosting/) describes donated infrastructure including managed/unmanaged virtual machines and containerized applications. Its [hosting policy](https://osuosl.org/services/hosting/policy/) requires an OSI-approved license, an open development model, community impact and other eligibility criteria; it does not guarantee acceptance. **This repository currently has no declared license, so eligibility has not been established.** The owner must decide whether to adopt a license after reviewing ownership and dependencies; do not claim open-source eligibility in an application without verification. Confirm that the proposed commercial use is acceptable to the host and specifically approved. Their [request form](https://osuosl.org/request-hosting/) asks for a real name, contact address, project details, license and resource needs. Do not invent these or submit it until requirements are met.

Other public programs may have noncommercial restrictions, charge after credits expire, require a payment card or have closed applications. Check current terms and availability before proceeding. A host's published offer is not authorization to use a particular machine or to transfer data.

## Draft inquiry — owner review before sending

> Subject: Inquiry about donated infrastructure for GhostCorp
>
> Hello, I maintain GhostCorp, a project under development at https://github.com/koalstingkdelaney-gif/Ghostcorp. We are exploring a donated virtual machine or container host for a small initial non-production test of the existing Python/FastAPI backend. The application currently needs durable storage for SQLite and an HTTPS endpoint; we would begin with synthetic data only. We do not yet have a verified production deployment or verified resource usage figures.
>
> Could you tell us whether the project and its intended commercial use could qualify, what licensing and community requirements apply, and whether you can provide an isolated host with persistent storage? We would also like to understand permitted workloads, costs or overages, administrative access, backup/restore, uptime expectations, data handling, and how much notice you give before ending an offer. We can supply accurate project details and measured resource requirements after review.
>
> Thank you.

Do not send this as an application asserting eligibility or accept terms on the owner's behalf. Choose a real contact and provide truthful identity and project details. No customer information, credentials, database files or private business data should accompany an initial inquiry.

## Agreement and security checklist

1. Identify the authorized host/operator, hosting provider, location and contact channel. Obtain explicit written permission for the exact workloads, inbound/outbound traffic and resources. Confirm the host has permission from its own provider, including for commercial services and advisory collection if applicable. No scanning or third-party access without separate authorization.
2. Confirm duration, operational support, maintenance windows, termination notice, incident reporting, data deletion and export, liability, privacy and acceptable-use rules. Agree that the owner's expense is **$0**, including bandwidth, disks, backups and overages, unless a specific paid arrangement is approved separately. No automatic upgrades or card attachment.
3. Begin with **one isolated staging instance**, no production data, payment integrations, public signup or autonomous jobs. Discuss a Linux Docker-compatible VM with a persistent writable volume at `/data`, HTTPS ingress and secure operational access; actual CPU/RAM/disk and traffic requirements require measurement. No 30-server fleet, failover or uptime claim. The host must not expose the Docker daemon or shared workspace publicly.
4. Recognize that a host administrator can access the VM, memory, mounted data and application secrets: encryption at rest alone does not protect against the host. Assess host trust and customer/privacy obligations; obtain approval before production data transfer. Use least-privilege individual access, patching, firewalls, protected secrets and a revocation plan. Keep account credentials out of chats and repositories.
5. Confirm tested backup and restore to an independent authorized location, single-writer SQLite locking, monitoring, disaster recovery and an exit plan before any production decision. Do not load-balance multiple independent SQLite copies. No availability guarantee follows from a donated VM.
6. Review the [deployment checklist](DEPLOYMENT-DECISION-2026-12-04.md), [owner security guide](OWNER-API-SECURITY.md) and [hosting assessment](HOSTING-RESEARCH-2026-12-05.md). Only after explicit production approval configure real secrets, consented data, DNS/proxy routes and services; test access controls, restart persistence, restore, emergency stop and live health.
