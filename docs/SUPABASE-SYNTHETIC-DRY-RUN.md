# Synthetic Supabase migration dry run

## Purpose

`app.supabase_manifest` exercises the existing fail-closed SQLite-to-Supabase
row mappers against built-in synthetic fixtures. It is the next gate after the
read-only SQLite inventory and does not read the configured SQLite database.

Run it from the repository root:

```bash
python scripts/supabase_migration_dry_run.py
python -m pytest -q tests/test_supabase_manifest.py
```

## What it verifies

- Valid synthetic division, machine-agent, task, and audit-event mappings.
- Division foreign-key references for synthetic agents and tasks.
- Explicit requeue handling for a claimed synthetic task, with old lease data cleared.
- Rejection counts for an unknown status, missing foreign key, malformed JSON,
  and an oversized payload.
- Stable SHA-256 checksums over canonical mapped synthetic fixture rows.

The output contains aggregate accepted/quarantined counts and checksums only.
It does not include fixture row payloads, token hashes, lease hashes, or paths.

## Hard boundaries

The command does not open SQLite, contact Supabase, export live records, or
write to any database. `migration_ready` remains false by design. Passing
these tests proves only that the current mapper handles the included
synthetic cases. It does not prove that the live host schema, row contents,
foreign keys, destination schema, or production data are migration-ready.

Next gates remain: run the read-only inventory on the authorized backend host,
review unmapped tables/columns/statuses, verify an encrypted backup with an
isolated restore, then produce a separately reviewed live dry-run plan. No
import, dual-write, cutover, or credential rotation occurs without explicit
owner approval.
