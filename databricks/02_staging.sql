-- =====================================================================================
-- IT8417 Job Portal - staging layer (Databricks)
-- Turns the raw bronze copies of BOTH operational schemas into clean, typed, merged tables:
--   stg_person_rows -> stg_candidate (+ stg_candidate_map)   one row per real person
--   stg_job_rows    -> stg_job       (+ stg_job_map)         one row per real job
--   stg_application_rows -> stg_application                  one row per real application
--   etl_quality                                              row counts before and after cleaning
-- Internal columns of the sources are never selected here (column exclusion, see report 3.3).
-- Runs on every sync: CREATE OR REPLACE rebuilds each table from bronze.
-- =====================================================================================

-- 1. People from both platforms, cleaned ----------------------------------------------
CREATE OR REPLACE TABLE stg_person_rows AS
SELECT 'agency_platform'                               AS source_system,
       CAST(candidate_id AS STRING)                    AS source_key,
       nullif(lower(trim(email)), '')                  AS email_norm,
       trim(first_name) || ' ' || trim(last_name)      AS full_name,
       initcap(trim(city))                             AS city,
       CAST(years_experience AS INT)                   AS years_experience,
       education_level,
       endorsement_count,
       profile_likes,
       CAST(registered_at AS DATE)                     AS registered_date
FROM bronze_ap_candidate
UNION ALL
SELECT 'partner_board',
       applicant_ref,
       nullif(lower(trim(email_address)), ''),
       -- 'AL-MUTAWA, Shaikha' -> 'Shaikha Al-mutawa'; double spaces removed; letter case fixed
       initcap(regexp_replace(
           CASE WHEN full_name LIKE '%,%'
                THEN trim(split(full_name, ',')[1]) || ' ' || trim(split(full_name, ',')[0])
                ELSE trim(full_name) END, '\\s+', ' ')),
       -- 'Manama, Bahrain', 'manama', 'Riffa - BH' -> 'Manama', 'Riffa'
       initcap(trim(split(location, '[,-]')[0])),
       -- '5 years', '10+ yrs', '3', 'fresh graduate' -> 5, 10, 3, 0
       CASE WHEN lower(trim(experience)) IN ('fresh graduate', 'none') THEN 0
            ELSE try_cast(regexp_extract(experience, '(\\d+)', 1) AS INT) END,
       CAST(NULL AS STRING),
       0,
       0,
       -- dates typed as text: 'DD/MM/YYYY', a few in ISO format
       coalesce(try_to_date(registered_on, 'dd/MM/yyyy'), try_to_date(registered_on, 'yyyy-MM-dd'))
FROM bronze_pb_applicant;

-- the same e-mail (after trimming and lower case) is the same person; no e-mail = own person
CREATE OR REPLACE TABLE stg_candidate_map AS
SELECT source_system, source_key,
       xxhash64(coalesce(email_norm, source_system || ':' || source_key)) AS candidate_key
FROM stg_person_rows;

CREATE OR REPLACE TABLE stg_candidate AS
WITH ranked AS (
    SELECT p.*, m.candidate_key,
           -- keep the agency's record when a person is on both platforms
           row_number() OVER (PARTITION BY m.candidate_key
                              ORDER BY CASE p.source_system WHEN 'agency_platform' THEN 0 ELSE 1 END,
                                       p.registered_date) AS pick
    FROM stg_person_rows p
    JOIN stg_candidate_map m ON m.source_system = p.source_system AND m.source_key = p.source_key
), flags AS (
    SELECT candidate_key,
           bool_or(source_system = 'agency_platform') AS on_agency,
           bool_or(source_system = 'partner_board')   AS on_partner_board,
           max(endorsement_count)                     AS endorsement_count,
           max(profile_likes)                         AS profile_likes
    FROM ranked GROUP BY candidate_key
)
SELECT r.candidate_key, r.full_name, r.email_norm AS email, r.city, r.years_experience,
       r.education_level, f.on_agency, f.on_partner_board, f.endorsement_count, f.profile_likes,
       r.registered_date
FROM ranked r JOIN flags f ON f.candidate_key = r.candidate_key
WHERE r.pick = 1;

