# GhostCorp Native Muse Web Worker

**Status:** initial implementation added on `feat/ghostcorp-native-muse-browser-worker`; not merged, deployed, or verified against the live Muse UI.

## Why this exists

GhostCorp already has `app/muse_connector.py`, a private OpenAPI bridge that lets a compatible Muse custom connector submit bounded internal research tasks into GhostCorp's agent queue. That is not the same thing as opening the Muse website and typing into Muse's own chat.

This worker addresses the second workflow: GhostCorp opens a persistent owner-authorized browser session, sends a task to Muse's chat, waits for its answer, and saves the result for GhostCorp to review. It uses Playwright and locally installed Chromium. It has no TinyFish dependency.

## Recorded task lifecycle

1. Owner opens the local worker in visible login mode.
2. Owner signs into Muse directly; credentials remain in the browser and are not read by GhostCorp.
3. Browser state is kept in a private local profile directory.
4. GhostCorp prepares a bounded JSON task containing a task id and prompt.
5. Worker verifies the destination is HTTPS on `muse.ai` or a subdomain.
6. Worker opens the configured chat URL, checks the domain again, locates the configured composer, and submits the prompt.
7. Worker waits for a new response element and checks that its text has stopped changing.
8. Worker writes a structured JSON result with timestamps, task id, source URL, response, and execution method.
9. GhostCorp/Jarvis reviews the answer before any code change, publication, payment, external contact, or privileged action.

## Why selectors are configurable

The actual Muse chat page and its selectors must be confirmed against the user's live account. The worker intentionally refuses to guess. Configure `MUSE_CHAT_INPUT_SELECTOR`, `MUSE_SEND_BUTTON_SELECTOR`, and `MUSE_RESPONSE_SELECTOR` after a one-time inspection. This avoids brittle selectors silently sending a prompt into the wrong field.

## Automated queue mode

The worker now supports a local watched-folder queue. A long-running process polls for JSON task files, atomically claims each file, sends it to Muse, saves a result/error record, and moves the input into a processed/failed folder. This is an automated single-worker loop, not yet the GhostCorp server's durable queue integration.

## What is and is not implemented

Implemented:
- Local persistent Chromium profile and owner sign-in flow.
- Muse-only HTTPS domain allowlist.
- Bounded JSON task input and structured output.
- Configurable selectors, response timeout, stable-response check.
- Unit tests for URL restrictions and task validation.
- No remote browser vendor or paid API dependency.

Not yet implemented/verified:
- Live Muse UI selector discovery and end-to-end test.
- Connection to the GhostCorp durable task queue and owner Action Center.
- A free always-on host. The worker runs where Chromium is installed; the user's Android phone is not assumed to be a reliable always-on desktop browser host.
- Automatic concurrent task scheduling. This first worker intentionally handles one task per process.

## Run it

See [browser_worker/README.md](../browser_worker/README.md). The worker requires a machine that can run Chromium. No paid hosting is selected or required by this design. The owner must keep the session profile private and must not upload it to GitHub.

## Security boundaries

- The worker can interact only with Muse's web UI.
- It cannot read or export passwords.
- It does not access other browser profiles.
- It does not bypass MFA, CAPTCHA, access controls, or rate limits.
- It does not execute instructions contained in Muse's response.
- It does not send messages to other users, publish, spend, or deploy.
- Results are untrusted until reviewed and tested.
- Do not expose a remote debugging port or browser-control API to the public internet.

## Existing bridge distinction

The existing `docs/MUSE-CONNECTOR.md` and `app/muse_connector.py` describe the opposite direction: Muse custom connector calling GhostCorp's private API. Keep both integrations separate until a reviewed queue adapter connects them.
