# Android node quick start (Termux)

**Current scope:** the first Android bootstrap connects an enrolled phone to the GhostCorp coordinator and reports presence/health. It does **not** provide remote shell, screen control, arbitrary file access, workload execution, or guaranteed 24/7 hosting. Those require a separately reviewed command protocol and an authenticated ChatGPT/MCP connector.

## Prerequisites

- An Android phone you own or are authorized to administer.
- Termux from a trusted distribution source.
- A deployed GhostCorp backend with HTTPS and the existing compute-contributor endpoints.
- A node enrollment that has been explicitly approved by the GhostCorp owner.
- The one-time node token returned by the approval endpoint.

The current repository does not establish a verified production backend URL. Do not guess one or paste tokens into chat, Git, screenshots, or public issue comments.

## Install

After the installer has been merged to the trusted default branch, open Termux and run:

```sh
pkg install -y curl
curl -fsSL https://raw.githubusercontent.com/koalstingkdelaney-gif/Ghostcorp/main/scripts/install_android_node.sh -o install_ghostcorp_node.sh
bash install_ghostcorp_node.sh
```

The script installs Python and Git, downloads the GhostCorp repository, installs the small HTTP client dependency, asks for the coordinator HTTPS origin and approved node token, stores the token under `~/.config/ghostcorp-node/` with owner-only permissions, and starts the existing presence agent in the foreground.

## Enrollment contract

The coordinator's existing API uses:

1. `POST /api/platform/compute/enroll` with `display_name`, `consent_version: "ghostcorp-compute-v1"`, `terms_accepted: true`, and bounded resource declarations.
2. Owner approval through `POST /api/platform/compute/{node_id}/approve`, protected by `FEDERATION_ADMIN_TOKEN`. The node token is returned once.
3. The phone posts authenticated heartbeats to `POST /api/platform/compute/heartbeat`.

Enrollment is pending until owner approval. The token must be stored locally and never shared with the assistant. Revocation is available through the owner-protected endpoint.

## Operating notes

- This is a foreground process. Android may suspend or kill it when Termux is backgrounded or battery restrictions apply.
- Stop it with Ctrl+C. To withdraw, stop the process and securely delete the local token file.
- The coordinator must use a persistent database. A free host with ephemeral storage is not suitable for durable node enrollment unless its database is external and persistent.
- A heartbeat means only that the node can reach the coordinator. It does not prove remote execution, hosting, or availability of other phone features.
