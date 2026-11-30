# Supabase adapter

## Scope

`app/supabase_store.py` is an opt-in, server-only adapter for the initial
GhostCorp core schema. It uses the existing `httpx` dependency and Supabase
PostgREST API. It supports a bounded schema health probe, division creation,
and bounded task enqueue operations.

The owner-only `GET /api/integrations/supabase/status` endpoint reports only
configuration and reachability. It does not return database rows, URL/key
values, provider error bodies, or secrets.

## Required private environment

- `SUPABASE_URL`: the project's HTTPS API URL.
- `SUPABASE_SERVICE_ROLE_KEY`: the service-role secret, stored only in the
  backend host's private environment.

Both values must be set together. The adapter rejects non-HTTPS URLs, bounds
request timeouts to 1–15 seconds, bounds task payloads to 64 KiB and retries
to 1–10, and does not make requests during application startup.

Never put the service-role key in browser JavaScript, VR files, Git, public
logs, or a public endpoint. Do not use a publishable/anon key for this private
server adapter.

## Deliberate limitations

- Existing SQLite federation, lifecycle, and task-queue modules remain the
  production source of truth.
- No automatic mirroring, dual writes, background sync, backfill, or cutover
  is performed.
- No existing agent token or customer record is copied to Supabase.
- A successful status probe proves server-side API reachability only; it does
  not prove business workflows have moved to Postgres.
- A production connection is not active until the two environment variables
  are configured in the actual backend host and the owner-only probe succeeds.

## Tests

`tests/test_supabase_store.py` uses a fake HTTP client to verify disabled
defaults, partial configuration failure, HTTPS enforcement, private request
headers, and bounded task input without requiring a live secret or network.
