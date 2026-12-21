# GitHub Cloud Operations

## What runs on GitHub Actions

The repository uses GitHub-hosted ephemeral runners as a free-first automation and CI layer:

| Workflow | Cadence | Purpose | External configuration |
|---|---:|---|---|
| `.github/workflows/cloud-heartbeat.yml` | Every 15 minutes | Calls only the public `/health` liveness endpoint when `GHOSTCORP_API_URL` is configured | Repository variable `GHOSTCORP_API_URL` |
| `.github/workflows/tests.yml` | Daily at 05:41 UTC, plus push/PR | Python tests, container smoke test, Meshtastic adapter contract tests and dependency audit | None |
| `.github/workflows/spectre-android.yml` | Daily at 06:23 UTC, plus Android changes/PR | Builds and tests a debug APK; stores a short-lived CI artifact | None |
| `.github/workflows/daily-prospect-discovery.yml` | Daily at 13:17 UTC | Imports bounded public OSM business listings; sends no messages | `GHOSTCORP_API_URL` and `GHOSTCORP_OWNER_TOKEN` |

All times are UTC. GitHub schedule events can be delayed during load and may be disabled for inactive public repositories. A workflow_dispatch event is also available where defined.

## Important runtime boundary

GitHub Actions is not a continuously running server. Each scheduled job starts a temporary hosted runner, performs its bounded task, and shuts down. The 15-minute heartbeat is monitoring, not a keep-alive mechanism. It cannot host FastAPI, retain an in-memory queue, run a permanent Ollama model, or guarantee 24/7 agent execution.

The existing queue worker requires a reachable HTTPS GhostCorp API, a scoped machine token, and an Ollama model reachable from the worker. A GitHub-hosted runner does not have the user's private/local Ollama instance. Do not schedule the worker against a missing model endpoint or create a fake success heartbeat.

## Video-derived cloud-agent architecture

GitHub Actions can safely coordinate bounded stages:

1. **Coordinator:** scheduled workflow starts a defined maintenance or build task.
2. **Research and analysis:** fixed, approved public sources only; store provenance and timestamps.
3. **Builder:** create changes on a branch, never deploy arbitrary generated code directly.
4. **Tester:** run unit, integration, dependency and container checks.
5. **Security reviewer:** check dependency advisories, permissions, secret exposure and artifact contents.
6. **Release gate:** require owner review for production deployment, external communication, payments, credentials and device enrollment.
7. **Spectre/VR visibility:** publish sanitized run summaries and artifacts; never publish secrets, private prompts or customer records.

This is an orchestration design, not evidence that a multi-agent production system is already running. Tool execution, autonomous merges, production deployment, messaging, payments and access to devices remain disabled unless separately implemented, authorized and tested.

## Free-first operating rules

- Keep GitHub Actions permissions read-only unless a workflow needs a narrowly scoped write permission.
- Pin third-party actions to full commit SHAs.
- Never put credentials in source files, workflow outputs, logs, APKs or public artifacts.
- Use repository secrets for private tokens and repository variables for non-secret origins.
- Keep scheduled jobs bounded with timeouts, concurrency groups and retry limits.
- Do not use scheduled jobs to evade GitHub usage limits or to simulate a permanent server.
- Do not claim 24/7 availability from scheduled CI. Production availability requires a persistent, monitored host and durable storage.
