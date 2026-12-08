"""
The operational database (Supabase PostgreSQL, schemas agency_platform and partner_board):
the reads and writes behind the dashboard's Operational page.

    READ     schema_overview()    tables, columns and row counts of one schema
             preview()            first rows of one table
             job_pipeline(), application_detail(), vacancy_summary()   the three views (sql/05)
             people_on_both(), jobs_on_both()                         the two-schema comparison
    CREATE   add_application()    a simulated new transaction (Sync now copies it to the warehouse)
             add_submission()     a new submission on the partner board
    UPDATE   update_application_status()   moving to 'interview' also books the next interview round
    DELETE   delete_application() its interviews are removed too (ON DELETE CASCADE)
             delete_submission()  a submission on the partner board
             (the next Sync now also removes deleted rows from the warehouse)

Values are always passed as parameters. Table names are never taken from the user: they
must be in the fixed TABLES list and are quoted with psycopg's sql.Identifier.
"""
from psycopg import sql

from app import db

TABLES = {
    "agency_platform": ["company", "candidate", "job_posting", "application", "interview"],
    "partner_board": ["referral_source", "applicant", "vacancy", "submission"],
}
STATUSES = ["applied", "screening", "interview", "offer", "hired", "rejected", "withdrawn"]
CHANNELS = ["LinkedIn", "Company website", "Referral", "Agency recruiter", "Job fair", "Instagram", "Walk-in"]
PARTNER_STAGES = ["Applied", "Phone screen", "Interview - 1st round", "Offer made", "Hired", "Rejected"]


# --------------------------------------------------------------------------- reading
def schema_overview(schema):
    """One row per table: number of columns and number of rows."""
    _check_schema(schema)
    # query_to_xml runs count(*) on every table inside this one query, so the row counts are exact
    return db.pg_query("""
        select t.table_name,
               (select count(*) from information_schema.columns c
                 where c.table_schema = t.table_schema and c.table_name = t.table_name) as columns,
               (xpath('/row/n/text()', query_to_xml(format('select count(*) as n from %%I.%%I',
                       t.table_schema, t.table_name), false, true, '')))[1]::text::int as rows
        from information_schema.tables t
        where t.table_schema = %s and t.table_type = 'BASE TABLE'
        order by t.table_name""", (schema,))


def table_columns(schema):
    """Column name and data type of every table in one schema (for the structure comparison)."""
    _check_schema(schema)
    return db.pg_query("""
        select table_name, column_name, data_type
        from information_schema.columns
        where table_schema = %s and table_name = any(%s)
        order by table_name, ordinal_position""", (schema, TABLES[schema]))


def preview(schema, table, limit=50):
    """The first rows of one table, newest key first."""
    _check_schema(schema)
    if table not in TABLES[schema]:
        raise ValueError(f"Unknown table {schema}.{table}")
    # a table name cannot be a parameter: sql.Identifier quotes it safely
    query = sql.SQL("select * from {}.{} order by 1 desc limit %s").format(sql.Identifier(schema), sql.Identifier(table))
    return db.pg_query(query, (int(limit),))


def job_pipeline(category=None):
    """View v_job_pipeline, newest job first, for every category or only one."""
    if category:
        return db.pg_query("select * from agency_platform.v_job_pipeline where job_category = %s order by job_id desc",
                           (category,))
    return db.pg_query("select * from agency_platform.v_job_pipeline order by job_id desc")


def application_detail(limit=200):
    """View v_application_detail: the newest applications with their last interview."""
    return db.pg_query("select * from agency_platform.v_application_detail order by application_id desc limit %s",
                       (int(limit),))


def vacancy_summary():
    """View v_vacancy_summary: the submissions of every partner-board vacancy."""
    return db.pg_query("select * from partner_board.v_vacancy_summary order by vacancy_code desc")


def people_on_both():
    """People registered on both platforms (matched on the normalised e-mail)."""
    return db.pg_query("""
        select c.candidate_id, c.first_name || ' ' || c.last_name as agency_name,
               a.applicant_ref, a.full_name as partner_board_name, lower(trim(c.email)) as email
        from agency_platform.candidate c
        join partner_board.applicant a on lower(trim(a.email_address)) = lower(trim(c.email))
        order by c.candidate_id""")


def jobs_on_both():
    """The same job advertised on both platforms (normalised company name, city, title, date)."""
    return db.pg_query("""
        select j.job_id, j.title as agency_title, v.vacancy_code, v.job_title as partner_title,
               co.company_name, v.company_name as partner_company_text
        from agency_platform.job_posting j
        join agency_platform.company co on co.company_id = j.company_id
        join partner_board.vacancy v
          on trim(regexp_replace(regexp_replace(lower(v.company_name), '\\s+(w\\.l\\.l\\.|co\\.)\\s*$', ''), '\\s+', ' ', 'g'))
             = lower(co.company_name)
         and lower(v.city) = lower(j.location_city)
         and lower(v.job_title) like '%%' || lower(regexp_replace(j.title, '^(Senior|Junior) ', '')) || '%%'
         and v.posted_on between j.posted_date and j.posted_date + 10
        order by j.job_id""")


def open_jobs():
    """Jobs that still accept applications (for the dashboard's form)."""
    return db.pg_query("""
        select j.job_id, j.title, c.company_name
        from agency_platform.job_posting j join agency_platform.company c using (company_id)
        where j.status = 'open' order by j.job_id desc""")


