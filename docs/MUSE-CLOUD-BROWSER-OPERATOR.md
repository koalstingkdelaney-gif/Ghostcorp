# GhostCorp Muse Cloud Browser Operator

**Implementation state:** source and tests are on the feature branch. No Worker, Durable Object, KV namespace, secret, Browser Run binding, or Muse custom connector has been deployed or enabled.

## Purpose

Muse calls a dedicated private GhostCorp Worker. It creates a unique password, encrypts it with AES-256-GCM, and stores only ciphertext in a new Cloudflare KV namespace. When asked to sign in, the Worker decrypts only long enough to supply the credential to a Cloudflare-hosted Browser Run session. The user's computer is not the automation host.

This Worker is separate from the existing research-only Muse connector and does not change the existing `gc-private-relay` or `kestrelattice-approvals` Workers.

## Muse API

All routes except `GET /health` and `GET /api/muse/openapi.json` require `X-Muse-Browser-Operator-Key`.

| Method | Path | Behaviour |
|---|---|---|
| GET | `/api/muse/v1/status` | Configuration and cloud-only status |
| POST | `/api/muse/v1/credentials/generate` | Generate a unique password and encrypt/save it |
| GET | `/api/muse/v1/credentials` | List credential IDs, origins and timestamps only |
| DELETE | `/api/muse/v1/credentials/{id}` | Delete a saved credential |
| POST | `/api/muse/v1/browser/signup` | Fill signup fields; do not submit |
| POST | `/api/muse/v1/browser/login` | Sign in only when `confirm_submit: true` |
| POST | `/api/muse/v1/browser/check` | Return safe browser state |
| POST | `/api/muse/v1/browser/close` | Close the hosted session |

The API never returns usernames or passwords. It also does not return Cloudflare Live View URLs to Muse. Those links are bearer credentials. An owner-only page at `/owner` accepts the operator key directly in the owner's browser (in memory only) and fetches a temporary Live View URL through a separate protected endpoint. Keep that URL private.

## Guardrails

- HTTPS only; saved credentials are cryptographically bound to the exact website origin.
- Cloudflare Browser Run is the only browser host. The local computer is not used as a worker or browser host.
- One active browser session at a time, with a 120-second maximum session and automatic closure.
- Reserve at most 540,000 browser milliseconds (9 minutes) per UTC day for this operator. Cloudflare usage is shared account-wide.
- No screen recording; API responses are `no-store`; returned page URLs omit query strings and fragments.
- Signup is prepared for owner review and never automatically submitted. Login submission requires explicit confirmation.
- CAPTCHA, email/phone verification and MFA are not bypassed. Banking, payment-provider, government, healthcare and other high-impact accounts are excluded from this first version.
- No secrets are committed. The vault key and Muse connector token must be set as Cloudflare Worker secrets.

## Deployment prerequisites

1. Confirm the Cloudflare Workers plan and Browser Run allowance. Workers Free currently includes 10 browser minutes per day; this operator caps its own reservations at 9 minutes, but other account workloads can use the same pool. No plan upgrades or auto-reload are part of this change.
2. Create a *new* KV namespace named `ghostcorp-muse-credentials`. Never reuse existing GhostCorp KV namespaces.
3. Replace the KV placeholder ID in `wrangler.toml` with the new namespace ID.
4. Set `MUSE_BROWSER_OPERATOR_TOKEN` to a random value of at least 32 characters. Configure that value as the private Muse connector header secret.
5. Set `VAULT_ENCRYPTION_KEY` to exactly 32 cryptographically random bytes encoded as Base64. Back it up offline. Losing it makes the encrypted vault unrecoverable.
6. Enable the Cloudflare Browser Run binding and deploy this Worker from this directory.
7. Verify health, status, password encryption, origin rejection, signup no-submit, explicit login confirmation, session expiry and daily budget.
8. Import the deployed `/api/muse/openapi.json` into Muse's private custom connector builder. The fashion-aesthetic Muse plugin currently connected to this chat is a different tool and is not this connector.

## Owner workflow

1. Muse calls `generateAndSaveCredential` for an ordinary website. It receives metadata and a credential ID, not the password.
2. Muse calls the signup operation to fill the hosted form. The owner opens `/owner`, enters the private operator key and reviews the short-lived hosted browser. The owner submits the signup form manually.
3. For later sign-in, Muse calls the login operation with explicit confirmation. The browser fills and submits the matching login form.
4. The owner uses the owner page only when a site requires human verification or review. Close the session when finished; the Worker also closes it automatically.

## Current blocker

Cloudflare account access was not approved in this session. As a result, there is no deployed Worker, no new KV namespace, no secrets, and no live Muse connector. This branch is implementation source, not an operational service.
