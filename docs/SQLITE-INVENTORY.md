# SQLite source inventory

## Purpose

`app.sqlite_inventory` inspects the configured GhostCorp SQLite database in
strict read-only mode. It is an offline inventory aid for migration planning,
not a migration, backup, or deployment operation.

## Run on the backend host

From the repository root, with the same `AGENCY_DB_PATH` setting used by the
running service:

```bash
python -m app.sqlite_inventory
```

The command prints a JSON inventory to standard output. It does not print the
database path, read row values, or modify the source. It reports:

- SQLite `user_version` and `application_id`
- quick integrity-check result
- tables, columns, nullability, hashed default definitions, primary-key positions and hidden/generated columns
- indexes and foreign-key declarations
- aggregate row counts
- bounded distinct-value/count summaries for columns named `status` or `mode`
- hashes of schema definitions and a deterministic fingerprint over schema
  metadata plus table counts

The fingerprint intentionally excludes row contents and the filesystem path.
It changes when schema definitions or aggregate table counts change; it is not
a cryptographic attestation of the underlying data.

## Current application database layout

The FastAPI application loads one `AGENCY_DB_PATH` setting and passes that
same path to its primary store and the registered customer-feedback,
product-pipeline, Gumroad-sales, website-service, federation, simulation-ledger,
agent-runtime, build-journal, agent-world, lifecycle, platform-registry,
workload-quota, workspace, and artifact-quarantine stores. Owner sessions
also read `AGENCY_DB_PATH`. These components create their own tables in the
same SQLite file. The inventory must be run against the actual configured
host file to establish which tables exist and how many records they contain.

The `EXISTING_LEADS_PATH` and `EXISTING_OPTOUTS_PATH` settings are separate
optional import-source paths; this inventory does not inspect those files.
It also does not discover other SQLite files elsewhere on a host.

## Safety boundaries

- Existing regular files only; `:memory:`, missing files and symbolic links are rejected.
- SQLite URI `mode=ro` plus `PRAGMA query_only=ON`; no schema or data writes.
- No customer, agent, task, ledger, token, or audit payload/details are returned.
- Status/mode values are grouped with counts. Only short enum-like text values
  are shown; nulls are counted, and unusual, long, or non-text values are
  replaced with a SHA-256 digest and a redaction marker.
- The status summary is bounded to 64 distinct values per column and reports
  when additional distinct values were omitted.
- No automatic endpoint or remote host scan is added.
- The live host inventory remains **NOT RUN** until an authorized operator
  runs the command against the actual configured database.
- This is not a backup. Use the separate SQLite online-backup procedure and
  verify an isolated restore before relying on a backup.

## Verification

Synthetic tests cover schema/count reporting, foreign keys and indexes,
deterministic fingerprints, count-sensitive fingerprints, path redaction,
missing-file behavior, symlink rejection, and source-file immutability.
