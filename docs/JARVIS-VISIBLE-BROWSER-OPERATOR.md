# Jarvis visible browser operator

**Status:** policy foundation implemented; browser runtime and live visual console remain planned. This document does not claim that Jarvis can currently launch or control a remote browser.

## Product behavior

The owner needs a visible browser workspace for Jarvis. It should show the actual browser page, current URL, active task, recent actions, and whether Jarvis or the owner currently controls input. The owner must be able to take over the browser to sign in, complete MFA, handle provider challenges, and then return control to Jarvis without giving Jarvis the password or verification code.

The browser is a supervised work surface, not a hidden scraping agent.

## Interaction modes

- OWNER_HANDOFF: owner controls the browser. Jarvis cannot click, type, navigate or inspect page contents while the owner is entering credentials or completing verification. The owner uses the provider's own page and controls.
- AGENT_CONTROL: Jarvis can perform allowlisted, task-scoped actions within the approved website/domain scope. It can observe the page and expose its action timeline to the owner.
- PAUSED: all agent actions stop; owner can inspect and resume or close.
- CLOSED: session and browser context are destroyed.

The UI must show a clear control-owner indicator and a persistent pause/stop control.

## Security contract

- Start only on public HTTPS websites. Reject local/private network targets, embedded credentials, non-HTTPS URLs and custom ports by default.
- Bind a session to the owner identity, a declared task, approved domains, expiry, and a unique session ID.
- Do not store passwords, MFA codes, recovery codes, passkeys, raw cookies or authorization headers in prompts, logs, traces, databases or screenshots used for agent reasoning.
- Owner handoff must isolate credential entry from agent control and page inspection. Never ask the owner to paste secrets into chat or a text field sent to the model.
- Browser contexts are ephemeral by default. No persistent profile export, cookie export or session replay.
- Domain changes and redirects to a new registrable domain require owner approval before Jarvis resumes control.
- Jarvis actions must be visible in an append-only, secret-redacted timeline with timestamp, URL, action type, result and approval reference.
- Consequential operations such as payments, purchases, publishing, sending communications, changing permissions, accepting terms, enabling billing, changing payouts, deleting data or submitting legal commitments require explicit per-action owner approval.
- CAPTCHA, MFA and anti-bot controls are not bypassed. The owner completes required challenges directly.
- Downloads are quarantined and scanned before use. Uploads are disabled unless the owner approves a specific file and destination.
- Browser worker must run separately from the public API, with a narrow authenticated control channel, resource limits, egress policy and per-session isolation. Do not expose a raw debugging port or arbitrary shell.

## Implemented session and policy foundation

app/browser_policy.py currently provides:
- public HTTPS destination validation, including local/private IP and hostname rejection;
- exact/subdomain boundary matching for approved domains;
- separate owner-handoff and agent-control modes;
- an allowlist for safe browser actions;
- explicit owner approval gates for consequential actions;
- fail-closed behavior for paused, closed, unknown and unlisted actions;
- durable session creation, owner-scoped lookup, bounded expiry, pause/resume, close and timeline retrieval;
- owner-only browser action metadata recording during OWNER_HANDOFF, without recording typed values or page contents.

The owner APIs are `POST /api/browser/sessions`, `GET /api/browser/sessions`, `GET /api/browser/sessions/{id}`, `POST /api/browser/sessions/{id}/mode`, `POST /api/browser/sessions/{id}/owner-actions`, `GET /api/browser/sessions/{id}/timeline`, and `POST /api/browser/sessions/{id}/close`. These manage state and audit metadata only; they do not yet launch or control a browser.

Automated unit tests cover these policy decisions. This is not yet a browser engine, screenshot stream, live visual interface, or provider login integration.

## Delivery sequence

1. Add an isolated browser worker with a pinned browser build and bounded resources.
2. Add owner handoff through a live visual stream with direct owner input that never enters model context or application logs.
3. Add ephemeral session binding, approved-domain controls, pause/stop, session expiry and cleanup.
4. Add an agent action gateway using the policy in app/browser_policy.py, with action previews and owner approvals.
5. Add redacted action timeline, screenshot access controls, download quarantine and audit tests.
6. Integrate the visual workspace into the GhostCorp owner dashboard and VR developer workbench.
7. Validate one low-risk provider workflow end-to-end before enabling more sites.

## Acceptance criteria

- Owner can see the live browser page and current URL.
- Owner can take over input and complete sign-in/MFA directly with the provider.
- Agent cannot inspect or receive credential-entry content during owner handoff.
- Owner can return control, pause, stop or close the session.
- Agent navigation and actions are restricted to the approved task and domains.
- Consequential actions require explicit owner approval.
- Session state and audit events are recoverable without exposing secrets.
- Browser worker failure closes or pauses sessions safely; it does not silently transfer control.
- Tests prove session isolation, domain boundaries, redaction, expiry, revocation and approval behavior.
