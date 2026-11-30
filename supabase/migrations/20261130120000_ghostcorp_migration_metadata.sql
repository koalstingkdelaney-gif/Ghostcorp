-- Additive fields required for a lossless, approval-gated SQLite backfill.
-- No rows are copied or modified by this migration.
alter table public.gc_divisions
  add column if not exists purpose text not null default '',
  add column if not exists source_status text;

alter table public.gc_agents
  alter column token_hash drop not null,
  add column if not exists source_status text,
  add column if not exists lifecycle_cycle integer not null default 0 check (lifecycle_cycle >= 0),
  add column if not exists lifecycle_last_transition timestamptz,
  add column if not exists lifecycle_current_goal text not null default '',
  add column if not exists lifecycle_sleep_reason text not null default '',
  add column if not exists lifecycle_updated_at timestamptz;

alter table public.gc_tasks
  add column if not exists required_role text not null default '',
  add column if not exists last_error text not null default '',
  add column if not exists source_status text,
  add column if not exists source_task_id bigint;

create unique index if not exists gc_tasks_source_identity_idx
  on public.gc_tasks (source_task_id)
  where source_task_id is not null;

alter table public.gc_audit_events
  add column if not exists source_event_key text,
  add column if not exists source_table text,
  add column if not exists source_primary_key text;

create unique index if not exists gc_audit_events_source_event_key_idx
  on public.gc_audit_events (source_event_key)
  where source_event_key is not null;

comment on column public.gc_agents.token_hash is
  'Nullable to permit identity-only migration. Never copy source bearer-token hashes; issue new credentials after approved cutover.';
comment on column public.gc_tasks.source_status is
  'Original source status retained for reconciliation; normalized status remains in status.';
comment on column public.gc_audit_events.source_event_key is
  'Deterministic migration idempotency key; nullable for events created natively in GhostCorp.';
