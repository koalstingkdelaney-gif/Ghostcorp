-- GhostCorp revenue workflow: durable pipeline state in Postgres.
-- Additive only:
--   * seven nullable columns on public.gc_agency_touches (ADD COLUMN IF NOT EXISTS),
--     two partial indexes and one BEFORE UPDATE trigger (write-once after approval);
--   * two new tables, gc_agency_processed_messages and gc_agency_pipeline_events.
-- No existing column, constraint, trigger or row is changed or removed.
-- Private service-role access only, matching 20261226000000.
-- Status: IMPLEMENTED and TESTED on a throwaway local PostgreSQL 16 only,
-- NOT applied to any live database. Applying it needs explicit owner
-- approval, a reviewed target project and a backup.
--
-- Why: app/revenue_pipeline.py kept this state in local SQLite
-- (PipelineState), which a diskless or redeployed host loses. With this
-- migration applied, GHOSTCORP_PIPELINE_STATE_BACKEND=supabase keeps it next
-- to the touches it describes.
--
-- Coexists with 20261226180000_revenue_touch_content_lock.sql in either
-- order: each migration creates only its own trigger and function. That
-- trigger locks subject/body/approval fields; this one locks the new state
-- columns once a touch has been approved.

-- --------------------------------------------------------------------------
-- 1. Touch state columns (snapshot taken when the draft was queued + approval)
-- --------------------------------------------------------------------------

alter table public.gc_agency_touches
    add column if not exists queued_email text
        check (queued_email is null or char_length(queued_email) <= 320);
alter table public.gc_agency_touches
    add column if not exists queued_prospect_key text
        check (queued_prospect_key is null or char_length(queued_prospect_key) <= 300);
alter table public.gc_agency_touches
    add column if not exists planned_for date;
alter table public.gc_agency_touches
    add column if not exists quality_flags jsonb
        check (quality_flags is null or jsonb_typeof(quality_flags) = 'array');
-- SHA-256 (lowercase hex) of the reviewable content when the draft was queued.
alter table public.gc_agency_touches
    add column if not exists content_hash text
        check (content_hash is null or content_hash ~ '^[0-9a-f]{64}$');
-- SHA-256 pinned when the owner approved the touch; assert_sendable needs it.
alter table public.gc_agency_touches
    add column if not exists approval_hash text
        check (approval_hash is null or approval_hash ~ '^[0-9a-f]{64}$');
-- Gmail thread the owner recorded when marking the touch as sent.
alter table public.gc_agency_touches
    add column if not exists gmail_thread_id text
        check (gmail_thread_id is null
               or (char_length(gmail_thread_id) between 1 and 300));

-- Daily cap: drafts queued for a planning day.
create index if not exists gc_agency_touches_planned_for_idx
    on public.gc_agency_touches(planned_for)
    where planned_for is not null;
-- Reply matching: threads of touches recorded as sent.
create index if not exists gc_agency_touches_gmail_thread_idx
    on public.gc_agency_touches(gmail_thread_id)
    where gmail_thread_id is not null;

-- Write-once after approval: once a touch is (or was) approved, each state
-- column may go from NULL to a value once (a host that approved before it
-- could pin, or a touch approved before this migration), but never change
-- or be cleared afterwards.
create or replace function public.gc_agency_touches_lock_pipeline_state()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    if old.status in ('approved', 'sent') or old.approved_at is not null then
        if (old.content_hash is not null and new.content_hash is distinct from old.content_hash)
           or (old.approval_hash is not null and new.approval_hash is distinct from old.approval_hash)
           or (old.gmail_thread_id is not null and new.gmail_thread_id is distinct from old.gmail_thread_id)
           or (old.queued_email is not null and new.queued_email is distinct from old.queued_email)
           or (old.queued_prospect_key is not null
               and new.queued_prospect_key is distinct from old.queued_prospect_key)
           or (old.planned_for is not null and new.planned_for is distinct from old.planned_for)
           or (old.quality_flags is not null and new.quality_flags is distinct from old.quality_flags) then
            raise exception 'gc_agency_touches %: pipeline state is write-once after approval', old.id
                using errcode = 'check_violation';
        end if;
    end if;
    return new;
end;
$$;

revoke all on function public.gc_agency_touches_lock_pipeline_state() from public, anon, authenticated;

drop trigger if exists gc_agency_touches_lock_pipeline_state on public.gc_agency_touches;
create trigger gc_agency_touches_lock_pipeline_state
    before update on public.gc_agency_touches
    for each row
    execute function public.gc_agency_touches_lock_pipeline_state();

-- --------------------------------------------------------------------------
-- 2. Processed Gmail messages (reply-ingest idempotency)
-- --------------------------------------------------------------------------
-- No foreign keys: this is an idempotency log, and a missing lead or reply
-- must never make recording a processed message fail (which would let the
-- same message be processed twice).

create table if not exists public.gc_agency_processed_messages (
    message_id text primary key check (char_length(message_id) between 1 and 300),
    processed_at timestamptz not null default now(),
    lead_id bigint,
    outcome text not null default '' check (char_length(outcome) <= 80),
    reply_id bigint
);
create index if not exists gc_agency_processed_messages_lead_idx
    on public.gc_agency_processed_messages(lead_id)
    where lead_id is not null;

-- --------------------------------------------------------------------------
-- 3. Pipeline events (pause / resume / note), append-only
-- --------------------------------------------------------------------------

create table if not exists public.gc_agency_pipeline_events (
    id bigint generated by default as identity primary key,
    at timestamptz not null default now(),
    kind text not null check (kind in ('pause','resume','note')),
    actor text not null default '' check (char_length(actor) <= 200),
    -- The metrics row (day + updated_at) a pause was derived from or a resume
    -- acknowledged; a resume clears only the exact row it acknowledged.
    metrics_day date,
    metrics_updated_at timestamptz,
    detail jsonb not null default '{}'::jsonb
        check (jsonb_typeof(detail) = 'object' and pg_column_size(detail) <= 8192)
);
create index if not exists gc_agency_pipeline_events_kind_idx
    on public.gc_agency_pipeline_events(kind, id desc);
create index if not exists gc_agency_pipeline_events_resume_idx
    on public.gc_agency_pipeline_events(metrics_day, metrics_updated_at)
    where kind = 'resume';

-- --------------------------------------------------------------------------
-- 4. Access: RLS on, no policies; service role only. Both new tables are
--    insert-only for the service role (no UPDATE/DELETE), so a recorded
--    resume or processed message cannot be rewritten through the API.
-- --------------------------------------------------------------------------

alter table public.gc_agency_processed_messages enable row level security;
alter table public.gc_agency_pipeline_events enable row level security;

revoke all on public.gc_agency_processed_messages from public, anon, authenticated, service_role;
revoke all on public.gc_agency_pipeline_events from public, anon, authenticated, service_role;

grant usage on schema public to service_role;
grant select, insert on public.gc_agency_processed_messages to service_role;
grant select, insert on public.gc_agency_pipeline_events to service_role;

revoke all on sequence public.gc_agency_pipeline_events_id_seq from public, anon, authenticated;
grant usage, select on sequence public.gc_agency_pipeline_events_id_seq to service_role;
