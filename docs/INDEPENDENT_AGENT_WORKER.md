# Independent GhostCorp agent worker

The API container only serves the API. This worker is a separate, long-running
process and continues when Spectre is closed or the phone is powered off.

## Requirements

- An always-on host with the GhostCorp repository and Python dependencies.
- The existing GhostCorp API deployed with durable storage.
- A local Ollama service on the worker host, with a model already pulled.
- One provisioned machine agent in the correct division and role.

The worker uses the machine bearer token returned once by the owner-only
`POST /api/federation/agents` provisioning route. Store it as a host secret;
never put it in the Android app, Git, logs, or task payloads.

## Start

```sh
python -m pip install -r requirements.txt
ollama pull <your-model>
export GHOSTCORP_API_URL=https://<your-api-host>
export GHOSTCORP_MACHINE_TOKEN=<provisioned-machine-token>
export GHOSTCORP_OLLAMA_MODEL=<installed-model-name>
export GHOSTCORP_OLLAMA_URL=http://127.0.0.1:11434
python -m scripts.agent_worker
```

Use your host's process supervisor (for example systemd or a container restart
policy) to restart the worker after host reboots. Keep the token in the host's
secret manager/environment, not in a checked-in file.

## Task contract and safeguards

Only the gateway's allowlisted task types are accepted:
`research_summary`, `classify`, `code_review`, and `draft_internal`.
Queue payloads must contain a non-empty `prompt`; privacy defaults to
`internal`. Restricted and financial data are rejected. The worker cannot
execute tools, publish content, send messages, spend money, or make payments.
Failed tasks are not marked successful: their leases expire and the queue's
bounded retry/dead-letter policy applies.

## Production limitations

This is an executable worker, not proof of deployment. API and worker must use
the same durable database-backed API; Ollama must be available on the worker
host. A free host may sleep or impose quotas. Configure persistent storage,
TLS, monitoring, backups, and restart supervision before relying on 24/7
operation. This worker does not make an Android device an always-on server.
