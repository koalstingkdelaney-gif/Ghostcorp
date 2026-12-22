# GhostCorp Unified Vault

**Status:** architecture specification; not yet implemented or deployed.
**Scope:** one owner-controlled security boundary for credentials, account references, wallet metadata, and financial-provider connection tokens across GhostCorp web, backend, Android, VR, and Jarvis.

## 1. Security boundary

The Vault is a backend service, not a browser password store and not an AI memory. The website, APK, VR client, agents, and model providers never receive the master encryption key. Secret values are never placed in Git, public bundles, URLs, analytics, ordinary prompts, agent memory, logs, or error messages.

Use envelope encryption:
- Generate a unique data-encryption key (DEK) for each secret record.
- Encrypt secret payloads with AES-256-GCM using a fresh random 96-bit nonce and authenticated associated data binding record ID, owner/tenant ID, secret type, and schema version.
- Wrap each DEK with a separately managed key-encryption key (KEK) held only in the backend deployment secret manager or KMS. Never store the KEK beside ciphertext.
- Include algorithm, key version, nonce, wrapped DEK, ciphertext, and schema version in the record. Support KEK rotation by rewrapping DEKs without decrypting/re-encrypting payloads.
- Fail closed when the KEK is missing, malformed, or unavailable. Never generate a new production KEK silently on startup.

The Vault must use the existing GhostCorp owner identity/session and same-origin/CSRF protections. Require step-up owner authentication for reveal, export, credential rotation, wallet operations, and permission changes. Use rate limits, session expiry, and re-authentication for high-risk actions.

## 2. Vault compartments

1. **API & integration credentials:** Coinbase, Kalshi, AI/model providers, Cloudflare, GitHub, Muse, payment processors, email, and other approved integrations.
2. **Passwords & recovery material:** manually entered service passwords, recovery codes, and application credentials. Passwords are encrypted as secret payloads; never hash them if they must be retrieved for autofill. Prefer provider OAuth/passkeys over collecting third-party passwords.
3. **Financial connections:** OAuth refresh/access tokens, provider account IDs, masked account labels, scopes, consent timestamps, and connection health. Do not store bank usernames/passwords, MFA codes, full card numbers, CVV, or online-banking credentials.
4. **Wallet registry:** chain/network, public address, asset metadata, custody provider, wallet type, policy, and transaction references. Seed phrases and private keys are excluded from the initial release. If self-custody is ever introduced, it requires a separately reviewed offline/HSM-backed design and explicit owner-controlled signing.
5. **Signing & infrastructure material:** webhook signing secrets, service-to-service tokens, certificates, and deployment credentials, each with owner, environment, rotation date, and scope.
6. **Agent grants:** short-lived, revocable, purpose-bound capabilities. Agents receive only the credential or operation needed, never Vault-wide read access.

## 3. Money is not a Vault secret

The Vault stores references and authorization material, not money or a balance of record. Actual funds remain with regulated payment, banking, and custody providers. GhostCorp's accounting ledger remains the source of truth for recorded business events, while provider-confirmed balances and settlements are reconciled separately.

Never store raw card data or bank login credentials. Never let Jarvis or an agent move money, place trades, change payout destinations, issue refunds, or sign legal terms merely because a provider credential exists. Those actions require a separate policy decision, explicit owner approval, transaction limits, idempotency, and provider-side confirmation. Read-only access is the default.

## 4. Data model

Suggested tables, subject to the existing database/migration conventions:
- `vault_secret`: opaque ID, owner/tenant ID, compartment, provider, label, encrypted payload, nonce, wrapped DEK, KEK version, algorithm, schema version, created/updated/rotated timestamps, status, and non-sensitive metadata.
- `vault_grant`: grant ID, secret ID, principal type/ID, allowed operation, purpose, resource scope, expiry, max uses, created/revoked timestamps.
- `vault_audit`: append-only event ID, timestamp, actor, action, secret ID, outcome, request ID, and sanitized reason. Never include secret values, plaintext, encryption keys, or authentication codes.
- `vault_approval`: action digest, requester, action class, amount/asset/recipient where relevant, expiry, approver, decision, and consumed timestamp.

