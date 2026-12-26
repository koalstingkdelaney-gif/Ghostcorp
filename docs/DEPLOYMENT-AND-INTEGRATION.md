# Deployment and live integration readiness

## Deployment artifact

The repository includes a container build for the existing FastAPI application.
It expects a persistent volume mounted at `/data` and sets
`AGENCY_DB_PATH=/data/agency.db`. The process runs as the non-root
`ghostcorp` user, so the mounted volume must be writable by that container
user. SQLite is not safe to keep on an ephemeral
container filesystem: replacing or restarting an instance without persistent
storage can lose customer submissions, audit records, approvals, task queues,
agent lifecycle state and verified sales.

The site is currently a static GitHub Pages-style site. The private browser
flows assume a same-origin reverse proxy from `https://ghostcorpnet.com`:

- `/auth/*` -> FastAPI backend
- `/api/*` -> FastAPI backend
- `/webhooks/gumroad/*` -> FastAPI backend
- static paths such as `/vr/*`, `/website-audit.html` and
  `/service-approval.html` -> static website

Without that proxy, the browser pages cannot reach the backend at the
relative API paths and the secure owner cookie/session will not be available
to them. Do not expose admin headers or secrets in browser code.

## Required private runtime configuration

At minimum:

- `AGENCY_DB_PATH=/data/agency.db`
- `FEDERATION_ADMIN_TOKEN`: long random server-to-server/admin secret
- `OWNER_SESSION_SECRET`: long random HMAC signing secret
- `GITHUB_OAUTH_CLIENT_ID`
- `GITHUB_OAUTH_CLIENT_SECRET`
- `OWNER_GITHUB_LOGIN`: exact allowed GitHub account login
- `GHOSTCORP_OWNER_EMAIL`: exact email that must be verified by GitHub
- `GITHUB_OAUTH_REDIRECT_URI`: exact HTTPS callback registered in the OAuth app
- `GHOSTCORP_SITE_ORIGIN=https://ghostcorpnet.com`
- `PUBLIC_FEEDBACK_RATE_SECRET`: at least 32 random characters
- `GUMROAD_ACCESS_TOKEN`, `GUMROAD_PING_SECRET`, and
  `GUMROAD_ALLOWED_PERMALINKS` after the owner configures Gumroad
- `GUMROAD_SERVICE_PACKAGE_MAP` after the corresponding service products
  exist in the existing Gumroad store and their exact permalinks, raw API
  amounts and currencies are confirmed (format:
  `AI Website=permalink:raw-price:USD`)

Never put these values in Git, the static website, VR assets, query strings,
or user-visible logs.

## Cost and durability

The paid spend cap remains $0 by default. A free web-service tier that sleeps,
has ephemeral disk, or lacks background-worker support is not equivalent to
reliable persistent hosting. Do not deploy the SQLite backend to an ephemeral
filesystem. A durable disk or external database may cost money; obtain owner
approval before selecting a paid tier or enabling automatic upgrades.

## Live integration prerequisites

- A hosting account and production service must be selected and explicitly
  connected. The Render connection has been suggested but is not confirmed.
- Configure a persistent volume, HTTPS, domain routing and private secrets.
- Register a GitHub OAuth application with the exact callback URI.
- Configure the owner allowlist and verified email.
- Configure Gumroad API access with read-only `view_sales` scope, Ping URL,
  webhook secret and product allowlist.
- Add package-to-Gumroad-permalink mappings for the service products.
- Verify DNS, TLS, health/readiness, persistent database writes, restarts,
  webhook delivery, customer approval, payment matching and backups.
- Open the deployed VR pages in the actual Quest 3 browser and test WebXR,
  WebGPU model initialization, controller use, thermal load, memory and
  sustained operation.

## Current state

The Dockerfile has passed CI image-build and container-start smoke tests
with a writable `/data` mount and successful `/health` response. This proves
the container can start in CI; it is not a live deployment. No production
host, production persistent volume, OAuth credentials, Gumroad token, Ping
configuration, reverse proxy, or Quest 3 test session has been verified.
Do not call the backend or VR world fully operational until the above checks
pass.


## Same-origin proxy implementation

A narrowly scoped Cloudflare Worker source is now available at
`infra/cloudflare/ghostcorp-api-proxy.js`; deployment instructions are in
`docs/CLOUDFLARE-API-PROXY.md`. Configure Worker routes only for
`/auth/*`, `/api/*`, `/webhooks/*`, `/health`, and `/ready`, and set
`BACKEND_ORIGIN` to the verified HTTPS backend origin. Do not route all of
`ghostcorpnet.com/*` through the Worker, because that would intercept the
existing static site. The Worker is source-only until the Cloudflare zone,
secret binding, route attachment, and live health checks are completed.

## Hosting account inspection (2026-11-28)

The connected Render workspace was inspected. It contains free services for
other repositories, but no service connected to the existing GhostCorp
backend repository. No service was created or repurposed. A free sleeping
service with ephemeral filesystem is not acceptable for the current SQLite
backend: the `/data` volume must survive restarts and deployments. Do not
proceed on ephemeral storage or select a paid plan without owner approval.

