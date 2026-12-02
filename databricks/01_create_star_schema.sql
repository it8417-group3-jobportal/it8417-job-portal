-- =====================================================================================
-- IT8417 Job Portal - star schema in Databricks (catalog workspace, schema jobportal)
-- One fact table and four dimensions. The grain of fact_application is one application
-- of one candidate to one job, after duplicates from both platforms are merged.
-- Keys are hashes of the business identity, so they stay the same on every refresh.
-- PRIMARY KEY / FOREIGN KEY are informational in Databricks: they document the model and
-- let Catalog Explorer draw the relationships, but they are not enforced.
-- Run once (databricks/run_etl.py --setup does it); the data is filled by the refresh script.
-- =====================================================================================

CREATE TABLE IF NOT EXISTS dim_candidate (
    candidate_key      BIGINT NOT NULL,
    full_name          STRING,
    email              STRING,
    city               STRING,
    years_experience   INT,
    experience_band    STRING,
    education_level    STRING,
    on_agency          BOOLEAN,
    on_partner_board   BOOLEAN,
    endorsement_count  INT,
    profile_likes      INT,
    CONSTRAINT dim_candidate_pk PRIMARY KEY (candidate_key)
) COMMENT 'One row per real person, merged from agency candidates and partner applicants';

CREATE TABLE IF NOT EXISTS dim_job (
    job_key            BIGINT NOT NULL,
    title              STRING,
    job_category       STRING,
    company_name       STRING,
    industry           STRING,
    city               STRING,
    work_mode          STRING,
    employment_type    STRING,
    salary_min         INT,
    salary_max         INT,
    posted_date        DATE,
    on_agency          BOOLEAN,
    on_partner_board   BOOLEAN,
    CONSTRAINT dim_job_pk PRIMARY KEY (job_key)
) COMMENT 'One row per real job; a vacancy matched to an agency job shares its row';

CREATE TABLE IF NOT EXISTS dim_date (
    date_key           INT NOT NULL,
    full_date          DATE,
    year               INT,
    quarter            INT,
    month              INT,
    month_name         STRING,
    week               INT,
    day_name           STRING,
    is_weekend         BOOLEAN,
    CONSTRAINT dim_date_pk PRIMARY KEY (date_key)
) COMMENT 'Calendar of every day between the first and the last application (Bahrain time)';

CREATE TABLE IF NOT EXISTS dim_source (
    source_key         BIGINT NOT NULL,
    platform           STRING,
    source_system      STRING,
    channel            STRING,
    CONSTRAINT dim_source_pk PRIMARY KEY (source_key)
) COMMENT 'Where an application came from: platform and cleaned channel name';

CREATE TABLE IF NOT EXISTS fact_application (
    application_key    BIGINT NOT NULL,
    candidate_key      BIGINT NOT NULL,
    job_key            BIGINT NOT NULL,
    date_key           INT NOT NULL,
    source_key         BIGINT NOT NULL,
    source_system      STRING,
    source_application_id STRING,
    status             STRING,
    status_rank        INT,
    is_hired           BOOLEAN,
    reached_interview  BOOLEAN,
    interview_count    INT,
    expected_salary    DECIMAL(10, 2),
    seen_on_both_platforms BOOLEAN,
    application_count  INT,
    CONSTRAINT fact_application_pk PRIMARY KEY (application_key),
    CONSTRAINT fact_candidate_fk FOREIGN KEY (candidate_key) REFERENCES dim_candidate,
    CONSTRAINT fact_job_fk FOREIGN KEY (job_key) REFERENCES dim_job,
    CONSTRAINT fact_date_fk FOREIGN KEY (date_key) REFERENCES dim_date,
    CONSTRAINT fact_source_fk FOREIGN KEY (source_key) REFERENCES dim_source
) COMMENT 'Grain: one application of one candidate to one job (duplicates merged)';
