"""
Read queries on the Databricks star schema, used by the Warehouse page.

Every query takes the dashboard's source filter as a parameter (:platform), so the same
chart can show the agency only, the partner board only, or both together.
"""
from app import db

PLATFORMS = ["Combined", "Agency", "Partner board"]

# the source filter of every query: 'Combined' keeps both platforms, otherwise only the chosen one
_FILTER = "(:platform = 'Combined' OR s.platform = :platform)"


def by_channel(platform="Combined"):
    """Applications, hires and hire rate per platform and channel (analytical query Q1)."""
    return db.dbx_query(f"""
        SELECT s.platform, s.channel, count(*) AS applications, sum(CAST(f.is_hired AS INT)) AS hires,
               round(100 * avg(CAST(f.is_hired AS INT)), 1) AS hire_rate_pct
        FROM fact_application f JOIN dim_source s ON s.source_key = f.source_key
        WHERE {_FILTER}
        GROUP BY s.platform, s.channel ORDER BY applications DESC""", {"platform": platform})


def by_month(platform="Combined"):
    """Applications per month and platform (analytical query Q2)."""
    return db.dbx_query(f"""
        SELECT make_date(d.year, d.month, 1) AS month, s.platform, count(*) AS applications
        FROM fact_application f
        JOIN dim_date d ON d.date_key = f.date_key
        JOIN dim_source s ON s.source_key = f.source_key
        WHERE {_FILTER}
        GROUP BY 1, 2 ORDER BY 1, 2""", {"platform": platform})


def by_category(platform="Combined"):
    """Demand and hires per job category (analytical query Q3)."""
    return db.dbx_query(f"""
        SELECT j.job_category, count(DISTINCT f.job_key) AS jobs, count(*) AS applications,
               sum(CAST(f.is_hired AS INT)) AS hires, round(avg(f.expected_salary), 0) AS avg_expected_salary_bhd
        FROM fact_application f
        JOIN dim_job j ON j.job_key = f.job_key
        JOIN dim_source s ON s.source_key = f.source_key
        WHERE {_FILTER}
        GROUP BY j.job_category ORDER BY applications DESC""", {"platform": platform})


def jobs_in_category(category, platform="Combined"):
    """Drill-down: the jobs of one category with their applications and hires."""
    return db.dbx_query(f"""
        SELECT j.title, j.company_name, j.city, j.work_mode,
               CASE WHEN j.on_agency AND j.on_partner_board THEN 'both' WHEN j.on_agency THEN 'agency'
                    ELSE 'partner board' END AS advertised_on,
               count(*) AS applications, sum(CAST(f.is_hired AS INT)) AS hires
        FROM fact_application f
        JOIN dim_job j ON j.job_key = f.job_key
        JOIN dim_source s ON s.source_key = f.source_key
        WHERE j.job_category = :category AND {_FILTER}
        GROUP BY j.title, j.company_name, j.city, j.work_mode, j.on_agency, j.on_partner_board
        ORDER BY applications DESC""", {"category": category, "platform": platform})


def candidate_groups():
    """Candidates on both platforms compared with candidates on one (analytical query Q4)."""
    return db.dbx_query("""
        SELECT CASE WHEN c.on_agency AND c.on_partner_board THEN 'both platforms'
                    WHEN c.on_agency THEN 'agency only' ELSE 'partner board only' END AS candidate_group,
               count(DISTINCT c.candidate_key) AS candidates, count(*) AS applications,
               round(100 * avg(CAST(f.is_hired AS INT)), 1) AS hire_rate_pct
        FROM fact_application f JOIN dim_candidate c ON c.candidate_key = f.candidate_key
        GROUP BY 1 ORDER BY applications DESC""")


def quality():
    """Before and after counts of the cleaning steps (written by databricks/02_staging.sql)."""
    return db.dbx_query("SELECT step, check_name, rows_before, rows_after, rule FROM etl_quality ORDER BY step")


def table_counts():
    """Rows in the fact table and in each dimension (a quick check of the star schema)."""
    return db.dbx_query("""
        SELECT 'fact_application' AS table_name, count(*) AS rows FROM fact_application
        UNION ALL SELECT 'dim_candidate', count(*) FROM dim_candidate
        UNION ALL SELECT 'dim_job', count(*) FROM dim_job
        UNION ALL SELECT 'dim_date', count(*) FROM dim_date
        UNION ALL SELECT 'dim_source', count(*) FROM dim_source""")
