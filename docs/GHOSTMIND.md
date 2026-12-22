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
- Dispatch into the existing `AgentRuntime` queue as the already-approved `research_summary` task type, assigned to a `researcher` role in an existing GhostCorp division.
- Supplies the existing worker with an explicitly `internal` prompt and bounded output-token limit. The existing worker can call only the loopback-only local model gateway; that gateway remains disabled unless separately configured.
- Private idea listings include the underlying queue status and completed worker result when available.
- Queue payloads declare `sandbox_only` and list actions that require further approval.
- Audit events for capture and dispatch.
- $0 default spend; the existing local-only worker path has no cloud fallback and executes no tools or code.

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
- GHOSTMIND dispatch now uses the existing worker-compatible `research_summary` task type. Actual model generation occurs only if a configured worker claims the task and the loopback-only Ollama gateway is enabled; both are separate deployment prerequisites.
- A queued task is not proof that an agent ran. Existing provisioned agents/workers and a persistent host are separate prerequisites.
- The sandbox flag in the task payload is a workflow policy declaration, not a substitute for host/container isolation. Do not execute untrusted code until the existing sandbox and workload-governance gates are enforced by the worker.
- Agents may research and prepare artifacts only within their existing scoped tools. Spending, outbound contact, publication, secrets access and production changes remain blocked pending explicit authorization.
- Raw thought-like content is private owner data. Keep endpoints owner-authenticated, use HTTPS, configure deployment secrets outside Git, and apply retention/export/deletion controls before production use.

## Next implementation gates

1. Run the new tests and the complete CI suite.
2. Add an owner-facing mobile/web capture surface with push-to-talk and explicit capture state.
3. Verify worker execution with the local model gateway enabled in a controlled environment; confirm blocked-policy results and queue lifecycle are visible.
4. Enforce sandbox, quotas, artifact quarantine and provenance before adding any code-building or tool-using agents.
5. Add encrypted memory export/deletion and retention controls.
6. Evaluate EEG hardware and SDKs using documented consent, local signal processing, calibration, confidence thresholds and false-activation testing.
7. Add Quest 3 and website integration only after API auth, privacy and performance tests pass.

## Lifecycle truth

A captured idea is `CAPTURED`. Dispatch moves it to `QUEUED_FOR_SANDBOX`. It does not become `WORKING` or `COMPLETED` until an authenticated worker claims and completes the corresponding task. Never represent a queue record as a live agent or a deployed feature.
