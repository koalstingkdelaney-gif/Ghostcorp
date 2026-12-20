# Supabase-backed agency CRM

## Purpose

The FastAPI backend can explicitly select `AGENCY_STORE_BACKEND=supabase`
to persist its lead CRM, proposal drafts, idempotent jobs, suppressions, and
audit events through the server-only Supabase PostgREST adapter. The default
remains SQLite for local development. Selecting Supabase without both
`SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` fails at startup rather than
silently falling back to ephemeral local storage.

## Migration

Apply `supabase/migrations/20261220180412_create_ghostcorp_agency_store.sql`
to the existing GhostCorp project only after reviewing the target project and
taking a backup. The migration creates namespaced tables and indexes; it does
not modify or drop existing tables. All new public-schema tables have RLS
enabled and no anon/authenticated policies. Only the backend service role is
granted table and sequence privileges.

The service-role key must remain in the backend host's private environment.
Never add it to the website, VR files, Git, Actions logs, or client-side
JavaScript.

## Store selection

- Local: `AGENCY_STORE_BACKEND=sqlite` (default).
- Hosted CRM: `AGENCY_STORE_BACKEND=supabase` plus both private Supabase
  environment values.

The first hosted milestone persists prospect records, opt-outs, proposal
drafts, background jobs, and audit events. Other legacy subsystems such as
service intake, product pipeline, owner sessions, and some agent registries
still use their existing SQLite stores and need a separate migration before
they can be described as fully durable in a stateless host.

## Validation

Tests use mocked PostgREST responses to verify private headers, email-free
prospect inserts, JSON compatibility with the existing Store interface,
proposal creation, and idempotent jobs. Live migration, table listing, a
write/read round trip, and deployment health must be verified before enabling
this store in production.
