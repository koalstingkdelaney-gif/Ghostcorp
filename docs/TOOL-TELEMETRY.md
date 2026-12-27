# GhostCorp Tool Telemetry Contract

## Purpose

Every GhostCorp-owned or GhostCorp-published tool SHOULD emit lifecycle events to the GhostCorp control plane when it is installed, removed, started, completed, or fails. The same event envelope is used by native apps, browser tools, CLI tools, integrations, agent tools, and published packages.

This contract does not magically instrument third-party software. A third-party tool must expose a supported hook, webhook, plugin callback, package lifecycle script, or wrapper. If it cannot, the dashboard must label its telemetry as unavailable rather than infer activity.

## Required events

- `tool.installed`: installation completed successfully.
- `tool.uninstalled`: removal completed successfully.
- `tool.run.started`: a run was actually accepted by the tool.
- `tool.run.completed`: the run completed.
- `tool.run.failed`: the run failed.
- `tool.run.cancelled`: the run was cancelled.
- `tool.heartbeat`: optional health/presence signal for long-running tools.

Install events should be emitted by the installer only after successful installation. Run events should bracket the actual execution, not merely a button click. Emit one completion/failure event per started run and use a stable run_id to correlate them.

## Event envelope

Required fields: `event_id` (UUID), `event_type`, `occurred_at` (UTC RFC3339), `tool_id`, `tool_version`, `installation_id`, `origin` (`owner`, `external_user`, `agent`, or `system`), and `status`. Optional fields: `run_id`, `integration_id`, `platform`, `environment`, and coarse duration_ms.

Never send prompts, user content, file contents, credentials, API keys, cookies, personal contact details, precise location, or arbitrary command output. Tool names and IDs must be stable and non-sensitive. Keep payloads small and schema-versioned.

## Delivery and trust

- POST events to the configured GhostCorp telemetry endpoint over HTTPS.
- Authenticate each installation with a scoped, revocable tool-installation token. Never embed a global admin token in a public tool.
- Sign requests with timestamp + body HMAC; reject stale timestamps and duplicate event IDs.
- Retry transient failures with bounded exponential backoff and a local queue. Do not block the tool's primary function on telemetry.
- The server deduplicates event_id and records accepted/rejected counts.
- A tool must not claim telemetry is connected until it receives a server acknowledgement.
- Revoke installation tokens on uninstall or owner revocation.
- Apply rate limits, retention limits, and per-tool quotas.

## Consent and visibility

Telemetry must be disclosed during installation and enabled by an explicit user choice where required. Show what is collected, the destination, retention, and how to disable it. For public tools, provide an opt-out/configuration mechanism and never conceal telemetry. Distinguish owner activity from external-user, agent, and system activity. Never use telemetry to collect activity from people who have not been informed or where platform rules prohibit it.

## Dashboard contract

The owner dashboard should expose per-tool install count, active installations, run count, last seen, success/failure counts, and source/origin breakdown. Show timestamps and telemetry health. Do not call an installation active solely because it once installed; use recent authenticated heartbeat or run events.

## Current implementation status

This document defines the integration contract. It does not claim that the backend receiver, installation-token issuance, dashboard, or telemetry hooks are deployed. Tools without a configured endpoint and scoped token must fail open for their primary function and clearly report telemetry as not connected. Do not silently queue sensitive data or invent delivery success.
