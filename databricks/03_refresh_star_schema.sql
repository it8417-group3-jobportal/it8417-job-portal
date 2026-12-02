-- =====================================================================================
-- IT8417 Job Portal - refresh the star schema from staging (Databricks)
-- INSERT OVERWRITE replaces the rows but keeps each table's definition and its keys.
-- Runs on every sync, after 02_staging.sql.
-- =====================================================================================

INSERT OVERWRITE dim_candidate
SELECT candidate_key, full_name, email, city, years_experience,
       CASE WHEN years_experience IS NULL THEN 'unknown'
            WHEN years_experience < 2  THEN '0-1 years'
            WHEN years_experience < 5  THEN '2-4 years'
            WHEN years_experience < 10 THEN '5-9 years'
            ELSE '10+ years' END,
       education_level, on_agency, on_partner_board,
       CAST(endorsement_count AS INT), CAST(profile_likes AS INT)
FROM stg_candidate;

INSERT OVERWRITE dim_job
SELECT job_key, title, job_category, company_name, industry, city, work_mode, employment_type,
       salary_min, salary_max, posted_date, on_agency, on_partner_board
FROM stg_job;

INSERT OVERWRITE dim_source
SELECT DISTINCT xxhash64(source_system, channel),
       CASE source_system WHEN 'agency_platform' THEN 'Agency' ELSE 'Partner board' END,
       source_system, channel
FROM stg_application;

-- every day between the first and the last application, in Bahrain time (weekend = Friday, Saturday)
INSERT OVERWRITE dim_date
SELECT CAST(date_format(d, 'yyyyMMdd') AS INT), d, year(d), quarter(d), month(d),
       date_format(d, 'MMMM'), weekofyear(d), date_format(d, 'EEEE'), dayofweek(d) IN (6, 7)
FROM (SELECT explode(sequence(min(local_date), max(local_date), INTERVAL 1 DAY)) AS d
      FROM (SELECT to_date(from_utc_timestamp(applied_at, 'Asia/Bahrain')) AS local_date
            FROM stg_application));

INSERT OVERWRITE fact_application
SELECT xxhash64(a.source_system, a.source_key),
       a.candidate_key,
       a.job_key,
       CAST(date_format(to_date(from_utc_timestamp(a.applied_at, 'Asia/Bahrain')), 'yyyyMMdd') AS INT),
       xxhash64(a.source_system, a.channel),
       a.source_system,
       a.source_key,
       a.status,
       CASE a.status WHEN 'applied' THEN 1 WHEN 'screening' THEN 2 WHEN 'interview' THEN 3
                     WHEN 'offer' THEN 4 WHEN 'hired' THEN 5 WHEN 'rejected' THEN 6 ELSE 7 END,
       a.status = 'hired',
       a.status IN ('interview', 'offer', 'hired') OR coalesce(a.interview_count, 0) > 0,
       CAST(a.interview_count AS INT),
       CAST(a.expected_salary AS DECIMAL(10, 2)),
       a.seen_on_both_platforms,
       1
FROM stg_application a;
