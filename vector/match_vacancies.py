"""
Vector matching of partner-board vacancies to agency job postings (used by the warehouse ETL).

The same job is often advertised on both platforms, but with a different title
('Sr. Data Analyst' / 'Senior Data Analyst'), a reworded text and a differently spelled
company name. Matching on names alone misses some pairs and finds a few wrong ones.
This script:
  1. embeds every vacancy (title + details) into vector_store.vacancy_embeddings
  2. for each vacancy, looks for the closest agency job (cosine distance, pgvector)
     among the jobs of the same company posted up to ten days before the vacancy
  3. saves pairs that are similar enough in vector_store.vacancy_job_match
The ETL then treats a matched vacancy as the same job (one row in dim_job).

    .venv\\Scripts\\python vector\\match_vacancies.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db, embeddings  # noqa: E402

MIN_SIMILARITY = 0.55      # different roles score below 0.50, the same role above 0.59
MAX_DAYS_AFTER = 10        # the board copies an agency job within ten days of its posting

CREATE = """
create table if not exists vector_store.vacancy_embeddings (
    vacancy_code  varchar(12) primary key
                  references partner_board.vacancy (vacancy_code) on delete cascade,
    description   text        not null,
    embedding     extensions.vector(384) not null,
    embedded_at   timestamptz not null default now()
);
create table if not exists vector_store.vacancy_job_match (
    vacancy_code  varchar(12) primary key references partner_board.vacancy (vacancy_code) on delete cascade,
    job_id        integer     not null references agency_platform.job_posting (job_id) on delete cascade,
    similarity    numeric(4, 3) not null,
    matched_at    timestamptz not null default now()
);"""

# company names are compared after removing case, extra spaces and legal endings (W.L.L., Co.)
MATCH = """
insert into vector_store.vacancy_job_match (vacancy_code, job_id, similarity)
select distinct on (v.vacancy_code)
       v.vacancy_code, j.job_id, round((1 - (ve.embedding <=> je.embedding))::numeric, 3)
from partner_board.vacancy v
join vector_store.vacancy_embeddings ve on ve.vacancy_code = v.vacancy_code
join agency_platform.job_posting j
  on v.posted_on between j.posted_date and j.posted_date + %(days)s
join agency_platform.company c
  on c.company_id = j.company_id
 and lower(c.company_name) = trim(regexp_replace(regexp_replace(lower(v.company_name),
         '\\s+(w\\.l\\.l\\.|co\\.)\\s*$', ''), '\\s+', ' ', 'g'))
join vector_store.job_embeddings je on je.job_id = j.job_id
where 1 - (ve.embedding <=> je.embedding) >= %(min)s
order by v.vacancy_code, ve.embedding <=> je.embedding"""


def main():
    started = time.perf_counter()
    with db.pg_tx() as conn:
        conn.execute(CREATE)
    vacancies = db.pg_query("""
        select vacancy_code, job_title || '. ' || coalesce(job_details, '') as text
        from partner_board.vacancy order by vacancy_code""")
    print(f"{len(vacancies)} vacancies to embed ...")
    vectors = embeddings.embed(vacancies.text.tolist())
    with db.pg_tx() as conn:
        for code, text, vector in zip(vacancies.vacancy_code, vacancies.text, vectors):
            conn.execute("""
                insert into vector_store.vacancy_embeddings (vacancy_code, description, embedding)
                values (%s, %s, %s)
                on conflict (vacancy_code) do update
                set description = excluded.description, embedding = excluded.embedding, embedded_at = now()""",
                         (code, text, vector))
        conn.execute("delete from vector_store.vacancy_job_match")
        conn.execute(MATCH, {"days": MAX_DAYS_AFTER, "min": MIN_SIMILARITY})
    matches = db.pg_query("""
        select m.vacancy_code, v.job_title as partner_title, m.job_id, j.title as agency_title, m.similarity
        from vector_store.vacancy_job_match m
        join partner_board.vacancy v using (vacancy_code)
        join agency_platform.job_posting j using (job_id)
        order by m.similarity""")
    print(f"{len(matches)} vacancies matched to an agency job in {time.perf_counter() - started:.0f} s")
    print(matches.head(5).to_string(index=False))


if __name__ == "__main__":
    main()
