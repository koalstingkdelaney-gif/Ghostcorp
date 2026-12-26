# Android node quick start (Termux)

**Current scope:** the first Android bootstrap connects an enrolled phone to the GhostCorp coordinator and reports presence/health. It does **not** provide remote shell, screen control, arbitrary file access, workload execution, remote software updates, or guaranteed 24/7 hosting. Those require separately reviewed protocols and an authenticated ChatGPT/MCP connector.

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

The script installs Python and Git, downloads the GhostCorp repository, installs the HTTP client dependency, validates the coordinator as an HTTPS origin, and asks for an approved node token only if one is not already stored. The token is stored under `~/.config/ghostcorp-node/` with owner-only permissions. Re-running the installer reuses the existing token instead of overwriting the only copy.

## Enrollment contract

The coordinator's existing API uses:

1. `POST /api/platform/compute/enroll` with `display_name`, `consent_version: "ghostcorp-compute-v1"`, `terms_accepted: true`, and bounded resource declarations.
2. Owner approval through `POST /api/platform/compute/{node_id}/approve`, protected by `FEDERATION_ADMIN_TOKEN`. The node token is returned once.
3. The phone posts authenticated heartbeats to `POST /api/platform/compute/heartbeat`.

Enrollment is pending until owner approval. The token must be stored locally and never shared with the assistant.

## Updating and withdrawing

- The current bootstrap does not yet implement remote software updates. Future update delivery must use signed packages, integrity and compatibility checks, staged installation, and rollback.
- This is a foreground process. Android may suspend or kill it when Termux is backgrounded or battery restrictions apply.
- Stop the process with Ctrl+C.
- To withdraw, have the owner revoke the node credential through `POST /api/platform/compute/{node_id}/revoke` using the owner-authenticated control plane. Then stop the process and securely delete `~/.config/ghostcorp-node/node.token`. Deleting the local file alone does **not** revoke the server-side credential.
- The coordinator must use a persistent database. A free host with ephemeral storage is not suitable for durable node enrollment unless its database is external and persistent.
- A heartbeat means only that the node can reach the coordinator. It does not prove remote execution, hosting, or availability of other phone features.
