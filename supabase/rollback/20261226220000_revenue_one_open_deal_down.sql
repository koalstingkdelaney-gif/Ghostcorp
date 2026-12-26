-- Rollback for 20261226220000_revenue_one_open_deal.sql.
-- Removes ONLY the partial unique index that migration created; no table,
-- column or row is touched. Run it before rolling back 20261226000000.
-- Not applied anywhere. Run only with owner approval.

drop index if exists public.gc_agency_deals_one_open_per_lead;
