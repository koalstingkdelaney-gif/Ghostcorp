# SQLite to Supabase migration mapping

**Status: design only — no records exported or written.** SQLite remains the active source of truth. This document is the required mapping gate before any importer is implemented.

## Scope and source stores

The current FastAPI application has multiple SQLite-backed modules. They may share a configured database path in a deployment, but migration code must inspect the actual runtime paths and table presence rather than assume that every table is in one file.

| SQLite source | Supabase target | Decision |
|---|---|---|
| `divisions` (`app/federation.py`) | `gc_divisions` | Map by stable `slug`; preserve `purpose` via schema extension before import. |
| `machine_agents` (`app/federation.py`) | `gc_agents` | Map by `machine_id`; resolve `division_slug` to destination UUID. **Do not migrate token hashes or raw tokens.** Re-provision credentials separately after an approved cutover plan. |
| `agent_lifecycle` (`app/agent_lifecycle.py`) | `gc_agents.lifecycle_state` plus lifecycle metadata extension | Join by `machine_id`; preserve `cycle`, `last_transition`, `current_goal`, `sleep_reason`, and `updated_at` in added fields or a dedicated table. |
| `agent_tasks` (`app/agent_runtime.py`) | `gc_tasks` | Requires schema extension and explicit status/lease mapping; do not import claimed tasks as active leases. |
| `audit_log` (`app/store.py`) | `gc_audit_events` | Map actor/action/detail conservatively; parse details only when valid JSON, otherwise retain as bounded text in a typed wrapper. |
| Other audit/event tables | `gc_audit_events` or dedicated tables | Inventory each source table and define a table-specific mapping first; do not silently omit events. |
| `dream_artifacts`, `ledger_events`, `world_adaptations`, leads, proposals, jobs, suppressions | Not in current core schema | Out of scope for this core migration. Require separate data classification, retention and schema design; do not place customer/contact data into the agent-core tables. |

## Field-level mapping and blockers

### Divisions

- SQLite `id` is an integer surrogate; Supabase `id` is UUID. Do not copy the integer ID.
- Use `slug` as the deterministic natural key; after an upsert, retain the returned UUID in an in-memory mapping for child rows.
- Map `display_name` and `created_at` directly after validation.
- SQLite `purpose` has no destination column. Add a nullable/default-empty `purpose` column in a reviewed additive migration before any import.
- SQLite status defaults to `PROVISIONED`; Supabase accepts `active|paused|archived`. Preserve source status in a separate `source_status` field and define a reviewed normalized mapping. Do not assume PROVISIONED means active.

### Machine agents and credentials

- Map by `machine_id`; translate `division_slug` to the UUID from the division map.
- Preserve `role`, `created_at`, and a normalized status only after the status mapping is approved.
- **Credential hashes are intentionally excluded.** SQLite uses SHA-256 token hashes; copying them would preserve existing bearer credentials and could create an unsafe cross-system credential boundary. Raw tokens are not recoverable and must never be exported. After cutover approval, issue fresh credentials through the existing owner-controlled provisioning flow and revoke old credentials in a separately reviewed operation.
- Supabase `last_heartbeat_at` has no equivalent in the current `machine_agents` table. Leave it null unless a verified heartbeat source is available.
- The `gc_agents.lifecycle_state` field can be joined from `agent_lifecycle.mode`; missing lifecycle rows remain `INITIALIZING` only if that default is explicitly accepted.

### Agent lifecycle

- Join `agent_lifecycle.machine_id` to `machine_agents.machine_id`.
- Map `mode` to `lifecycle_state` only for the six allowed states.
- Preserve `cycle`, `last_transition`, `current_goal`, `sleep_reason`, and `updated_at` in an additive lifecycle table or columns. These fields must not be dropped merely because the initial core table has no equivalent.
- Dream artifacts and review decisions are a separate review/audit domain and are not part of this core import.

### Agent tasks

SQLite columns: `task_key`, `division_slug`, `required_role`, `task_type`, `payload`, `status`, `claimed_by`, `lease_token_hash`, `lease_until`, `result`, timestamps, `attempt_count`, `max_attempts`, `last_error`.

Supabase currently has: `division_id`, `task_key`, `kind`, `payload`, `status`, `priority`, `attempt_count`, `max_attempts`, `assigned_agent_id`, `lease_token_hash`, `lease_expires_at`, `result`, timestamps.

