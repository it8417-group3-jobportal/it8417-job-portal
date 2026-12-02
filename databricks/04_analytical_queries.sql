-- =====================================================================================
-- IT8417 Job Portal - analytical queries on the star schema (Databricks)
-- Run them one at a time in the Databricks SQL Editor (schema workspace.jobportal).
-- =====================================================================================

-- Q1. Applications, hires and hire rate by platform and channel
SELECT s.platform,
       s.channel,
       count(*)                                    AS applications,
       sum(CAST(f.is_hired AS INT))                AS hires,
       round(100 * avg(CAST(f.is_hired AS INT)), 1) AS hire_rate_pct
FROM fact_application f
JOIN dim_source s ON s.source_key = f.source_key
GROUP BY s.platform, s.channel
ORDER BY applications DESC;

-- Q2. Applications per month on each platform, with a running total
SELECT d.year,
       d.month,
       d.month_name,
       sum(CASE WHEN s.platform = 'Agency' THEN 1 ELSE 0 END)        AS agency,
       sum(CASE WHEN s.platform = 'Partner board' THEN 1 ELSE 0 END) AS partner_board,
       count(*)                                                      AS total,
       sum(count(*)) OVER (ORDER BY d.year, d.month)                 AS running_total
FROM fact_application f
JOIN dim_date d   ON d.date_key = f.date_key
JOIN dim_source s ON s.source_key = f.source_key
GROUP BY d.year, d.month, d.month_name
ORDER BY d.year, d.month;

-- Q3. Job categories: demand, hires and the salary candidates ask for
SELECT j.job_category,
       count(DISTINCT f.job_key)                         AS jobs,
       count(*)                                          AS applications,
       round(count(*) / count(DISTINCT f.job_key), 1)    AS applications_per_job,
       sum(CAST(f.is_hired AS INT))                      AS hires,
       round(avg(f.expected_salary), 0)                  AS avg_expected_salary_bhd,
       rank() OVER (ORDER BY count(*) DESC)              AS demand_rank
FROM fact_application f
JOIN dim_job j ON j.job_key = f.job_key
GROUP BY j.job_category
ORDER BY applications DESC;

-- Q4. Candidates on both platforms compared with candidates on one platform
SELECT CASE WHEN c.on_agency AND c.on_partner_board THEN 'both platforms'
            WHEN c.on_agency THEN 'agency only'
            ELSE 'partner board only' END                AS candidate_group,
       count(DISTINCT c.candidate_key)                   AS candidates,
       count(*)                                          AS applications,
       round(count(*) / count(DISTINCT c.candidate_key), 2) AS applications_per_candidate,
       round(100 * avg(CAST(f.is_hired AS INT)), 1)      AS hire_rate_pct
FROM fact_application f
JOIN dim_candidate c ON c.candidate_key = f.candidate_key
GROUP BY 1
ORDER BY applications DESC;
