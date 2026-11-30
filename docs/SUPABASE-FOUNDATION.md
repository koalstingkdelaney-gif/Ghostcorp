# Supabase foundation

## Project

- Project: `GhostCorp`
- Project ref: `kzvqvdryhnshzfrqbhnz`
- Region: US East
- Dashboard: https://supabase.com/dashboard/project/kzvqvdryhnshzfrqbhnz

## Applied schema

The first migration is `supabase/migrations/20261130090000_ghostcorp_core_foundation.sql`.
It creates four empty, namespaced tables:

- `gc_divisions` — business divisions and their status.
- `gc_agents` — machine identities, division membership, token hashes and lifecycle state.
- `gc_tasks` — durable task records, bounded retries, leases and results.
- `gc_audit_events` — structured operational audit events.

All four tables have row-level security enabled. No browser-facing policies are created, and table privileges are revoked from `anon` and `authenticated`; direct browser reads/writes are therefore denied. The server-side `service_role` is granted access and must remain secret. Never put it in website JavaScript, VR assets, Git, public logs or a user-facing response.

## Current integration status

- **Verified:** Supabase project created and healthy; migration applied; all four tables visible with RLS enabled; all four tables currently contain zero rows.
- **Not connected:** The existing FastAPI application and its feature modules still use SQLite. No production code reads or writes these Supabase tables yet.
- **Not migrated:** Existing SQLite records have not been copied. Do not point production traffic at this schema until the adapter, migration/backfill plan, consistency checks and rollback path are implemented and tested.
- **Not deployed:** No backend host, service-role secret, or live Supabase connection has been configured.
- **Security note:** The current advisor reports an informational RLS-enabled/no-policy finding. This is intentional deny-by-default for browser roles; privileged access is reserved for a private backend. Revisit with an explicit least-privilege policy design before any authenticated browser access is introduced.

## Safe activation sequence

1. Add a server-only Supabase adapter with strict timeouts and explicit enable/disable configuration.
2. Add integration tests using a disposable test project or isolated schema; test denied browser-role access and authorized server operations.
3. Implement a repeatable, idempotent SQLite-to-Postgres backfill with row counts and checksums.
4. Keep SQLite as the active source until parity checks pass and an owner-approved cutover/rollback plan is ready.
5. Configure the service-role secret only in the backend host's private environment and verify a live health check without exposing credentials.

No credentials belong in this repository. The existing $0 paid-spend default and owner approval gates remain in force.


## Additive migration metadata extension (2026-11-30)

A second migration, `supabase/migrations/20261130120000_ghostcorp_migration_metadata.sql`, has been applied. It adds the source-preservation fields required by the migration mapping design:

- Division purpose and original status.
- Agent original status and lifecycle cycle/transition/goal/reason timestamps.
- Nullable agent token hash so identity-only rows do not require copying old bearer credentials.
- Task required role, last error, original status and source SQLite task ID.
- Audit source event key/table/primary key, with a unique partial index for idempotent imports.

This was a schema-only change. Supabase inspection verified the columns exist, RLS remains enabled on all four tables, and all four tables remain empty. No SQLite rows, token hashes, lease hashes, or customer data were copied. SQLite remains the active source of truth. The existing informational RLS-enabled/no-policy advisor finding remains intentional deny-by-default for browser roles.
