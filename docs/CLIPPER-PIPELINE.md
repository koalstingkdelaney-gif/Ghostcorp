# GhostCorp Automated Clipper

## Goal

Turn owner-authorized long-form media into a repeatable short-form production
pipeline for YouTube Shorts, TikTok and Instagram Reels. The pipeline should
produce multiple independently editable 9:16 clips, accurate captions, platform
metadata and an owner-review queue.

## Pipeline

1. **Ingest** — accept an owner-uploaded file or an explicitly authorized media
   URL. Record source owner, license/permission basis, source hash, duration,
   language, and retention deadline. Reject unsupported or oversized media.
2. **Transcribe** — create a timestamped transcript with speaker labels where
   available. Keep transcript provenance linked to the source asset.
3. **Find moments** — rank windows using hook strength, completeness, specificity,
   contrast, speech density, and context. Never rely on virality scores alone.
4. **Editorial checks** — detect cut-off sentences, missing context, duplicate
   moments, sensitive/private information, copyrighted music, and claims that
   need fact-checking. Route uncertain clips to review.
5. **Render** — produce 1080x1920 H.264/AAC MP4, safe-zone-aware captions,
   normalized audio, readable title cards, and a clean no-caption variant when
   requested. Preserve source audio unless the editor explicitly selects a
   licensed replacement.
6. **Package** — create per-platform title, description, hashtags and thumbnail
   suggestions. Do not invent endorsements, claims or performance guarantees.
7. **Review** — owner can approve, reject, trim, retitle, or request a rerender.
   Keep a provenance record for every edit.
8. **Publish** — only after an explicit per-channel authorization and a verified
   connected account. Default is draft/export only. Never auto-publish from an
   ingest event.

## Quality gates

- Every clip has source ID/hash, source time range, transcript excerpt, model or
  rule version, render settings, and reviewer decision.
- Captions are aligned to speech and checked for names, numbers and punctuation.
- No clip may silently remove context in a way that changes the speaker's claim.
- De-duplicate overlapping candidates and avoid repeated clips from the same
  source in one batch.
- Keep a human review step for uncertain speech, medical/legal/financial claims,
  private people, minors, and rights ambiguity.
- Respect platform limits and content rights. Do not scrape private accounts or
  bypass platform access controls.

## Architecture and cost controls

- Keep the planner provider-neutral. Transcription and render adapters are
  optional and disabled until configured.
- Prefer local FFmpeg for deterministic rendering where available; use remote
  AI services only behind explicit provider configuration and spend limits.
- Queue work with stable idempotency keys, leases, bounded retries and dead
  letters. Record each transition in the existing audit system.
- Apply per-source duration, file-size, clip-count, worker-time and storage caps.
- Retain original media only for the configured period; support owner deletion.
- No API keys, OAuth tokens, media URLs containing credentials, or raw private
  transcripts in logs.

## Initial implementation

`app/clipper.py` provides deterministic transcript-window ranking and a
platform render-plan builder. It does not ingest, transcribe, render, publish,
or create background workers. Integration into FastAPI, persistent clip job
storage, FFmpeg execution, provider adapters, UI and end-to-end tests remain
separate implementation gates.

## Acceptance criteria for the complete flow

- Upload/import works with authorization, size limits and provenance.
- A transcript is generated and stored with source linkage.
- Candidate ranking is deterministic and tested against fixtures.
- Render worker produces valid files and verifies codec, dimensions, duration,
  caption timing and audio levels.
- Retry behavior is idempotent; failures are visible and recoverable.
- Owner review is required before publication.
- Publishing is channel-scoped, opt-in, auditable and tested in sandbox mode.
- CI covers malicious filenames, malformed timestamps, oversized payloads,
  duplicate jobs, worker crashes, and deletion/retention behavior.


## Local FFmpeg renderer (increment 2)

`app/clipper_render.py` adds a shell-free local-media adapter. It probes local
files with ffprobe, validates source duration and clip bounds, builds an
argument-list FFmpeg command for vertical H.264/AAC MP4 output, and rejects
network URLs, symlink sources, output collisions and non-MP4 destinations.
Rendering is an explicit function call, not a background worker. It does not
burn captions, perform face-aware reframing, publish, or upload files. A real
media fixture and installed FFmpeg/ffprobe are still required for end-to-end
render verification. Unit tests validate command construction without
requiring FFmpeg.

The renderer now probes the produced MP4 after FFmpeg exits and rejects output
that is not H.264 at exactly 1080x1920 or whose duration differs from the
requested window by more than one second. FFmpeg is invoked with no-overwrite
semantics, and non-finite clip timestamps are rejected before execution. This
is still a local render primitive, not a complete ingest/transcribe/queue flow.

## Timestamped caption formatting (increment 3)

`segments_to_srt` converts supplied transcript segments into deterministic
SubRip captions, retaining optional speaker labels and wrapping long lines.
It validates finite timestamps, chronological ordering, non-empty text and
line-width bounds. It is a formatter only: no speech recognition, word-level
alignment, transcription accuracy check, or caption burn-in is implemented.

## Existing FastAPI integration (increment 4)

The clipper is now mounted into the existing FastAPI application under the
owner-admin-gated `/api/clipper` routes. It reuses the current
`require_federation_admin` identity gate and global `guard_mutation` pause
switch. No parallel application or new database is introduced.

- `GET /api/clipper/status` reports planner, caption formatter, local tooling,
  configured media roots, transcription, worker and publishing readiness.
- `POST /api/clipper/plan` accepts bounded timestamped transcript segments,
  ranks candidates, emits platform render plans and deterministic SRT captions.
  It formats supplied transcript text; it does not transcribe media.
- `POST /api/clipper/render` renders an owner-selected time range from a
  relative filename inside the configured private source directory. Path
  traversal, hidden path components, symlinks, hard links and untrusted
  directories are rejected. Source media is capped at 2 GiB and clips at
  180 seconds. Output is written only to the configured private output root.

Configure `GHOSTCORP_CLIPPER_SOURCE_ROOT` and
`GHOSTCORP_CLIPPER_OUTPUT_ROOT` in the trusted backend environment. Both
directories must already exist as real directories with mode 0700 or stricter.
The API does not create them and does not accept remote URLs. Place only
owner-authorized source media in the source directory.

This increment does not yet provide a browser upload UI, persistent clip job
queue, transcription provider, background worker, caption burn-in, face-aware
reframing, or social publishing. Those capabilities must be connected through
the existing control plane and worker architecture in later increments.
