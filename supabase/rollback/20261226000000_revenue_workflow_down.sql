-- Rollback for 20261226000000_revenue_workflow.sql.
-- Removes ONLY the objects that migration created. Existing agency tables
-- (gc_agency_leads, gc_agency_proposals, etc.) are untouched.
-- Destructive: deletes all sequence, touch, reply, deal, invoice and metrics rows.
-- Run only with owner approval and after a backup. Not applied anywhere.
-- Children are removed before parents; no CASCADE, so an unexpected
-- dependency makes the rollback fail instead of removing something else.

drop view if exists public.gc_agency_funnel;
drop table if exists public.gc_agency_invoices;
drop table if exists public.gc_agency_touches;
drop table if exists public.gc_agency_replies;
drop table if exists public.gc_agency_metrics_daily;
drop table if exists public.gc_agency_deals;
drop table if exists public.gc_agency_sequences;
