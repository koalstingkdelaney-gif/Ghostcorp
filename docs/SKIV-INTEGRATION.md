# Skiv media vault integration

Muse.ai was renamed to **Skiv** in March 2026. Existing account content, collections, embeds, and API keys remain on the same service. GhostCorp treats this as the media library the owner already uses, not as a new AI provider.

## Design

The first integration is intentionally read-only and owner-only:

- Read the owner's video metadata and collection names from the Skiv API.
- Search the owner's library for speech, on-screen text, objects, actions, sounds, titles, and descriptions.\n- Load a selected video's speech transcript on demand for owner review; transcripts are returned to the browser only and are not persisted.
- Display video metadata and safe links back to owner-accessible Skiv video pages in the existing GhostCorp Action Center. Hidden videos do not receive standalone page links.
- Display matching video IDs and timestamp offsets for in-library search results.
- Keep the Skiv API key in the backend deployment secret manager as \`SKIV_API_KEY\`.
- Authenticate all GhostCorp endpoints with the existing owner-admin gate.
- Never expose the Skiv key, raw provider file IDs, or direct CDN URLs to browser JavaScript.
- Do not upload, rename, delete, share, change visibility, or publish Skiv assets from GhostCorp in this phase.

The Skiv API uses \`https://api.skiv.com\` and a \`Key\` request header. The read paths used here are \`GET /api/files/videos\`, \`GET /api/files/collections\`, and \`GET /api/search?q=...\`.

## Setup

1. In Skiv, open Settings and create an API key.
2. Add that key to the GhostCorp backend host's private environment/secrets as \`SKIV_API_KEY\`.
3. Do not paste the key into GitHub files, the website, a URL, or ChatGPT.
4. Deploy the backend branch through the existing review process.
5. Open the owner Action Center and confirm the status reads connected; then test a harmless search such as a distinctive phrase from one of your own videos.

If the backend is not deployed or the secret is absent, the panel reports that the connection is not configured. No key is requested in the browser.

## Current limitations

- The API key has not been supplied or configured in the deployment environment.
- The connector has not been tested against the owner's live Skiv account.
- This branch change does not deploy the backend or website.
- Search returns matching video IDs and timestamp offsets. Transcript retrieval is on-demand and read-only; the text is not saved in GhostCorp memory.
- GHOSTMIND ingestion of selected transcripts, citations, and owner-approved video notes is a later phase requiring an explicit review/retention workflow.
- The existing \`/api/muse\` custom-connector bridge is separate and remains unchanged. It is for a Muse custom connector to queue bounded GhostCorp research; this Skiv adapter reads the video-hosting library.

## Verification target

Unit tests cover missing keys, authentication failures, safe metadata shaping, collection summaries, timestamp parsing, and query bounds. CI and live account verification remain pending until the commits are checked.