-- 2. Jobs from both platforms, reconciled ---------------------------------------------
CREATE OR REPLACE TABLE stg_job_rows AS
WITH company_names AS (
    SELECT lower(trim(company_name)) AS company_norm, trim(company_name) AS company_name, industry
    FROM bronze_ap_company
), titles AS (               -- the job category of each base title, learned from the agency's jobs
    SELECT lower(regexp_replace(title, '^(Senior|Junior) ', '')) AS base_title,
           max(job_category) AS job_category
    FROM bronze_ap_job_posting GROUP BY 1
), partner AS (
    SELECT v.*,
           -- 'Gulfwave Data Solutions W.L.L.', 'GULFWAVE DATA SOLUTIONS' -> 'gulfwave data solutions'
           trim(regexp_replace(regexp_replace(lower(v.company_name), '\\s+(w\\.l\\.l\\.|co\\.)\\s*$', ''),
                               '\\s+', ' ')) AS company_norm,
           -- 'Data Analyst (remote)', 'Data Analyst - Manama', 'Sr. Data Analyst' -> clean title
           regexp_replace(regexp_replace(trim(v.job_title), ' \\((onsite|remote|hybrid)\\)$| - [A-Za-z\' ]+$', ''),
                          '^Sr\\. ', 'Senior ') AS clean_title,
           -- '800-1200 BHD', 'BHD 900 - 1,300', '700 to 1200 BD' -> the two numbers
           regexp_extract_all(v.salary_range, '\\d[\\d,]*', 0) AS salary_numbers
    FROM bronze_pb_vacancy v
)
SELECT 'agency_platform'                      AS source_system,
       CAST(j.job_id AS STRING)               AS source_key,
       CAST(j.job_id AS STRING)               AS job_identity,
       trim(j.title)                          AS title,
       j.job_category,
       c.company_name,
       c.industry,
       initcap(trim(j.location_city))         AS city,
       j.work_mode,
       j.employment_type,
       -- 4 jobs have minimum and maximum the wrong way round
       CAST(least(j.salary_min, j.salary_max) AS INT)    AS salary_min,
       CAST(greatest(j.salary_min, j.salary_max) AS INT) AS salary_max,
       j.posted_date
FROM bronze_ap_job_posting j
JOIN bronze_ap_company c ON c.company_id = j.company_id
UNION ALL
SELECT 'partner_board',
       p.vacancy_code,
       -- a vacancy matched to an agency job (vector similarity) is the SAME job
       coalesce(CAST(m.job_id AS STRING), 'VAC:' || p.vacancy_code),
       p.clean_title,
       coalesce(t.job_category, 'Other'),
       coalesce(cn.company_name, initcap(p.company_norm)),
       coalesce(cn.industry, p.company_sector),
       initcap(trim(p.city)),
       CASE WHEN lower(trim(p.remote_allowed)) IN ('y', 'yes') THEN 'remote' ELSE 'onsite' END,
       CAST(NULL AS STRING),
       try_cast(replace(try_element_at(p.salary_numbers, 1), ',', '') AS INT),
       try_cast(replace(try_element_at(p.salary_numbers, 2), ',', '') AS INT),
       p.posted_on
FROM partner p
LEFT JOIN bronze_vacancy_job_match m ON m.vacancy_code = p.vacancy_code
LEFT JOIN company_names cn ON cn.company_norm = p.company_norm
LEFT JOIN titles t ON t.base_title = lower(regexp_replace(p.clean_title, '^(Senior|Junior) ', ''));

CREATE OR REPLACE TABLE stg_job_map AS
SELECT source_system, source_key, xxhash64(job_identity) AS job_key FROM stg_job_rows;

CREATE OR REPLACE TABLE stg_job AS
WITH ranked AS (
    SELECT r.*, xxhash64(r.job_identity) AS job_key,
           row_number() OVER (PARTITION BY r.job_identity
                              ORDER BY CASE r.source_system WHEN 'agency_platform' THEN 0 ELSE 1 END) AS pick
    FROM stg_job_rows r
), flags AS (
    SELECT job_key,
           bool_or(source_system = 'agency_platform') AS on_agency,
           bool_or(source_system = 'partner_board')   AS on_partner_board
    FROM ranked GROUP BY job_key
)
SELECT r.job_key, r.title, r.job_category, r.company_name, r.industry, r.city, r.work_mode,
       r.employment_type, r.salary_min, r.salary_max, r.posted_date, f.on_agency, f.on_partner_board
