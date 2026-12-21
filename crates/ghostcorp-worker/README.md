# GhostCorp Rust worker

This executable is an initial authenticated transport client for the existing
FastAPI worker API. It does not create a second queue.

## Supported work

- `worker_health_check` with an empty JSON object payload: requests only this task type from the queue and completes with a small protocol/status result. Non-empty or non-object payloads are failed closed. Other division tasks remain untouched.
- Any other task type: fails closed through the existing queue failure
  endpoint. It does not run shell commands, arbitrary code, plugins, or scripts.

## Runtime prerequisites

1. A GhostCorp backend deployment reachable over HTTPS.
2. A machine identity provisioned by the existing owner-controlled workflow.
3. The machine identity must be active and in the `WORKING` lifecycle state.
4. The machine must belong to the division containing its queued task.

The worker does not provision identities, rotate credentials, or change agent
lifecycle state. Never place the machine token in source control or logs.

## Configuration

- `GHOSTCORP_WORKER_API_URL`: backend origin, for example
  `https://api.example.com`. HTTPS is mandatory except for loopback development.
- `GHOSTCORP_MACHINE_TOKEN`: provisioned machine bearer token.
- `GHOSTCORP_WORKER_POLL_SECONDS`: optional polling interval from 1 to 60;
  defaults to 5 seconds.

Build and run from the repository root:

```sh
cargo build -p ghostcorp-worker --release
GHOSTCORP_WORKER_API_URL=https://api.example.com \
GHOSTCORP_MACHINE_TOKEN='(inject from a secret manager)' \
cargo run -p ghostcorp-worker --release
```

The process is not deployed or supervised by this repository. Use a managed
service or system supervisor for production, configure restart/backoff and
resource limits, and verify the actual backend before claiming live operation.