Required changes before migration:

- Add `required_role`, `last_error`, and a source status/diagnostic field (or an equivalent lossless representation).
- Define the exact status mapping: `queued -> pending`, `completed -> done`, `dead_letter -> dead_letter`. `claimed` must **not** be restored as a live lease: import it as `pending` with lease/assignment fields cleared, or hold it in a quarantine/review table. The owner must choose the policy before importer implementation.
- Map `task_type -> kind`; map `division_slug` through the division UUID map.
- Map `claimed_by` to `assigned_agent_id` only if the machine ID resolves to a destination agent and the task remains leased under an explicitly approved lease-preservation policy. Default policy is to clear assignment and lease fields.
- Never copy `lease_token_hash` into a new active lease. A new lease must be issued by the destination queue after migration.
- SQLite has no priority; use destination default 0.
- Preserve `last_error` and exact source status for reconciliation. Validate payload/result JSON and byte limits before import; invalid or oversized values are quarantined, not truncated.

### Audit events

- Map `audit_log.at -> occurred_at`, `actor -> actor_id`, `action -> action`, and a stable source label such as `sqlite.audit_log` to `resource_type`.
- Use `actor_type=system` only when the source actor cannot be classified reliably; do not infer owner/agent identity from arbitrary strings.
- Store original `detail` as a JSON string field inside `details` if it is not valid JSON. Bound length and redact secrets, tokens, email addresses and customer data before export.
- Preserve original SQLite primary key and source table in `details` for reconciliation, not as the destination identity.
- The current schema's generated identity is destination-local; it is not a replacement for a stable source event key. Add a unique `source_event_key` (or migration ledger table) before relying on idempotent audit imports.

## Migration execution contract (future implementation)

1. Discover all configured SQLite paths and table schemas read-only; record source DB identity, schema version and table counts.
2. Create a consistent SQLite backup using the existing backup mechanism; verify its hash and restore it into an isolated test location.
3. Run a dry-run that emits only redacted counts, unmapped statuses, invalid records, missing foreign keys, payload-size violations and deterministic checksums. No payloads, credentials or customer data in logs.
4. Require an explicit allowlisted table set and a fixed schema version. Refuse unknown columns/status values rather than guessing.
5. Use deterministic natural keys and destination upserts/unique constraints for idempotency. Write an import ledger keyed by source database fingerprint, source table, source primary key and mapping version.
6. Use bounded batches and transactions. On any failed validation, stop the affected table and produce a redacted reconciliation report.
7. Verify counts plus canonical per-record checksums, foreign-key closure, status totals and audit continuity. Counts alone are insufficient.
8. Test restore/rollback against the isolated target. Never delete or mutate the SQLite source during migration.
9. Keep SQLite active. Production dual-write, traffic switching, secret provisioning, credential rotation, and cutover each require a separate explicit owner approval and verified rollback plan.

## Explicit exclusions and safety

- No production writes, live data backfill, dual-write, or cutover are authorized by this design.
- No service-role secret, machine token, lease token, password, private email, lead, or customer record may enter Git, test fixtures, logs, or reports.
- Do not create paid resources or incur charges. Use mocked clients and disposable isolated test data where live credentials/projects are unavailable.
- A row-count match is not migration parity. The importer must demonstrate field preservation, referential integrity, idempotency, redaction, and rollback.
- This mapping is a design artifact, not evidence that any records have been migrated.


## Implemented pure mapping planner

The backend now contains `app/supabase_migration.py`, a pure row-planning module with no database or network access. It currently provides:

- Division status normalization that maps legacy `PROVISIONED` divisions to destination `paused` rather than assuming they are operational.
- Agent identity/lifecycle mapping that never includes the source `token_hash`.
- Task status mapping, explicit handling for claimed tasks (requeue or quarantine), and clearing of all old lease/assignment fields.
- Bounded JSON validation and recursive redaction of common identity and credential fields in task payloads/results and error text.
- Conservative audit actor classification and redaction of common email, bearer-token and secret-assignment patterns.

The planner is not an importer. It does not open SQLite, connect to Supabase, create destination UUID mappings, export data, or perform writes. Its tests use synthetic rows only. Redaction is a safety layer, not a substitute for data classification: future importer work must still allowlist source tables/fields and quarantine unknown or sensitive payloads.
