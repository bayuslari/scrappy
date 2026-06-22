-- ============================================================================
-- Recruiter / Talent-Acquisition funnel
-- ----------------------------------------------------------------------------
-- Adds a boolean flag for jobs that look recruiter / talent-acquisition handled
-- (inferred from the description language + known staffing-agency names by the
-- scraper). Lets the dashboard filter to "recruiter-posted" listings, which
-- tend to be more responsive than auto-posted ones.
--
-- Run this in the Supabase SQL editor. Existing rows default to false and get
-- re-scored on the next scrape (the upsert updates scraper-computed columns).
-- ============================================================================

alter table public.jobs
    add column if not exists posted_by_recruiter boolean not null default false;

create index if not exists jobs_recruiter_idx
    on public.jobs (posted_by_recruiter)
    where posted_by_recruiter;
