# Migration dry-run manifest

## Purpose

`scripts/migration_manifest.py` converts the JSON output of the read-only
SQLite inventory into a redacted table-level migration manifest. It does not
open a database, read record values, connect to Supabase, or perform imports.

## Run

From the repository root on the authorized backend host:

```bash
python -m app.sqlite_inventory > /tmp/ghostcorp-inventory.json
python scripts/migration_manifest.py /tmp/ghostcorp-inventory.json
```

Review the output locally. Do not paste raw inventory files into public issues
or commits: table names and counts can still be operationally sensitive.

## Interpretation

- `MAPPING_DEFINED_REQUIRES_VALIDATION` means a documented core mapping exists;
  it does not mean records are importable.
- `NO_CORE_MAPPING_QUARANTINE_FROM_IMPORT` means the table is excluded until
  its data classification, retention, destination schema, and mapping are
  reviewed.
- The manifest deliberately contains aggregate counts and a database
  fingerprint only. It never includes row payloads, credentials, or paths.
- The source fingerprint is a schema-and-count fingerprint, not a content
  checksum or proof of record parity.
- The manifest validates the inventory's SHA-256 format, rejects invalid or
  boolean row counts and unsafe table names, and emits a deterministic
  manifest fingerprint for comparing repeated dry-runs.
- When column metadata is present, it compares mapped core tables against an
  explicit source-column policy and lists unmapped, missing, and intentionally
  excluded columns. Credential hashes and old task lease fields are explicitly
  excluded.
- It compares observed status/mode aggregates with the known source enums and
  flags unknown or unclassified values for review. The manifest independently
  validates status strings from older or untrusted inventory JSON and replaces
  unsafe values with a digest rather than copying arbitrary text.
- It checks the source schema for expected division/agent/task foreign-key
  declarations. Missing declarations are reported as review findings, not
  repaired automatically.
- Every manifest includes a fixed synthetic-fixture validation report. The
  report exercises valid mappings, claimed-task quarantine, invalid statuses,
  malformed JSON, oversized task payloads, orphan references, and source-key
  idempotency for division slugs, agent IDs, lifecycle agent IDs, task IDs/keys,
  and audit IDs. Duplicate and missing key findings are aggregate counts only
  and block synthetic readiness.
- It returns aggregate counts and canonical SHA-256 checksums of redacted
  synthetic mappings only. It reads zero live source rows and emits no row
  payloads.
- Synthetic checksums are planner regression fingerprints, not checksums or
  parity proofs for the live SQLite database.

## Backup and restore gate

The existing `scripts/backup_db.py` uses SQLite's online backup API, requires
an owner-controlled `AGE_RECIPIENT`, decrypts the encrypted output into a
temporary directory, checks SQLite integrity, and compares plaintext and
round-trip SHA-256 hashes before publishing the encrypted backup. Publication
now uses same-directory atomic renames, private 0600 file permissions,
microsecond timestamp names to avoid collisions, and writes the verification
manifest only after the encrypted object has been completely published.
Retention is bounded to at least one backup; invalid retention values fail
closed.

On a disposable test database first:

1. Install the `age` utility in the test environment.
2. Generate a test-only identity with `age-keygen -o /tmp/ghostcorp-test.agekey`
   and read its public recipient from the generated file's comment.
3. Set `AGENCY_DB_PATH` to a synthetic database, `AGE_RECIPIENT` to that
   test public recipient, and `AGE_IDENTITY_FILE` to the test identity path.
   The private identity must remain outside Git and logs.
4. Run `python scripts/backup_db.py` with a temporary `BACKUP_DIR`.
   The backup verifier uses the explicit identity when supplied; otherwise age
   must have an appropriate identity in its default keyring.
5. Confirm the encrypted backup and JSON manifest exist and
   `restore_verified` is true.
6. Create a new isolated directory, then restore to a new path with
   `mkdir -p /tmp/isolated-restore` followed by
   `AGE_IDENTITY_FILE=/tmp/ghostcorp-test.agekey python scripts/restore_db.py
   /tmp/backups/<backup>.sqlite.age /tmp/isolated-restore/restored.sqlite`.
   The destination must not exist beforehand; the command refuses overwrite.
7. Run `PRAGMA integrity_check` and application-level record/count comparisons
   on the restored file, then verify the original source database bytes and
   hash are unchanged.
8. Destroy the disposable test data and test private key according to the
   test environment's retention policy.

Do not run this against the production database until the owner-controlled
recipient and off-host destination are configured and the operator has
confirmed sufficient free space. The script's local round-trip check is not
a substitute for an independently exercised application restore.

## Current limits

- The live backend host has not been accessed; real inventory counts remain
  unknown.
- The manifest is a planning artifact, not an importer. Synthetic fixture
  validation does not establish that live records pass mapping checks.
- The inventory and manifest do not export live customer, agent, task, ledger,
  or audit payloads. The only source row-value summaries are bounded,
  redacted status/mode aggregates.
- The backup code exists, but no production backup or off-host restore has
  been verified.
- SQLite remains the source of truth; Supabase import and cutover remain
  blocked pending reviewed mapping, verified backups, parity tests, and
  explicit owner approval.
