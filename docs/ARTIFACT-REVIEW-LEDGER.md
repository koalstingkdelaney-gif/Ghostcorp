# Artifact quarantine owner review ledger

## Scope

The existing artifact quarantine workflow now supports one owner-gated review
decision per quarantined artifact:

- `REJECTED`
- `APPROVED_FOR_MANUAL_EXPORT`

Approval is a review record only. It does not export, publish, execute,
declassify, or release the quarantined file. Manual export remains a separate
operator-controlled process outside this endpoint.

## API

Both routes require the existing owner-admin authorization dependency:

- `POST /api/artifacts/quarantine/{artifact_id}/decision`
- `GET /api/artifacts/quarantine/{artifact_id}/decisions`

The POST body contains only the decision value. The decision endpoint is
idempotent for a repeated identical decision. A different decision after a
terminal decision is rejected; the owner must not rewrite history.

## Audit and integrity

The `artifact_review_decisions` table stores the artifact ID, original SHA-256,
prior state, decision, generic owner-admin actor label and timestamp. A unique
constraint allows only one final decision per artifact. SQLite triggers reject
updates and deletes to decision records. The quarantine row's status is updated
inside the same `BEGIN IMMEDIATE` transaction.

Responses contain decision metadata only. They do not include storage paths,
file bytes, or the original artifact name. The original artifact hash is copied
into the immutable decision record.

## Verification boundary

Unit tests cover both decision outcomes, idempotency, terminal-state
immutability, hash preservation, invalid decisions and unknown artifacts.
GitHub Actions run [46869600156](https://github.com/koalstingkdelaney-gif/Ghostcorp/actions/runs/46869600156) passed on code commit `25a475a9afa9957738eff60679b8aa20090565bc`: 202 tests passed (one non-fatal Starlette/httpx deprecation warning), backend container build passed, and persistent-data `/health` smoke test passed. This verifies CI code/build behavior only, not production deployment or real artifact scanning. No malware scanner,
automatic release, automatic export, or deletion workflow is added here.
