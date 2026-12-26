-- GhostCorp revenue workflow: lock a touch's content once it is approved.
-- Additive only: creates one trigger function and one trigger on
-- public.gc_agency_touches (created by 20261226000000_revenue_workflow.sql).
-- No table, column, constraint or row is changed.
-- Status: IMPLEMENTED in the repository, NOT applied to any database.
-- Applying it needs explicit owner approval, a reviewed target project and a backup.
--
-- Once a touch is 'approved' or 'sent':
--   * subject, body, footer_present, touch_number and sequence_id cannot change
--     (the approval covered exactly that content; an edit needs a new draft);
--   * approved_by and approved_at cannot change (the approval record is fixed);
--   * status cannot go back to 'draft' or 'awaiting_approval'.
-- Moving an approved touch on to 'sent', 'failed' or 'cancelled' is unaffected.

create or replace function public.gc_agency_touches_lock_content()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    if old.status in ('approved', 'sent') then
        if new.subject is distinct from old.subject
           or new.body is distinct from old.body
           or new.footer_present is distinct from old.footer_present
           or new.touch_number is distinct from old.touch_number
           or new.sequence_id is distinct from old.sequence_id then
            raise exception 'gc_agency_touches %: content is locked once a touch is approved or sent', old.id
                using errcode = 'check_violation';
        end if;
        if new.approved_by is distinct from old.approved_by
           or new.approved_at is distinct from old.approved_at then
            raise exception 'gc_agency_touches %: the approval record cannot be changed', old.id
                using errcode = 'check_violation';
        end if;
        if new.status in ('draft', 'awaiting_approval') then
            raise exception 'gc_agency_touches %: an approved or sent touch cannot return to %', old.id, new.status
                using errcode = 'check_violation';
        end if;
    end if;
    return new;
end;
$$;

revoke all on function public.gc_agency_touches_lock_content() from public, anon, authenticated;

drop trigger if exists gc_agency_touches_lock_content on public.gc_agency_touches;
create trigger gc_agency_touches_lock_content
    before update on public.gc_agency_touches
    for each row
    execute function public.gc_agency_touches_lock_content();
