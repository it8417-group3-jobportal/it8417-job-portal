-- =====================================================================================
-- IT8417 Job Portal - views and non-trivial queries on the two operational schemas
-- The views are used by the dashboard (Operational page). Safe to re-run.
-- =====================================================================================

-- View 1 (agency_platform): the hiring pipeline of every job --------------------------
-- Joins 4 tables and counts applications per status with FILTER, plus interviews and
-- the number of days the job has been open.
create or replace view agency_platform.v_job_pipeline as
select j.job_id,
       c.company_name,
       j.title,
       j.job_category,
       j.work_mode,
       j.status                                                   as job_status,
       j.posted_date,
       coalesce(j.closing_date, current_date) - j.posted_date     as days_open,
       count(distinct a.application_id)                           as applications,
       count(distinct a.application_id) filter (where a.status in ('screening', 'interview', 'offer'))
                                                                  as in_progress,
       count(distinct a.application_id) filter (where a.status = 'hired')     as hired,
       count(distinct a.application_id) filter (where a.status = 'rejected')  as rejected,
       count(i.interview_id)                                      as interviews,
       round(avg(a.expected_salary) filter (where a.expected_salary > 0), 0) as avg_expected_salary
from agency_platform.job_posting j
join agency_platform.company c on c.company_id = j.company_id
left join agency_platform.application a on a.job_id = j.job_id
left join agency_platform.interview i on i.application_id = a.application_id
group by j.job_id, c.company_name, j.title, j.job_category, j.work_mode, j.status, j.posted_date, j.closing_date;

-- View 2 (agency_platform): every application with its latest interview ---------------
-- LATERAL join picks the most recent interview of each application; a window function
-- numbers each candidate's applications from newest to oldest.
create or replace view agency_platform.v_application_detail as
select a.application_id,
       a.applied_at,
       cand.candidate_id,
       cand.first_name || ' ' || cand.last_name                   as candidate_name,
       j.job_id,
       j.title                                                    as job_title,
       co.company_name,
       a.status,
       trim(a.source_channel)                                     as source_channel,
       last_iv.interview_round                                    as last_interview_round,
       last_iv.outcome                                            as last_interview_outcome,
       row_number() over (partition by a.candidate_id order by a.applied_at desc) as candidate_application_no
from agency_platform.application a
join agency_platform.candidate cand on cand.candidate_id = a.candidate_id
join agency_platform.job_posting j on j.job_id = a.job_id
join agency_platform.company co on co.company_id = j.company_id
left join lateral (
    select i.interview_round, i.outcome
    from agency_platform.interview i
    where i.application_id = a.application_id
    order by i.interview_round desc
    limit 1
) last_iv on true;

-- View 3 (partner_board): submissions per vacancy, with the free-text stage grouped ----
-- The partner board has no company table and no interview table: the company is read
-- from the vacancy row and the stage text is grouped with CASE + pattern matching.
create or replace view partner_board.v_vacancy_summary as
select v.vacancy_code,
       trim(v.company_name)                                       as company_name,
       v.job_title,
       v.city,
       v.salary_range,
       v.posted_on,
       count(s.submission_id)                                     as submissions,
       count(*) filter (where s.stage ~* 'interview')             as at_interview,
       count(*) filter (where s.stage ~* 'hired|placed|started')  as hired,
       count(*) filter (where s.stage ~* 'reject|not selected|unsuccessful') as rejected,
       string_agg(distinct r.source_label, ', ')                  as channels
from partner_board.vacancy v
left join partner_board.submission s on s.vacancy_code = v.vacancy_code
left join partner_board.referral_source r on r.source_code = s.source_code
group by v.vacancy_code, v.company_name, v.job_title, v.city, v.salary_range, v.posted_on;


-- =====================================================================================
-- Query A: applications per month and channel, with a running total (window function)
-- =====================================================================================
with monthly as (
    select date_trunc('month', applied_at)::date                     as month,
           initcap(trim(source_channel))                             as channel,
           count(*)                                                  as applications
    from agency_platform.application
    where applied_at >= date '2026-01-01'
    group by 1, 2
)
select month,
       channel,
       applications,
       sum(applications) over (partition by channel order by month)  as running_total
from monthly
order by month, applications desc;

-- =====================================================================================
-- Query B: top 5 companies by hires, with their share of all hires (CTE + window function)
-- =====================================================================================
with hires as (
    select c.company_name, count(*) as hires
    from agency_platform.application a
    join agency_platform.job_posting j on j.job_id = a.job_id
    join agency_platform.company c on c.company_id = j.company_id
    where a.status = 'hired'
    group by c.company_name
)
select company_name,
       hires,
       round(100.0 * hires / sum(hires) over (), 1)                 as pct_of_all_hires,
       rank() over (order by hires desc)                            as rank
from hires
order by hires desc
limit 5;

-- =====================================================================================
-- Query C (two schemas): people registered on BOTH platforms
-- The e-mail is the only shared key, and it must be normalised first (case, spaces).
-- =====================================================================================
select c.candidate_id,
       c.first_name || ' ' || c.last_name                           as agency_name,
       a.applicant_ref,
       a.full_name                                                  as partner_board_name,
       lower(trim(c.email))                                         as email
from agency_platform.candidate c
join partner_board.applicant a on lower(trim(a.email_address)) = lower(trim(c.email))
order by c.candidate_id;

-- =====================================================================================
-- Query D (two schemas): the same job advertised on both platforms
-- Company names are normalised (case, extra spaces, legal suffixes), the city must match,
-- the vacancy title must contain the job title without its seniority word, and the
-- vacancy must be posted within 10 days of the job.
-- =====================================================================================
select j.job_id,
       j.title                                                      as agency_title,
       v.vacancy_code,
       v.job_title                                                  as partner_title,
       co.company_name,
       v.company_name                                               as partner_company_text
from agency_platform.job_posting j
join agency_platform.company co on co.company_id = j.company_id
join partner_board.vacancy v
  on trim(regexp_replace(regexp_replace(lower(v.company_name), '\s+(w\.l\.l\.|co\.)\s*$', ''), '\s+', ' ', 'g'))
     = lower(co.company_name)
 and lower(v.city) = lower(j.location_city)
 and lower(v.job_title) like '%' || lower(regexp_replace(j.title, '^(Senior|Junior) ', '')) || '%'
 and v.posted_on between j.posted_date and j.posted_date + 10
order by j.job_id;
