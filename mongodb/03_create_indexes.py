"""
Indexing strategy for the MongoDB collections, based on the queries the dashboard runs.

    candidate_profiles  _id (automatic)                     open one profile by its PostgreSQL id
                        profile_likes  (descending)          the "most liked profiles" list
                        endorsements.skill + rating          profiles endorsed for a skill (multikey)
    recruiter_notes     candidate_id + created_at (desc)     the notes of one candidate, newest first
                        tags                                 notes with a given tag (multikey)

After creating the indexes the script prints which plan MongoDB chooses for each query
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
        ([("endorsements.skill", 1), ("endorsements.rating", -1)], "endorsement_skill_rating"),
    ],
    "recruiter_notes": [
        ([("candidate_id", 1), ("created_at", -1)], "candidate_newest_first"),
        ([("tags", 1)], "tags"),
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
    mongo = db.mongo_db()
    for collection, indexes in INDEXES.items():
        for keys, name in indexes:
            mongo[collection].create_index(keys, name=name)
        print(collection, "indexes:", ", ".join(mongo[collection].index_information()))
    profiles, notes = mongo["candidate_profiles"], mongo["recruiter_notes"]
    print("most liked profiles:  ", plan(profiles.find({}, {"name": 1}).sort("profile_likes", -1).limit(10)))
    print("endorsed for Python:  ", plan(profiles.find({"endorsements.skill": "Python"})))
    print("notes of candidate 7: ", plan(notes.find({"candidate_id": 7}).sort("created_at", -1)))
    print("notes tagged salary:  ", plan(notes.find({"tags": "salary"})))


if __name__ == "__main__":
    main()
