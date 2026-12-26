-- GhostCorp revenue workflow: at most one open deal per lead.
-- Additive only: creates one partial unique index on public.gc_agency_deals
-- (created by 20261226000000_revenue_workflow.sql). No table, column,
-- constraint, trigger or row is changed.
-- Status: IMPLEMENTED in the repository and TESTED on a throwaway local
-- PostgreSQL 16 only, NOT applied to any live database. Applying it needs
-- explicit owner approval, a reviewed target project and a backup.
--
-- Why: SupabaseRevenueStore.upsert_deal reads the lead's open deal and then
-- inserts one when there is none. Two hosts (or two requests) doing that at
-- the same time could each insert, leaving two open deals for one lead. With
-- this index the second insert fails with 23505 (PostgREST answers 409); the
-- adapter then re-reads and returns the winner's deal unchanged.
--
-- "Open" means stage not in ('won', 'lost'), the same rule the application
-- uses (open_deal_for_lead / open_deal_lead_ids).
--
-- The live table had 0 deals when this was written. If duplicates exist when
-- it is applied, it stops with a clear message instead of failing half-way;
-- resolve the duplicates (mark the extra deals lost) and apply it again.

do $$
declare
    dup_leads bigint;
begin
    select count(*) into dup_leads
    from (
        select lead_id
        from public.gc_agency_deals
        where stage not in ('won', 'lost')
        group by lead_id
        having count(*) > 1
    ) d;
    if dup_leads > 0 then
        raise exception 'gc_agency_deals: % lead(s) already have more than one open deal; '
                        'mark the extra deals lost before applying 20261226220000', dup_leads
            using errcode = 'unique_violation';
    end if;
end;
$$;

create unique index if not exists gc_agency_deals_one_open_per_lead
    on public.gc_agency_deals(lead_id)
    where stage not in ('won', 'lost');

comment on index public.gc_agency_deals_one_open_per_lead is
    'At most one open (not won/lost) deal per lead; see 20261226220000_revenue_one_open_deal.sql';