The connected Supabase account has an organization but no existing project.
No project was created. A persistent Postgres project alone would not host
the FastAPI application, and the current backend is SQLite-based; any
Postgres migration must be separately designed, tested, and backed up before
using it as production storage.

The worker runner `scripts/run_worker_loop.py` is now available for a host
with a provisioned machine token and local Ollama model. It has bounded task
and runtime limits, HTTPS enforcement for remote API calls, backoff, and
graceful shutdown. It is not deployed or running; it cannot execute model
inference without a host that actually runs Ollama and a compatible model.

## Account inspection update (2026-12-05)

The connected Supabase account now lists an active healthy GhostCorp project;
DB and REST health checks succeeded and two foundation migrations are listed.
This supersedes the earlier historical note that no project existed. It does
not establish that this SQLite application is deployed or connected to that
project, or that customer records have been migrated. The Vercel personal
project listing was empty; team scopes were not checked. No hosting, database,
secrets or payment configuration was changed in this inspection.


## Muse custom connector

The existing FastAPI app now includes a private, least-privilege Muse connector surface. See `docs/MUSE-CONNECTOR.md` for the OpenAPI schema, dedicated token setup, read-only verification, and explicit task-write gate. The connector is not live until a production backend is verified, the private token is configured, and the schema is imported into Muse. Task creation remains disabled by default (`MUSE_CONNECTOR_WRITE_ENABLED=0`).


## Shared GPT, Claude and Muse conversation room

The backend now contains a shared conversation API at
`/api/collaboration/v1`. GPT, Claude and Muse use separate server-side
credentials:

- `GHOSTCORP_GPT_BRIDGE_TOKEN`
- `GHOSTCORP_CLAUDE_BRIDGE_TOKEN`
- `GHOSTCORP_MUSE_BRIDGE_TOKEN`

Each token must be at least 32 characters, unique, generated randomly, and
stored only in the backend host's secret manager. Never reuse
`FEDERATION_ADMIN_TOKEN` or place these values in Git, app configuration
committed to a repository, browser code, or chat messages.

Clients identify themselves with `X-GhostCorp-Client` and authenticate with
`X-GhostCorp-Token`. They can append messages, read the shared message
timeline, poll `GET /api/collaboration/v1/wakeups` for their own pending
notifications, and acknowledge processed notifications through
`POST /api/collaboration/v1/wakeups/ack`. A new message creates a durable
wakeup for the other two clients.

This is a persistent cross-client inbox, not a magic remote-control signal.
A sleeping Claude or Muse application cannot be forced to launch by this API.
Each connector or always-on authorized relay must poll the inbox or receive
an event through a separately deployed notification worker. A provider must
also support an invocation path before an idle model can be started. Messages
appear in the shared GhostCorp room; the API does not inject them into the
native ChatGPT, Claude or Muse chat-history UI.

The API is source code only until the backend is deployed, all three unique
tokens are configured, the three clients are connected, and live read/write
and wakeup delivery tests pass. No provider has been connected or awakened
by a repository commit alone.


## Shared conversation reliability hardening

The follow-up bridge changes add strict per-client token uniqueness checks,
normalized nonblank message validation, payload-aware idempotency, explicit
wakeup IDs for acknowledgements, and oldest-first redelivery of every
unacknowledged wakeup. Clients must acknowledge each processed wakeup; they
must not advance a cursor past unacknowledged notifications.

Writes are bounded to 60 messages per client per hour and 100,000 total
messages. At capacity the API rejects new writes and does not silently delete
messages or pending wakeups. A separate retention/archival policy is required
before increasing these limits.

On Render, the bridge fails closed when its configured SQLite path resolves
under `/tmp`. Render's ephemeral filesystem cannot provide restart-safe
conversation history. The bridge remains unavailable until a persistent
volume or a separately implemented and tested durable database backend is
configured. This is intentional: rejecting writes is safer than accepting
them while falsely promising persistence. No paid plan, volume, database
migration, or production setting is changed by this code change.

Regression tests cover all of these behaviors. Passing CI validates code and
tests only; it does not establish that Render storage, provider credentials,
or live GPT/Claude/Muse relays are configured.


Legacy wakeup clients may continue sending the optional `after_id` query
parameter during migration. The endpoint accepts it as deprecated but ignores
it for delivery: unacknowledged wakeups remain eligible until the client
acknowledges each returned `wakeup_id`. This avoids breaking older polling
clients while preventing cursor-based loss. Message timeline pagination at
`GET /messages` remains cursor-based and unchanged.

The total-message capacity check uses the append-only message table's maximum
primary key rather than a full-table row count. This keeps the capacity guard
bounded as the inbox grows; message deletion is not part of this API.


## Render persistent storage gate

Render provides `RENDER=true`, but that marker alone does not prove a disk
is attached. The bridge therefore rejects SQLite `:memory:` everywhere and,
on Render, rejects all database paths unless
`GHOSTCORP_BRIDGE_PERSISTENT_DIR` explicitly names the verified persistent
disk mount. The configured database path must resolve inside that directory,
and the directory must exist and be writable. Do not set this variable merely
to silence the guard: first attach the disk in Render and verify its mount
path and restart persistence. The current free service configuration has no
persistent disk, so the bridge remains disabled there.
