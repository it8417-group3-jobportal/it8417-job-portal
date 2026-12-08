"""
Semantic job search (flow 6) for the Job Search page.

The words a person types are turned into a vector with the same model as the job texts
(app/embeddings.py), and pgvector ranks the jobs of BOTH platforms by cosine similarity.
The results are joined back to the operational tables (job_posting, company, vacancy).
For one chosen job, the page adds numbers from the warehouse (Databricks) and the
recruiter notes about the job (MongoDB), so one search uses all four database roles.
"""
import pandas as pd

from app import db, embeddings

PLATFORMS = ["Both platforms", "Agency", "Partner board"]
WORK_MODES = ["any", "remote", "hybrid", "onsite"]
EXAMPLES = ["remote data analyst role with Python", "help customers on the phone",
            "move goods and plan deliveries", "design screens for mobile apps", "cloud engineer who knows AWS"]

# Below this best similarity no job is close in meaning: random letters score 0.10 to 0.25 and
# real job searches 0.37 or more. The page still shows the nearest jobs, with a note.
WEAK_MATCH = 0.30

# the board stores some company names in capitals or small letters only
PARTNER_COMPANY = """case when v.company_name in (upper(v.company_name), lower(v.company_name))
                then initcap(trim(v.company_name)) else trim(v.company_name) end"""

# 1 - cosine distance = similarity (1 = same meaning). A partner-board vacancy that was matched
# to an agency job (vector_store.vacancy_job_match) is the same job, so it is shown only once:
# as the agency job, with the vacancy code in also_on_partner_board.
SEARCH_SQL = """
with query as (
    select %(vector)s::extensions.vector(384) as v
),
results as (
    select 'Agency' as platform, j.job_id::text as ref, j.title, c.company_name as company,
           initcap(trim(j.location_city)) as city, j.work_mode,
           coalesce(least(j.salary_min, j.salary_max)::int || '-' || greatest(j.salary_min, j.salary_max)::int
                    || ' ' || j.currency, 'not given') as salary,
           j.status, j.posted_date as posted,
           coalesce((select string_agg(m.vacancy_code, ', ') from vector_store.vacancy_job_match m
                     where m.job_id = j.job_id), '') as also_on_partner_board,
           (select count(*) from agency_platform.application a where a.job_id = j.job_id) as applications,
           round((1 - (e.embedding <=> q.v))::numeric, 3) as similarity
    from vector_store.job_embeddings e
    cross join query q
    join agency_platform.job_posting j on j.job_id = e.job_id
    join agency_platform.company c on c.company_id = j.company_id
    where %(platform)s in ('Both platforms', 'Agency')
    union all
    select 'Partner board', v.vacancy_code, v.job_title, """ + PARTNER_COMPANY + """,
           initcap(trim(v.city)),
           case when lower(trim(v.remote_allowed)) in ('y', 'yes') then 'remote' else 'onsite' end,
           coalesce(nullif(trim(v.salary_range), ''), 'not given'),
           case when v.closing_on < current_date then 'closed' else 'open' end,
           v.posted_on,
           '',
           (select count(*) from partner_board.submission s where s.vacancy_code = v.vacancy_code),
           round((1 - (ve.embedding <=> q.v))::numeric, 3)
    from vector_store.vacancy_embeddings ve
    cross join query q
    join partner_board.vacancy v on v.vacancy_code = ve.vacancy_code
    where %(platform)s in ('Both platforms', 'Partner board')
      and not exists (select 1 from vector_store.vacancy_job_match m where m.vacancy_code = v.vacancy_code)
)
select * from results
where (%(work_mode)s = 'any' or work_mode = %(work_mode)s)
  and (not %(open_only)s or status = 'open')
order by similarity desc
limit %(limit)s"""


def check_search(text, limit, work_mode, platform):
    """Refuse wrong input before the model or the database is used."""
    text = (text or "").strip()
    if len(text) < 3:
        raise ValueError("Type at least three letters to search.")
    if len(text) > 300:
        raise ValueError("Keep the search text under 300 characters.")
    if work_mode not in WORK_MODES:
        raise ValueError(f"Work mode must be one of: {', '.join(WORK_MODES)}.")
    if platform not in PLATFORMS:
        raise ValueError(f"Platform must be one of: {', '.join(PLATFORMS)}.")
    if not 1 <= int(limit) <= 50:
        raise ValueError("Ask for between 1 and 50 results.")
    return text


def search_jobs(text, limit=10, work_mode="any", platform="Both platforms", open_only=False):
    """The jobs closest in meaning to the text, best match first."""
    text = check_search(text, limit, work_mode, platform)
    found = db.pg_query(SEARCH_SQL, {"vector": embeddings.embed_one(text), "platform": platform,
                                     "work_mode": work_mode, "open_only": bool(open_only),
                                     "limit": int(limit)})
    found["similarity"] = found["similarity"].astype(float)
    return found


def weak_match(results):
    """True when even the best result is not close in meaning to the search text."""
    return not results.empty and results["similarity"].max() < WEAK_MATCH


def job_details(platform, ref):
    """PostgreSQL: the full record of one result and its applications as they are stored."""
    if platform == "Agency":
        job = db.pg_query("""
            select j.title, c.company_name as company, c.industry, j.job_category as category,
                   j.employment_type, j.posted_date as posted, j.closing_date as closing, j.description
            from agency_platform.job_posting j
            join agency_platform.company c on c.company_id = j.company_id
            where j.job_id = %s""", (int(ref),))
        stages = db.pg_query("""
            select status as stage, count(*) as applications
            from agency_platform.application where job_id = %s
            group by status order by applications desc""", (int(ref),))
    else:
        job = db.pg_query("""
            select v.job_title as title, """ + PARTNER_COMPANY + """ as company,
                   v.company_sector as industry, v.posted_on as posted, v.closing_on as closing,
                   v.job_details as description
            from partner_board.vacancy v where v.vacancy_code = %s""", (str(ref),))
        stages = db.pg_query("""
            select coalesce(nullif(lower(trim(stage)), ''), '(empty)') as stage, count(*) as applications
            from partner_board.submission where vacancy_code = %s
            group by 1 order by applications desc""", (str(ref),))
    if job.empty:
        raise ValueError(f"Job {ref} was not found on the {platform.lower()}.")
    return job.iloc[0].to_dict(), stages


def warehouse_numbers(platform, ref):
    """Databricks: applications to this job from both platforms after the ETL merged duplicates
    (stg_job_map gives the warehouse key of each agency job and partner vacancy)."""
    system = "agency_platform" if platform == "Agency" else "partner_board"
    return db.dbx_query("""
        SELECT s.platform, count(*) AS applications,
               sum(CAST(f.reached_interview AS INT)) AS reached_interview,
               sum(CAST(f.is_hired AS INT)) AS hired
        FROM fact_application f
        JOIN dim_source s ON s.source_key = f.source_key
        WHERE f.job_key = (SELECT job_key FROM stg_job_map
                           WHERE source_system = :system AND source_key = :ref)
        GROUP BY s.platform
        ORDER BY s.platform""", {"system": system, "ref": str(ref)})


def notes_for_job(job_id, limit=3):
    """MongoDB: how many recruiter notes mention this agency job, and the newest ones."""
    notes = db.mongo_db()["recruiter_notes"]
    total = notes.count_documents({"job_id": int(job_id)})
    newest = notes.find({"job_id": int(job_id)}).sort("created_at", -1).limit(int(limit))
    return total, pd.DataFrame([{"created_at": n["created_at"], "recruiter": n["recruiter"],
                                 "note": n["note"], "tags": ", ".join(n.get("tags", []))} for n in newest])
