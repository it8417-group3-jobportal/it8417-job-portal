"""
Indexing strategy for the MongoDB collections: one index for each query of the dashboard that
filters or sorts (app/profiles.py and app/search.py).

    candidate_profiles  _id (automatic)                     open one profile, likes, endorsements,
                                                            and the best candidates for a job ($in)
                        profile_likes (descending)          the profile list, most liked first
    recruiter_notes     candidate_id + created_at (desc)    the notes of one candidate, newest first
                        job_id + created_at (desc)          the notes about one job on Job Search

The pipelines that read every profile (the three reports and the totals for flow 4) gain nothing
from an index. An index that is not in the list above is removed, so the collections always have
exactly these. Then the script prints which plan MongoDB chooses for each query
(IXSCAN = the index is used, COLLSCAN = the whole collection is read).

    .venv\\Scripts\\python mongodb\\03_create_indexes.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db  # noqa: E402

INDEXES = {
    "candidate_profiles": [
        ([("profile_likes", -1)], "likes_desc"),
    ],
    "recruiter_notes": [
        ([("candidate_id", 1), ("created_at", -1)], "candidate_newest_first"),
        ([("job_id", 1), ("created_at", -1)], "job_newest_first"),
    ],
}


def plan(cursor):
    """The stages of the winning plan, e.g. 'LIMIT <- FETCH <- IXSCAN(likes_desc)'."""
    stage = cursor.explain()["queryPlanner"]["winningPlan"]
    stage = stage.get("queryPlan", stage)          # newer servers wrap the plan
    parts = []
    while stage:
        parts.append(stage["stage"] + (f"({stage['indexName']})" if "indexName" in stage else ""))
        stage = stage.get("inputStage")
    return " <- ".join(parts)


def main():
    """Keep exactly the indexes in INDEXES, then print the plan MongoDB picks for each dashboard query."""
    mongo = db.mongo_db()
    for collection, indexes in INDEXES.items():
        wanted = {"_id_"} | {name for _, name in indexes}
        for name in mongo[collection].index_information():
            if name not in wanted:
                mongo[collection].drop_index(name)          # no dashboard query needs it
        for keys, name in indexes:
            mongo[collection].create_index(keys, name=name)
        print(collection, "indexes:", ", ".join(mongo[collection].index_information()))
    profiles, notes = mongo["candidate_profiles"], mongo["recruiter_notes"]
    print("open profile 7:       ", plan(profiles.find({"_id": 7})))
    print("most liked profiles:  ", plan(profiles.find({}, {"name": 1, "profile_likes": 1}).sort("profile_likes", -1).limit(50)))
    print("notes of candidate 7: ", plan(notes.find({"candidate_id": 7}).sort("created_at", -1)))
    print("notes about job 44:   ", plan(notes.find({"job_id": 44}).sort("created_at", -1).limit(3)))


if __name__ == "__main__":
    main()