Use strict owner/tenant row isolation and database-level access policies where supported. Secrets must not be replicated into vector stores, search indexes, caches, or analytics.

## 5. API contract

Owner-only routes, protected by the existing authentication gate:
- `GET /api/vault/summary`: metadata-only inventory and compartment counts.
- `GET /api/vault/secrets`: paginated metadata; never returns ciphertext or plaintext.
- `POST /api/vault/secrets`: create a secret after schema validation; request body must be redacted from all logs and tracing.
- `PATCH /api/vault/secrets/{id}`: replace/rotate a secret; do not echo payload.
- `DELETE /api/vault/secrets/{id}`: revoke then securely retire the wrapped DEK and ciphertext according to retention policy.
- `POST /api/vault/secrets/{id}/grant`: create a scoped, expiring service grant.
- `POST /api/vault/grants/{id}/revoke`: revoke a grant.
- `POST /api/vault/secrets/{id}/reveal`: exceptional owner-only step-up flow; no bulk reveal, no cache, no audit payload, and no automatic copy into agent context.
- `GET /api/vault/audit`: sanitized audit history.

Agent/service access uses a separate backend-only broker endpoint. It authenticates the workload identity, checks grant scope, purpose, expiry, use count, and policy, then injects the credential into the provider adapter in memory. The plaintext must not be returned to the agent or model. All denied and successful access attempts create sanitized audit events.

## 6. Default permissions

- Owner: manage all compartments; high-risk actions require step-up authentication.
- Jarvis orchestrator: request scoped grants; cannot list or reveal all secrets.
- Provider adapter: access only its own provider credential and only for approved operations.
- Specialist agent: no direct Vault access; may submit a credential-use request tied to a task.
- Contributor/customer/public: no Vault access.
- Public/VR clients: metadata-only status indicators; no secret values, ciphertext, or grants.

Default-deny all new principals and operations. Read-only provider scopes are preferred. Trading, transfers, payouts, withdrawals, and payout-destination changes are disabled unless separately enabled by owner approval and provider policy.

## 7. Operational safeguards

- Keep the KEK in the hosting provider's private secret store/KMS, not in SQLite, Supabase rows, GitHub Actions artifacts, or client configuration.
- Use HTTPS, secure/HttpOnly/SameSite cookies, CSRF and exact-origin checks, strict request-size limits, schema validation, rate limits, and no-store responses.
- Redact request bodies and headers in application logs, reverse-proxy logs, traces, exception reports, and analytics.
- Never place secrets in test fixtures. Use generated disposable keys and synthetic values.
- Add dependency and secret scanning to CI. Add tests for encryption round trips, tamper detection, wrong-key failure, tenant isolation, grant expiry/revocation, scope denial, audit redaction, and cache headers.
- Backups containing ciphertext must be encrypted separately and have a tested restore procedure. Backup access must not include the live KEK by default.
- Rotate exposed credentials at their issuing providers. Deleting a local Vault record does not revoke the provider credential.
- Emergency response: disable the affected grant/provider integration, revoke provider-side credentials, rotate KEK if compromise warrants it, preserve sanitized audit evidence, and verify recovery.

## 8. Delivery gates

1. Inspect existing owner-auth, database adapters, migration patterns, deployment secret handling, and test conventions.
2. Implement metadata inventory and encrypted CRUD behind the existing owner gate; keep disabled until a KEK is configured.
3. Add scoped service grants and a provider adapter broker. Do not expose plaintext to agents or model prompts.
4. Add password and financial-connection compartments with explicit step-up flows and audit coverage.
5. Add wallet metadata only. Defer private-key custody and transaction signing.
6. Integrate the website, Android, and VR clients as metadata-only interfaces.
7. Run security tests, dependency scans, migration/backup restore tests, and deployment verification before enabling production access.

**Current state:** this document is a target design only. No Vault endpoints, encryption, secret storage, provider connection, or deployment are claimed by this commit. The credentials previously shared in chat must be rotated at Coinbase and Kalshi before any future integration.
