"""
Flow 5 (PostgreSQL -> pgvector): embed the description of every agency job.

Reads agency_platform.job_posting, joins the title and description into one text, turns it
into a 384-number vector and saves it in vector_store.job_embeddings. Jobs that already have
an embedding are updated, so the script is safe to run again (for example after new jobs).

    .venv\\Scripts\\python vector\\embed_jobs.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db, embeddings  # noqa: E402


def main():
    started = time.perf_counter()
    jobs = db.pg_query("""
        select job_id, title || '. ' || description as text
        from agency_platform.job_posting
        order by job_id""")
    print(f"{len(jobs)} job descriptions to embed with {embeddings.MODEL_NAME} ...")
    vectors = embeddings.embed(jobs.text.tolist())
    with db.pg_tx() as conn:
        for job_id, text, vector in zip(jobs.job_id, jobs.text, vectors):
            conn.execute("""
                insert into vector_store.job_embeddings (job_id, description, embedding)
                values (%s, %s, %s)
                on conflict (job_id) do update
                set description = excluded.description, embedding = excluded.embedding, embedded_at = now()""",
                         (int(job_id), text, vector))
    count = db.pg_query("select count(*) as n from vector_store.job_embeddings").n[0]
    print(f"Done in {time.perf_counter() - started:.0f} s. Rows in vector_store.job_embeddings: {count}")


if __name__ == "__main__":
    main()
