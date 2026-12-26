-- Rollback for 20261226200000_revenue_pipeline_state.sql.
-- Removes ONLY the objects that migration created: its trigger and function,
-- its two indexes and seven columns on gc_agency_touches, and its two tables.
-- The content-lock trigger from 20261226180000 (if applied) is untouched.
-- Destructive: deletes the stored content/approval hashes, Gmail thread ids,
-- processed-message ids and pause/resume history. After it, the app must run
-- with GHOSTCORP_PIPELINE_STATE_BACKEND unset (local SQLite state).
-- Run it before rolling back 20261226000000. Not applied anywhere.
-- Run only with owner approval and after a backup. No CASCADE.

drop trigger if exists gc_agency_touches_lock_pipeline_state on public.gc_agency_touches;
drop function if exists public.gc_agency_touches_lock_pipeline_state();

drop table if exists public.gc_agency_pipeline_events;
drop table if exists public.gc_agency_processed_messages;

drop index if exists public.gc_agency_touches_gmail_thread_idx;
drop index if exists public.gc_agency_touches_planned_for_idx;

alter table public.gc_agency_touches drop column if exists gmail_thread_id;
alter table public.gc_agency_touches drop column if exists approval_hash;
alter table public.gc_agency_touches drop column if exists content_hash;
alter table public.gc_agency_touches drop column if exists quality_flags;
alter table public.gc_agency_touches drop column if exists planned_for;
alter table public.gc_agency_touches drop column if exists queued_prospect_key;
alter table public.gc_agency_touches drop column if exists queued_email;
