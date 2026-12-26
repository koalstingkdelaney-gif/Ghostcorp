-- Rollback for 20261226180000_revenue_touch_content_lock.sql.
-- Removes ONLY the trigger and function that migration created; no table,
-- column or row is touched. Run it before rolling back 20261226000000.
-- Not applied anywhere. Run only with owner approval.

drop trigger if exists gc_agency_touches_lock_content on public.gc_agency_touches;
drop function if exists public.gc_agency_touches_lock_content();
