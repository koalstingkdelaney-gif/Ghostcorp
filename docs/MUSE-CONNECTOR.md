# Muse custom connector bridge

## Implemented API surface

The existing FastAPI application exposes a dedicated connector surface:

- `GET /api/muse/openapi.json` — public connector schema for import into a compatible custom-connector builder.
- `GET /api/muse/v1/status` — authenticated runtime and connector status.
- `GET /api/muse/v1/divisions` — authenticated list of provisioned divisions.
- `POST /api/muse/v1/tasks` — authenticated, bounded internal research task submission.

Authentication uses the dedicated `X-Muse-Connector-Key` header. It is separate from
`FEDERATION_ADMIN_TOKEN`, GitHub OAuth sessions, machine-agent credentials, and
all third-party provider credentials. Never put this key in browser JavaScript,
a public VR asset, a URL, Git, or a chat message.

## Safe defaults

- `MUSE_CONNECTOR_TOKEN` must be configured as a private deployment secret with
  at least 32 characters. Without it, authenticated routes fail closed.
- `MUSE_CONNECTOR_WRITE_ENABLED=0` by default. Read operations can be enabled
  after the token is configured; task submission remains disabled until the
  owner explicitly enables it in the hosting secret manager.
- Task submission accepts only `researcher` or `analyst` roles and the
  `research_summary` task type.
- The bridge forces `tools_enabled=false`, `external_contact=false`, and
  `spend_allowed=false`, with a 900-token output ceiling.
- The bridge cannot create divisions or agents, claim tasks, send messages,
  publish content, trigger payments, access account credentials, or alter
  Muse settings.
- The existing global pause switch still blocks task submission.
- The queue only accepts work. A separately deployed and configured GhostCorp
  worker must claim it; a successful HTTP response does not mean a task ran.

## Connect Muse

1. Deploy the existing GhostCorp backend with a verified HTTPS origin and
   configure `MUSE_CONNECTOR_TOKEN` in the host's private secret manager.
2. Keep `MUSE_CONNECTOR_WRITE_ENABLED=0` for initial connection testing.
3. Open `https://YOUR-BACKEND-HOST/api/muse/openapi.json` and import that
   schema into Muse's private Custom Connector workflow if its builder accepts
   OpenAPI 3.1 and API-key headers.
4. Configure the connector's secret header as `X-Muse-Connector-Key` using
   the same private token. Do not paste the token into a public description or
   a shared document.
5. Test `getGhostCorpStatus` and `listGhostCorpDivisions`. Verify the
   returned runtime state and confirm no private customer or owner records are
   exposed.
6. Leave task creation disabled until the owner has reviewed the prompt,
   worker isolation, spend controls, audit trail, and deployment health. If
   approved, set `MUSE_CONNECTOR_WRITE_ENABLED=1` in the private host
   environment, redeploy, and test only with a non-sensitive research prompt.

Muse's connector platform submission is a separate process. This backend
implementation does not submit the connector to Muse's public catalog, create
a connector inside the Muse account, or prove that the deployed backend is
reachable. Private connector configuration must still be completed in Muse.

## Deployment verification still required

- Production HTTPS backend URL and persistent storage are verified.
- Secret is configured outside Git and can be rotated.
- `/health`, `/ready`, and the Muse endpoints are tested against production.
- Muse imports the schema and authenticates successfully.
- Queue submission is tested only after explicit owner enablement.
- Worker availability and task completion are independently verified.

Do not describe the Muse bridge as live until these checks pass.
