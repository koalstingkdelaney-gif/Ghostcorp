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

## Optional Linux service supervision

A hardened systemd unit template is provided at
`deploy/systemd/ghostcorp-worker.service`. It restarts the worker after
unexpected exits and applies operating-system resource ceilings and filesystem
protections. It does not provision a machine identity or make a backend
available.

Example installation on an authorized Linux host:

```sh
cargo build -p ghostcorp-worker --release
sudo install -D -m 0755 target/release/ghostcorp-worker /opt/ghostcorp/bin/ghostcorp-worker
sudo install -d -m 0700 /etc/ghostcorp
sudo install -m 0600 /dev/null /etc/ghostcorp/worker.env
sudoedit /etc/ghostcorp/worker.env
```

Set only the three configuration variables documented above in the root-owned
environment file. Never commit that file or paste its token into chat. Then
install and enable the service:

```sh
sudo install -D -m 0644 deploy/systemd/ghostcorp-worker.service /etc/systemd/system/ghostcorp-worker.service
sudo systemctl daemon-reload
sudo systemctl enable --now ghostcorp-worker
sudo systemctl status ghostcorp-worker
```

To stop it, run `sudo systemctl disable --now ghostcorp-worker`. Logs are
available with `sudo journalctl -u ghostcorp-worker`. The service template
limits memory to 256 MiB, CPU to 50 percent, and tasks to 32. Adjust those
ceilings only after measuring the host and workload.

**Shutdown behavior:** the worker now traps SIGINT and SIGTERM, stops polling,
and checks for shutdown before acknowledging a claimed health-check task. If a
task has already been claimed, it uses the existing authenticated `/fail`
endpoint to return it to the queue. This currently counts as a failed attempt
under the queue's retry policy, so repeated forced shutdowns can exhaust the
task's retry budget. A dedicated non-attempt-consuming lease-release operation
is still a production hardening item. If the backend is unreachable during
shutdown, the lease expires and the existing queue recovery path applies.

The process is not deployed or supervised by this repository. Use a managed
service or system supervisor for production, configure restart/backoff and
resource limits, and verify the actual backend before claiming live operation.
