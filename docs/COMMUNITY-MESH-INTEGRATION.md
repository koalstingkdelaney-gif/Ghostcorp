# GhostCorp community mesh integration

**Status:** architecture specification; not deployed. This extends the existing distributed-compute and Meshtastic designs.

## Decision

Community mesh networking is a first-class GhostCorp integration target. Support both:

1. **Community-owned IP mesh / wireless ISP networks** that provide ordinary IP connectivity through member-operated routers, rooftop radios, gateways and servers.
2. **Off-grid low-bandwidth radio meshes** such as Meshtastic/LoRa for small status, alert, discovery and coordination messages.

These are complementary but not interchangeable. An IP mesh can carry normal encrypted application traffic where a gateway has upstream internet. A LoRa mesh is not an internet replacement or general compute transport.

## Existing GhostCorp foundations

- docs/DISTRIBUTED-COMPUTE.md defines coordinator, worker leases, sandboxing, external-node trust and the strict Meshtastic boundary.
- docs/MESHTASTIC-AND-OPTIMIZER.md documents the optional Meshtastic adapter and hardware/operator prerequisites.
- app/system_hub.py tracks consented installations and their credential/heartbeat lifecycle.
- docs/DEVICE-MESH.md describes opt-in device presence; it is not a deployed peer-to-peer network.
- The platform registry currently marks mesh communications as planned.

These foundations do not mean GhostCorp is already connected to any community mesh, server, router, radio or gateway.

## Integration model

### A. Network directory and partnership adapter

Maintain a curated directory of community mesh projects and operator-published connection instructions. Each entry records project name, public website and operator contact; network type; published peering or guest-access policy and approval status; supported protocols and gateway requirements; geographic coverage at community-approved coarse granularity; fees, hardware requirements, restrictions and last verification date.

Do not scan private networks or infer that a visible SSID, radio node or open port is an invitation. Join only through published onboarding or explicit operator approval.

### B. IP mesh gateway connector

Where the network operator permits a GhostCorp service or node, connect through a normal routed IP gateway, VPN, or operator-approved peering arrangement. Use outbound authenticated TLS for GhostCorp APIs and workload control. Keep the coordinator and authoritative database on trusted durable infrastructure. Use participating servers for explicitly approved, non-sensitive, sandboxed workloads. Respect network egress, bandwidth, fair-use and acceptable-use limits.

A community mesh connection does not itself provide free upstream internet. Some networks are local-only; others have one or more separately funded internet gateways.

### C. Radio mesh bridge

For Meshtastic/LoRa or similar low-bandwidth networks, allow only small, non-sensitive messages: gateway discovery and coarse availability; short health/status signals; emergency or maintenance alerts; queue summary identifiers, not job payloads.

Never send secrets, customer records, credentials, model weights, large artifacts, database traffic or arbitrary shell commands over radio mesh. Any MQTT bridge must be configured and authorized by the network operator. Respect radio region, duty-cycle, airtime, channel and encryption rules.

### D. Node trust and workload controls

- Every GhostCorp node must be enrolled by an authorized operator or device owner.
- Use unique short-lived credentials, rotation, revocation and append-only audit events.
- Require signed, typed, allow-listed job manifests; no arbitrary remote command execution.
- Enforce CPU, memory, disk, time, concurrency and network ceilings at the worker.
- Keep customer data, secrets, payment data and owner credentials off community/volunteer nodes.
- Verify results and quarantine nodes that fail integrity or health checks.
- Show public aggregate counts and coarse regions only with operator consent; never publish home addresses, personal IPs or precise device locations.

## Rollout

1. Build the community network directory and operator-approved onboarding workflow.
2. Add a read-only capability/health adapter for documented network gateways.
3. Implement and test the radio status bridge using mock transports first; hardware tests require authorized, compatible radios and a second node.
4. Add IP gateway integration only after an operator approves the route and security model.
5. Connect approved community-hosted compute to the existing distributed-compute scheduler after sandbox and workload governance gates pass.
6. Run a small operator-approved pilot; verify pause, revoke, isolation, failover and data boundaries before expanding.

## Acceptance criteria

- No network is joined or scanned without an explicit invitation, published onboarding route or operator approval.
- Network type, upstream connectivity, cost and usage restrictions are visible before use.
- Radio mesh transports only allow-listed small messages.
- IP mesh workloads use authenticated encrypted transport and enforce the same job policy as other external nodes.
- No external/community node becomes the sole source of truth for business data.
- Disconnect and credential revocation stop new work and invalidate the node.
- Documentation and dashboards distinguish configured, connected, healthy and verified states.

## Current state

This document records the integration decision and engineering plan. It does not provision a mesh server, establish peering, install radios, connect GhostCorp to a community network, or make any device available. Those steps require the relevant network operator's published process or explicit authorization.