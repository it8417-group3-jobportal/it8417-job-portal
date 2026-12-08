"""
Flow 2 (PostgreSQL -> MongoDB), step 1 of the two-step population: copy the core candidate
records from agency_platform.candidate into the MongoDB collection candidate_profiles.

Only the core fields are copied: candidate_id, name and resume_summary. The PostgreSQL id is
kept as the document _id (and as candidate_id), so every profile can be joined back to
PostgreSQL. Running the script again refreshes these fields only; anything added later in
MongoDB (endorsements, likes) stays untouched.

    .venv\\Scripts\\python mongodb\\01_import_candidates.py
"""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pymongo import UpdateOne  # noqa: E402

from app import db  # noqa: E402


def main():
    """Copy the core fields of every candidate (upsert: a new profile is added, an existing one refreshed)."""
    rows = db.pg_query("""
        select candidate_id, first_name || ' ' || last_name as name, resume_summary
        from agency_platform.candidate order by candidate_id""")
    now = dt.datetime.now(dt.timezone.utc)
    operations = [
        UpdateOne({"_id": int(r.candidate_id)},
                  {"$set": {"candidate_id": int(r.candidate_id), "name": r.name, "resume_summary": r.resume_summary,
                            "source": "agency_platform", "imported_at": now}},
                  upsert=True)
        for r in rows.itertuples()]
    result = db.mongo_db()["candidate_profiles"].bulk_write(operations, ordered=False)
    total = db.mongo_db()["candidate_profiles"].count_documents({})
    print(f"{len(rows)} candidates read from PostgreSQL: {result.upserted_count} new profile(s), "
          f"{result.modified_count} updated. candidate_profiles now has {total} documents.")


if __name__ == "__main__":
    main()