def find_candidates(text="", limit=50):
    """Candidates whose name or e-mail contains the text (for the New application form)."""
    pattern = f"%{text.strip()}%"
    return db.pg_query("""
        select candidate_id, first_name || ' ' || last_name as name, email, city
        from agency_platform.candidate
        where first_name || ' ' || last_name ilike %s or email ilike %s
        order by candidate_id desc limit %s""", (pattern, pattern, int(limit)))


def jobs_applied_by(candidate_id):
    """The ids of the jobs a candidate has already applied to (the form only offers the others)."""
    return set(db.pg_query("select job_id from agency_platform.application where candidate_id = %s",
                           (int(candidate_id),)).job_id)


def latest_applications(limit=10):
    """The newest applications, so a change shows at once."""
    return db.pg_query("""
        select a.application_id, a.applied_at, a.candidate_id, a.job_id, a.status, a.source_channel
        from agency_platform.application a order by a.application_id desc limit %s""", (int(limit),))


def latest_submissions(limit=10):
    """The newest partner-board submissions, so a change shows at once."""
    return db.pg_query("""
        select submission_id, submitted_on, applicant_ref, vacancy_code, source_code, stage
        from partner_board.submission order by submission_id desc limit %s""", (int(limit),))


# --------------------------------------------------------------------------- writing
def add_application(candidate_id, job_id, source_channel, expected_salary=None):
    """CREATE: a candidate applies to an open job. Returns the new application_id."""
    candidate_id, job_id = int(candidate_id), int(job_id)
    if source_channel not in CHANNELS:
        raise ValueError("Please choose a channel from the list.")
    if expected_salary is not None:
        expected_salary = round(float(expected_salary), 2)
        if not 0 < expected_salary < 20000:
            raise ValueError("The expected salary must be between 0 and 20,000 BHD.")
    with db.pg_tx() as conn:                       # all checks and the insert in one transaction
        job = conn.execute("select status from agency_platform.job_posting where job_id = %s",
                           (job_id,)).fetchone()
        if job is None:
            raise ValueError(f"Job {job_id} does not exist.")
        if job[0] != "open":
            raise ValueError(f"Job {job_id} is {job[0]} and no longer accepts applications.")
        if conn.execute("select 1 from agency_platform.candidate where candidate_id = %s",
                        (candidate_id,)).fetchone() is None:
            raise ValueError(f"Candidate {candidate_id} does not exist.")
        if conn.execute("select 1 from agency_platform.application "
                        "where candidate_id = %s and job_id = %s", (candidate_id, job_id)).fetchone():
            raise ValueError("This candidate has already applied to this job.")
        return conn.execute("""
            insert into agency_platform.application
                   (candidate_id, job_id, source_channel, expected_salary, assigned_recruiter)
            values (%s, %s, %s, %s, 'Dashboard user')
            returning application_id""",
                            (candidate_id, job_id, source_channel, expected_salary)).fetchone()[0]


def update_application_status(application_id, status, interview_type="video"):
    """UPDATE: move an application to a new status. Moving it to 'interview' also books the next
    interview round three days from now (both changes in one transaction)."""
    if status not in STATUSES:
        raise ValueError(f"Unknown status '{status}'.")
    with db.pg_tx() as conn:
        row = conn.execute("""update agency_platform.application set status = %s, last_updated = now()
                              where application_id = %s returning application_id""",
                           (status, int(application_id))).fetchone()
        if row is None:
            raise ValueError(f"Application {application_id} does not exist.")
        if status == "interview":
            conn.execute("""
                insert into agency_platform.interview (application_id, interview_round, interview_type, scheduled_at,
                                                       interviewer)
                select %s, coalesce(max(interview_round), 0) + 1, %s, now() + interval '3 days', 'Dashboard user'
                from agency_platform.interview where application_id = %s""",
                         (int(application_id), interview_type, int(application_id)))
    return status


def delete_application(application_id):
    """DELETE: remove an application (and, through ON DELETE CASCADE, its interviews)."""
    with db.pg_tx() as conn:
        row = conn.execute("delete from agency_platform.application where application_id = %s returning application_id",
                           (int(application_id),)).fetchone()
    if row is None:
        raise ValueError(f"Application {application_id} does not exist.")
    return row[0]


def add_submission(applicant_ref, vacancy_code, source_code, stage="Applied"):
    """CREATE on the partner board: text keys and a free-text stage. Returns the submission_id."""
    with db.pg_tx() as conn:
        if conn.execute("select 1 from partner_board.applicant where applicant_ref = %s", (applicant_ref,)).fetchone() is None:
            raise ValueError(f"Applicant {applicant_ref} does not exist.")
        if conn.execute("select 1 from partner_board.vacancy where vacancy_code = %s", (vacancy_code,)).fetchone() is None:
            raise ValueError(f"Vacancy {vacancy_code} does not exist.")
        return conn.execute("""
            insert into partner_board.submission (applicant_ref, vacancy_code, source_code, stage, stage_updated_on)
            values (%s, %s, %s, %s, now()) returning submission_id""",
                            (applicant_ref, vacancy_code, source_code, stage)).fetchone()[0]


def delete_submission(submission_id):
    """DELETE a submission on the partner board."""
    with db.pg_tx() as conn:
        row = conn.execute("delete from partner_board.submission where submission_id = %s returning submission_id",
                           (int(submission_id),)).fetchone()
    if row is None:
        raise ValueError(f"Submission {submission_id} does not exist.")
    return row[0]


def _check_schema(schema):
    """Refuse any schema that is not one of the two operational schemas."""
    if schema not in TABLES:
        raise ValueError(f"Unknown schema {schema}")