FROM ranked r JOIN flags f ON f.job_key = r.job_key
WHERE r.pick = 1;

-- 3. Applications from both platforms ------------------------------------------------
CREATE OR REPLACE TABLE stg_application_rows AS
WITH agency_latest AS (      -- newest copy of each application that still exists in PostgreSQL
    SELECT a.*
    FROM (SELECT *, row_number() OVER (PARTITION BY application_id ORDER BY last_updated DESC, _loaded_at DESC) AS version
          FROM bronze_ap_application) a
    JOIN bronze_ap_application_ids ids ON ids.application_id = a.application_id
    WHERE a.version = 1
), interviews AS (
    SELECT application_id, count(*) AS interview_count FROM bronze_ap_interview GROUP BY application_id
), partner_latest AS (       -- newest copy of each submission that still exists
    SELECT s.*
    FROM (SELECT *, row_number() OVER (PARTITION BY submission_id ORDER BY change_ts DESC, _loaded_at DESC) AS version
          FROM bronze_pb_submission) s
    JOIN bronze_pb_submission_ids ids ON ids.submission_id = s.submission_id
    WHERE s.version = 1
)
SELECT 'agency_platform'                  AS source_system,
       CAST(a.application_id AS STRING)   AS source_key,
       cm.candidate_key,
       jm.job_key,
       a.applied_at,
       a.status,
       CASE lower(regexp_replace(trim(a.source_channel), '\\s+', ' '))
            WHEN 'linkedin' THEN 'LinkedIn'               WHEN 'linked in' THEN 'LinkedIn'
            WHEN 'company website' THEN 'Company website' WHEN 'website' THEN 'Company website'
            WHEN 'referral' THEN 'Referral'               WHEN 'employee referral' THEN 'Referral'
            WHEN 'instagram' THEN 'Instagram'             WHEN 'ig' THEN 'Instagram'
            WHEN 'agency recruiter' THEN 'Agency recruiter'
            WHEN 'job fair' THEN 'Job fair'
            WHEN 'walk-in' THEN 'Walk-in'
            ELSE initcap(trim(a.source_channel)) END AS channel,
       CASE WHEN a.expected_salary > 0 THEN a.expected_salary END AS expected_salary,   -- 0 means "not given"
       coalesce(i.interview_count, 0)     AS interview_count
FROM agency_latest a
JOIN stg_candidate_map cm ON cm.source_system = 'agency_platform' AND cm.source_key = CAST(a.candidate_id AS STRING)
JOIN stg_job_map jm ON jm.source_system = 'agency_platform' AND jm.source_key = CAST(a.job_id AS STRING)
LEFT JOIN interviews i ON i.application_id = a.application_id
UNION ALL
SELECT 'partner_board',
       CAST(s.submission_id AS STRING),
       cm.candidate_key,
       jm.job_key,
       to_utc_timestamp(CAST(s.submitted_on AS TIMESTAMP), 'Asia/Bahrain'),   -- local time -> UTC
       -- the free-text stage -> the 7 statuses of the agency
       CASE WHEN s.stage IS NULL OR trim(s.stage) = ''                     THEN 'applied'
            WHEN lower(s.stage) RLIKE 'reject|not selected|unsuccessful'  THEN 'rejected'
            WHEN lower(s.stage) RLIKE 'withdr'                            THEN 'withdrawn'
            WHEN lower(s.stage) RLIKE 'hired|placed|started'              THEN 'hired'
            WHEN lower(s.stage) RLIKE 'offer'                             THEN 'offer'
            WHEN lower(s.stage) RLIKE 'interview'                         THEN 'interview'
            WHEN lower(s.stage) RLIKE 'screen|cv reviewed|shortlist'      THEN 'screening'
            ELSE 'applied' END,
       coalesce(r.source_label, 'Unknown'),
       CAST(NULL AS DECIMAL(10, 2)),
       CAST(NULL AS BIGINT)
