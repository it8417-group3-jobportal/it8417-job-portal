"""
Flow 5 (MongoDB -> pgvector): embed every candidate's resume summary for the "best candidates
for a job" search.

The text is read from MongoDB (candidate_profiles), turned into 384 numbers with the same
model as the job embeddings, and saved in vector_store.candidate_embeddings next to the
relational data. Because jobs and candidates are in the same vector space, the distance
between a job and a resume tells how well they fit. Safe to run again (rows are updated).

    .venv\\Scripts\\python vector\\embed_candidates.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db, embeddings  # noqa: E402

CREATE = """
create table if not exists vector_store.candidate_embeddings (
    candidate_id    integer primary key
                    references agency_platform.candidate (candidate_id) on delete cascade,
    resume_summary  text        not null,
    embedding       extensions.vector(384) not null,
    embedded_at     timestamptz not null default now()
);
create index if not exists ix_candidate_embeddings_hnsw
    on vector_store.candidate_embeddings using hnsw (embedding extensions.vector_cosine_ops);"""


def main():
    started = time.perf_counter()
    with db.pg_tx() as conn:
        conn.execute(CREATE)
    profiles = list(db.mongo_db()["candidate_profiles"].find({}, {"resume_summary": 1}).sort("_id", 1))
    print(f"{len(profiles)} resume summaries read from MongoDB ...")
    vectors = embeddings.embed([p["resume_summary"] for p in profiles])
    with db.pg_tx() as conn:
        for p, vector in zip(profiles, vectors):
            conn.execute("""
                insert into vector_store.candidate_embeddings (candidate_id, resume_summary, embedding)
                values (%s, %s, %s)
                on conflict (candidate_id) do update
                set resume_summary = excluded.resume_summary, embedding = excluded.embedding, embedded_at = now()""",
                         (int(p["_id"]), p["resume_summary"], vector))
    count = db.pg_query("select count(*) as n from vector_store.candidate_embeddings").n[0]
    print(f"Done in {time.perf_counter() - started:.0f} s. Rows in vector_store.candidate_embeddings: {count}")


if __name__ == "__main__":
    main()
