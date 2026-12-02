-- =====================================================================================
-- IT8417 Job Portal - audit log of the ETL runs (runs on Supabase PostgreSQL)
-- Every "Sync now" writes one row here, so we can see when the warehouse was refreshed,
-- how many rows were copied and whether it worked. Safe to re-run.
-- =====================================================================================

create schema if not exists etl;

create table if not exists etl.sync_log (
    sync_id            integer generated always as identity primary key,
    started_at         timestamptz not null default now(),
    seconds            numeric(8, 2),
    rows_extracted     integer,                 -- rows copied from PostgreSQL into bronze
    fact_rows_before   integer,
    fact_rows_after    integer,
    status             varchar(10) not null,    -- 'ok' or 'failed'
    message            text
);