FROM partner_latest s
JOIN stg_candidate_map cm ON cm.source_system = 'partner_board' AND cm.source_key = s.applicant_ref
JOIN stg_job_map jm ON jm.source_system = 'partner_board' AND jm.source_key = s.vacancy_code
LEFT JOIN bronze_pb_referral_source r ON r.source_code = s.source_code;

CREATE OR REPLACE TABLE stg_application AS
WITH exact AS (              -- rows saved twice with exactly the same values: keep the first one
    SELECT *,
           row_number() OVER (PARTITION BY source_system, candidate_key, job_key,
                                           applied_at, status, channel
                              ORDER BY CAST(source_key AS BIGINT)) AS copy_no
    FROM stg_application_rows
), ranked AS (
    -- the same person applying to the same job more than once (double click, or on both
    -- platforms): keep one application, preferring the agency's record, then the earliest
    SELECT *,
           row_number() OVER (PARTITION BY candidate_key, job_key
                              ORDER BY CASE source_system WHEN 'agency_platform' THEN 0 ELSE 1 END,
                                       applied_at) AS keep,
           bool_or(source_system = 'partner_board')
               OVER (PARTITION BY candidate_key, job_key) AS seen_on_partner,
           bool_or(source_system = 'agency_platform')
               OVER (PARTITION BY candidate_key, job_key) AS seen_on_agency
    FROM exact WHERE copy_no = 1
)
SELECT source_system, source_key, candidate_key, job_key, applied_at, status, channel,
       expected_salary, interview_count, seen_on_partner AND seen_on_agency AS seen_on_both_platforms
FROM ranked WHERE keep = 1;

-- 4. Before and after counts of the cleaning ------------------------------------------
CREATE OR REPLACE TABLE etl_quality AS
SELECT 1 AS step, 'People (candidates + applicants)' AS check_name,
       (SELECT count(*) FROM stg_person_rows) AS rows_before,
       (SELECT count(*) FROM stg_candidate)   AS rows_after,
       'merged on the cleaned e-mail: people on both platforms and double registrations' AS rule
UNION ALL
SELECT 2, 'Jobs (job postings + vacancies)',
       (SELECT count(*) FROM stg_job_rows), (SELECT count(*) FROM stg_job),
       'a vacancy matched to an agency job by vector similarity shares its row'
UNION ALL
SELECT 3, 'Applications: exact copies',
       (SELECT count(*) FROM stg_application_rows),
       (SELECT count(*) FROM (SELECT row_number() OVER (PARTITION BY source_system, candidate_key, job_key,
                                                                     applied_at, status, channel
                                                        ORDER BY CAST(source_key AS BIGINT)) AS copy_no
                              FROM stg_application_rows) WHERE copy_no = 1),
       'rows saved twice with exactly the same values removed'
UNION ALL
SELECT 4, 'Applications: same person and same job',
       (SELECT count(*) FROM (SELECT row_number() OVER (PARTITION BY source_system, candidate_key, job_key,
                                                                     applied_at, status, channel
                                                        ORDER BY CAST(source_key AS BIGINT)) AS copy_no
                              FROM stg_application_rows) WHERE copy_no = 1),
       (SELECT count(*) FROM stg_application),
       'double clicks and the same application on both platforms kept once'
UNION ALL
SELECT 5, 'Stage values on the partner board',
       (SELECT count(DISTINCT coalesce(stage, '')) FROM bronze_pb_submission),
       (SELECT count(DISTINCT status) FROM stg_application WHERE source_system = 'partner_board'),
       'free text mapped to the 7 statuses'
UNION ALL
SELECT 6, 'Channel spellings at the agency',
       (SELECT count(DISTINCT source_channel) FROM bronze_ap_application),
       (SELECT count(DISTINCT channel) FROM stg_application WHERE source_system = 'agency_platform'),
       'spellings mapped to one channel list'
UNION ALL
SELECT 7, 'Company name spellings on the partner board',
       (SELECT count(DISTINCT company_name) FROM bronze_pb_vacancy),
       (SELECT count(DISTINCT company_name) FROM stg_job_rows WHERE source_system = 'partner_board'),
       'case, extra spaces and W.L.L. / Co. endings removed';
