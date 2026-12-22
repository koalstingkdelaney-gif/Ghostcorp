# GHOSTMIND — software-first thought-to-work system

**Implementation status:** initial API slice committed on `feature/ghostmind-thought-engine`.
**Deployment status:** not deployed or connected to a running client.
**Neural decoding:** not implemented. This system does not read arbitrary private thoughts.

## What exists in this slice

- Owner-authenticated endpoints under `/api/ghostmind`.
- Explicit-consent capture for typed text, voice transcripts, and already-decoded neural-event metadata.
- Persistent idea records in the existing GhostCorp SQLite database.
- Lightweight intent labels (build, research, business, design, plan, general).
- Owner-only idea listing and status.
- Dispatch into the existing `AgentRuntime` queue, using an existing GhostCorp division.
- Queue payloads declare `sandbox_only` and list actions that require further approval.
- Audit events for capture and dispatch.
- $0 default spend; no external model or cloud fallback is invoked.

## API

- `GET /api/ghostmind/status` — private capability, queue and division status.
- `GET /api/ghostmind/ideas?limit=50` — private captured ideas.
- `POST /api/ghostmind/ideas` — capture an idea. Requires `consent_to_store: true`.
- `POST /api/ghostmind/ideas/{idea_id}/dispatch` — enqueue a bounded task in an existing division.

Example capture:

```json
{
  "capture_kind": "text",
  "content": "Research a private VR developer workbench",
  "privacy_class": "internal",
  "consent_to_store": true
}
```

Voice is currently represented by a transcript supplied by an authorized client. A future BCI adapter may submit only a decoded event label, source-device label and confidence score. Raw EEG samples are not accepted or stored by this API.

## Current boundaries

- The capture API is not a mind-reading system. Non-invasive consumer EEG can expose limited measured signals or trained-command classifications, not unrestricted internal language.
- No microphone listener, always-on background capture, EEG driver, Quest integration, or mobile client is included in this first slice.
- No model is invoked automatically. The existing local Ollama gateway remains independently disabled by default and is not yet connected to GHOSTMIND.
- A queued task is not proof that an agent ran. Existing provisioned agents/workers and a persistent host are separate prerequisites.
- The sandbox flag in the task payload is a workflow policy declaration, not a substitute for host/container isolation. Do not execute untrusted code until the existing sandbox and workload-governance gates are enforced by the worker.
- Agents may research and prepare artifacts only within their existing scoped tools. Spending, outbound contact, publication, secrets access and production changes remain blocked pending explicit authorization.
- Raw thought-like content is private owner data. Keep endpoints owner-authenticated, use HTTPS, configure deployment secrets outside Git, and apply retention/export/deletion controls before production use.

## Next implementation gates

1. Run the new tests and the complete CI suite.
2. Add an owner-facing mobile/web capture surface with push-to-talk and explicit capture state.
3. Connect dispatch to a worker that enforces the existing sandbox, quotas, artifact quarantine and provenance.
4. Connect the already-existing local-only model gateway behind explicit model approval and task/privacy policy.
5. Add encrypted memory export/deletion and retention controls.
6. Evaluate EEG hardware and SDKs using documented consent, local signal processing, calibration, confidence thresholds and false-activation testing.
7. Add Quest 3 and website integration only after API auth, privacy and performance tests pass.

## Lifecycle truth

A captured idea is `CAPTURED`. Dispatch moves it to `QUEUED_FOR_SANDBOX`. It does not become `WORKING` or `COMPLETED` until an authenticated worker claims and completes the corresponding task. Never represent a queue record as a live agent or a deployed feature.
