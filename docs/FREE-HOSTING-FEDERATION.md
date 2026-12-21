# GhostCorp free-only hosting federation

Decision recorded: use free-tier resources only. No paid plans, paid APIs, paid compute, duplicate accounts, or usage that can incur charges are authorized. A provider's free plan is usable only while its current terms and quota permit the workload.

## Architecture rule

GhostCorp must have one authoritative application coordinator and one authoritative durable data store. Additional free providers are independent edge, static, scheduled-trigger, backup, or monitoring components. They are not replicas of the coordinator unless a tested replication protocol exists. Do not put independent SQLite databases behind a load balancer, copy mutable state between hosts by cron, or treat extra free accounts as extra capacity.

## Proposed provider roles

1. **Application coordinator:** prefer one eligible always-free VM (Oracle Cloud Infrastructure Always Free, if the owner already has an eligible account and capacity is available) for the FastAPI service and worker process. The app must be restartable, monitored, and configured to use durable storage. Do not provision paid shapes or rely on temporary trial credits. Oracle may reclaim idle Always Free compute; monitor this and keep verified backups.
2. **Durable state:** migrate the application from local SQLite to its supported shared database adapter only after schema, transaction, locking, and restore tests pass. The existing Render manifest points at Supabase but also sets AGENCY_DB_PATH=/tmp/agency.db; this is not proof that the full application state has migrated. Supabase Free currently has 500 MB per project, 5 GB egress, no automatic database backups, and may pause projects after a week of low activity. Keep independent encrypted exports and test restores.
3. **Static website and edge:** use Cloudflare Pages/Workers Free for static assets, TLS/edge routing, and small stateless endpoints where current quotas and commercial terms allow. Do not run the FastAPI API or long-running AI workers inside a 10 ms CPU Cron Worker.
4. **Schedulers:** use the existing infra/cloudflare/collection-trigger.js adapter only as a narrow authenticated trigger to the single coordinator. Cloudflare Workers Free currently allows five Cron Triggers per account, 100,000 requests/day, and 10 ms CPU per invocation. Keep schedules low-frequency and staggered. The adapter is default-off and is not deployed. A scheduler is not an application host.
5. **Secondary monitoring:** add independent uptime checks only through provider services whose free terms permit monitoring this application. Monitoring may report failure; it must not claim to repair or host the application.
6. **CI:** GitHub Actions remains for repository tests, security checks, and deployments. Do not use hosted CI runners as a permanent server or general application scheduler; the repository's existing scheduling guidance explicitly rejects that pattern.

## Existing repository components

- .github/workflows/cloud-heartbeat.yml checks GHOSTCORP_API_URL/health every 15 minutes only after that repository variable is configured. It does not host the API.
- .github/workflows/daily-prospect-discovery.yml imports public business listings only after the API URL and GHOSTCORP_OWNER_TOKEN are configured. It sends no outbound communication.
- infra/cloudflare/collection-trigger.js is a default-off Cloudflare scheduled-trigger adapter; it has only mock tests and is not deployed.
- scripts/backup_db.py creates encrypted, verified SQLite snapshots, but no production database, age recipient, or off-host backup destination has been configured.
- render.yaml currently describes a Render free web service and a Supabase-backed store setting, but also includes /tmp/agency.db. Render Free services sleep, have ephemeral storage, and do not support persistent disks; do not use that service as the durable production coordinator.
- docs/SCHEDULED-TRIGGERS.md explains that up to 30 scoped trigger credentials are not 30 hosts or a high-availability mesh.

## Required rollout gates

1. Inventory the owner's existing provider accounts and verify each resource is actually on a $0 plan. Never create duplicate accounts to evade quotas.
2. Confirm an eligible compute host exists. Oracle account signup and identity/payment verification are owner-controlled; do not attempt to bypass them.
3. Resolve the database architecture mismatch and test migrations, concurrent task claiming, transactions, backups, and restore from a clean environment.
4. Deploy one coordinator with HTTPS, owner authentication, secrets held only in provider secret stores, AGENCY_SPEND_CAP_USD=0, payments disabled, calling/SMS disabled, and outbound sales disabled.
5. Configure independent encrypted off-host backups and verify an actual restore.
6. Configure one Cloudflare scheduled trigger with a separate scoped secret; verify tick idempotency, pause behavior, revocation, and coordinator freshness.
7. Only add another provider component when it adds independent failure coverage and its free terms permit the exact use. Keep a provider inventory, quota budget, health status, and failure alert.
8. Enable prospect discovery after end-to-end tests. Enable customer-facing AI conversations only after identity disclosure, privacy, opt-out, rate, and approval policies are tested. Contracts, spending, payments, and binding promises remain owner-approved.

## Current verified status

This document records the free-only architecture decision. It does not provision accounts, create VMs, migrate the database, deploy Cloudflare Workers, configure provider secrets, or establish 24/7 uptime. Provider account access and any required identity or terms acceptance must be completed by the owner. No paid resource may be activated.