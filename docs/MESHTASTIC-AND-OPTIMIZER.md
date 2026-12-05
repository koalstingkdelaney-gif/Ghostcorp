# Meshtastic pilot and GhostCorp System Hub advice

## What exists

Two small local foundations, not a deployed product:

1. `scripts.meshtastic_signal` talks to an explicitly selected, locally attached serial Meshtastic radio using the optional official Python package. A human starts each command. It sends only one of two predefined, non-sensitive test signals to an explicit node ID, or listens briefly for these exact signals. It does not scan for radios, broadcast to all, use MQTT, forward arbitrary messages, relay commands, execute instructions, modify radio settings, transmit business/customer data, or keep running in the background.
2. `POST /api/system-hub/optimizer/advice` extends the existing System Hub backend with consent-based, stateless suggestions from **supplied browser observations**. It does not inspect the server/device, collect telemetry automatically, store the request, change settings, delete files, modify startup apps, install drivers, or promise improved performance. The existing website System Hub is a separate repository and is not connected to this new endpoint by this change.

## Meshtastic prerequisites and safety

A radio must actually be attached to a host with a compatible serial port; a cloud server cannot use a nonexistent local USB radio. At least a second properly configured node is needed for an over-the-air test. No radio, gateway, paid hosting, cloud account or Meshtastic service is supplied or configured by this code. The user must own or have operator authorization for all radios/channels, configure the correct region and settings using the official Meshtastic tools, and comply with local radio rules, duty-cycle/airtime limits, channel rules and other participants' consent. Do not use this to flood a network or contact strangers.

The optional package is declared in `requirements-meshtastic.txt`: `meshtastic==2.7.11`. PyPI lists that version as **GPL-3.0-only**; this repository currently has no declared project license. Review the package's license and distribution obligations before combining or distributing anything; no legal conclusion is implied. The ordinary backend does not require the radio package. Install it only in a compatible Python environment after review (Python 3.11/3.12 supported by this project), then verify your radio and official documentation. No library source is vendored in this repository.

## Manual pilot

- Commands require an explicit POSIX `/dev/...` character-device path (symlinks and automatic discovery are rejected). The port user needs access without running the process as root. Windows serial devices and network/BLE radios are not supported by this adapter.
- Enable locally with `GHOSTCORP_MESH_ENABLED=1`. **For transmit**, separately set `GHOSTCORP_MESH_SEND_ENABLED=1`. Defaults are off; neither flag starts a process.
- Example syntax after substituting a real authorized node and port (the examples do not identify or contact a real node):

  ```sh
  GHOSTCORP_MESH_ENABLED=1 python -m scripts.meshtastic_signal listen --port /dev/ttyUSB0 --peer '!12345678' --channel 0 --timeout 15
  GHOSTCORP_MESH_ENABLED=1 GHOSTCORP_MESH_SEND_ENABLED=1 python -m scripts.meshtastic_signal send --port /dev/ttyUSB0 --peer '!12345678' --channel 0 --signal hello
  ```

  `hello` and `check` are fixed ASCII payloads, not free text. `--peer` is an explicit `!` plus eight hex digits; broadcast is refused. Channel index 0–7 is explicit. A send is one queued call with no automatic radio ACK/retry; delivery is **not verified**. There is no software airtime limiter across invocations: keep use manual and sparse and obey the radio/network's rules. Listening ends after at most 30 seconds *after connection*; connection setup may take longer. Only an exact recognized payload from the configured reported node ID/channel is surfaced, and no action is triggered.

- Node IDs and matching packets are **not authenticated** by this adapter and can be spoofed. Do not use them for authorization or as proof of identity, health or delivery. An operator must separately assess channel configuration and security; common/default channels should be treated as public. Never transmit secrets, personal data, private node information or sensitive operational details. Meshtastic/library or OS logs may have their own settings: review and restrict them. No raw packet is intentionally recorded by this adapter.
- Local tests use fake radios and official-library/pubsub interface checks where the optional package is installed. No physical radio, actual link, range, encryption, reception, battery life, regional compliance, or radio firmware was tested.

## System Hub advice API

An explicit user choice can submit a JSON object to `/api/system-hub/optimizer/advice`. Example:

```json
{"consent":true,"online":true,"storage_used_bytes":850000,"storage_quota_bytes":1000000,"api_latency_ms":120.0}
```

All observation fields are optional; storage usage and quota must be provided together and quota must be positive. The endpoint rejects unrecognized fields (such as names, contact information or file lists). It returns conservative suggestions with `stored: false` and `changes_made: false` and `Cache-Control: no-store`; validation errors do not echo inputs. Browser storage quota is **not physical disk capacity** and a single API round-trip is not a full device or network benchmark. Thresholds (85% of reported browser storage quota and 800 ms for one response) are heuristic cues, not diagnoses. On high storage use the user is asked to review storage and back up important data; nothing is deleted.

The endpoint code does not log or persist observations, but deployment-level access logging, proxies, and network metadata remain operator responsibilities. Before public release add request-size limits, rate limiting, abuse monitoring, accessible UI and a privacy notice; the current site does not call this endpoint. Native hardware controls, disk cleanup, CPU tuning, system-wide benchmarking and an installer are not implemented. People should retain control of changes and decide whether to act on suggestions.

## References

- Official library usage and API: https://meshtastic.org/docs/development/python/library/ and https://python.meshtastic.org/mesh_interface.html
- Package metadata and license: https://pypi.org/project/meshtastic/2.7.11/
- Existing System Hub design: `docs/SYSTEM-HUB.md`; distributed-compute boundaries: `docs/DISTRIBUTED-COMPUTE.md`.

A dedicated GitHub CI job installs the optional package and runs the adapter's mock/contract tests on Python 3.12. CI is not a substitute for a real radio, link, regulatory review or end-to-end deployment test.
