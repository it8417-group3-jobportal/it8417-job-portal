"""
MongoDB candidate profiles: the reads and writes behind the Candidate Profiles page.

    READ       profile(), search_profiles(), notes_for()
    CREATE     add_endorsement(), add_note()
    UPDATE     like_profile() / unlike_profile() ($inc), update_note_tags()
    DELETE     remove_endorsement() ($pull), delete_note()
    AGGREGATE  top_rated(), skills_summary(), activity_by_relation()
    FLOW 4     sync_counts_to_postgres(): endorsement and like totals back into PostgreSQL
    VECTOR     best_candidates(): the candidates whose resume is closest to a job (pgvector),
               with their endorsements and likes from MongoDB

A profile can only be written when the candidate exists in PostgreSQL: MongoDB has no foreign
keys, so the application checks it first (an application-level foreign key, as in Week 10).
"""
import datetime as dt
import re
import uuid

import pandas as pd

from app import db

RELATIONS = ["recruiter", "former manager", "colleague", "client"]


def _profiles():
    """The candidate_profiles collection."""
    return db.mongo_db()["candidate_profiles"]


def _notes():
    """The recruiter_notes collection."""
    return db.mongo_db()["recruiter_notes"]


def _check_candidate(candidate_id):
    """Refuse a candidate that does not exist in PostgreSQL (MongoDB has no foreign keys)."""
    found = db.pg_query("select 1 from agency_platform.candidate where candidate_id = %s", (int(candidate_id),))
    if found.empty:
        raise ValueError(f"Candidate {candidate_id} does not exist in PostgreSQL.")


# --------------------------------------------------------------------------- read
def profile(candidate_id):
    """One whole profile; its _id is the PostgreSQL candidate_id."""
    return _profiles().find_one({"_id": int(candidate_id)})


def search_profiles(text="", limit=50):
    """Profiles whose name contains the text, most liked first. The text is matched as plain
    letters (re.escape), so a typed ( or * cannot break the search."""
    text = (text or "").strip()
    query = {"name": {"$regex": re.escape(text), "$options": "i"}} if text else {}
    cursor = _profiles().find(query, {"name": 1, "profile_likes": 1}).sort("profile_likes", -1).limit(int(limit))
    return pd.DataFrame([{"candidate_id": d["_id"], "name": d["name"], "likes": d.get("profile_likes", 0)}
                         for d in cursor])


def notes_for(candidate_id):
    """The notes about one candidate, newest first (served by the candidate_newest_first index)."""
    cursor = _notes().find({"candidate_id": int(candidate_id)}).sort("created_at", -1)
    return pd.DataFrame([{"note_id": str(n["_id"]), "created_at": n["created_at"], "recruiter": n["recruiter"],
                          "note": n["note"], "tags": ", ".join(n.get("tags", []))} for n in cursor])


def counts():
    """The totals at the top of the page: profiles, endorsements, likes and notes."""
    totals = list(_profiles().aggregate([{"$group": {
        "_id": None, "profiles": {"$sum": 1},
        "endorsements": {"$sum": {"$size": {"$ifNull": ["$endorsements", []]}}},
        "likes": {"$sum": {"$ifNull": ["$profile_likes", 0]}}}}]))
    result = totals[0] if totals else {"profiles": 0, "endorsements": 0, "likes": 0}
    result.pop("_id", None)
    result["notes"] = _notes().count_documents({})
    return result


# --------------------------------------------------------------------------- create / update / delete
def add_endorsement(candidate_id, endorser, relation, skill, rating, comment=""):
    """CREATE: push one endorsement into the profile's embedded array. Returns its id."""
    endorser, skill, comment = (endorser or "").strip(), (skill or "").strip(), (comment or "").strip()
    if not endorser or not skill:
        raise ValueError("Please enter the endorser's name and the skill.")
    if relation not in RELATIONS:
        raise ValueError("Please choose how the endorser knows the candidate.")
    if not 1 <= int(rating) <= 5:
        raise ValueError("The rating must be between 1 and 5.")
    if len(comment) > 300:
        raise ValueError("The comment is limited to 300 characters.")
    _check_candidate(candidate_id)
    endorsement = {"endorsement_id": "D" + uuid.uuid4().hex[:10], "endorser": endorser, "relation": relation,
                   "skill": skill, "rating": int(rating), "comment": comment,
                   "created_at": dt.datetime.now(dt.timezone.utc), "source": "dashboard"}
    result = _profiles().update_one({"_id": int(candidate_id)}, {"$push": {"endorsements": endorsement}})
    if result.matched_count == 0:
        raise ValueError(f"Candidate {candidate_id} has no profile in MongoDB yet (run the import first).")
    return endorsement["endorsement_id"]


def remove_endorsement(candidate_id, endorsement_id):
    """DELETE one endorsement from the embedded array."""
    result = _profiles().update_one({"_id": int(candidate_id)},
                                    {"$pull": {"endorsements": {"endorsement_id": endorsement_id}}})
    return result.modified_count


def like_profile(candidate_id, step=1):
    """UPDATE: add one like (atomic $inc), or remove one with step=-1. Returns the new number of likes.
    A like is only removed when the profile has one, so the count never goes below zero."""
    _check_candidate(candidate_id)
    query = {"_id": int(candidate_id)}
    if step < 0:
        query["profile_likes"] = {"$gte": -int(step)}
    updated = _profiles().find_one_and_update(query, {"$inc": {"profile_likes": int(step)}},
                                              projection={"profile_likes": 1}, return_document=True)
    if updated is None:
        if _profiles().count_documents({"_id": int(candidate_id)}) == 0:
            raise ValueError(f"Candidate {candidate_id} has no profile in MongoDB yet.")
        raise ValueError("This profile has no likes to remove.")
    return updated["profile_likes"]


def unlike_profile(candidate_id):
    """UPDATE: remove one like (never below zero)."""
    return like_profile(candidate_id, step=-1)


def add_note(candidate_id, recruiter, note, tags=(), job_id=None):
    """CREATE a recruiter note. Returns its id as text."""
    recruiter, note = (recruiter or "").strip(), (note or "").strip()
    if not recruiter or not note:
        raise ValueError("Please enter the recruiter's name and the note.")
    if len(note) > 500:
        raise ValueError("A note is limited to 500 characters.")
    _check_candidate(candidate_id)
    document = {"candidate_id": int(candidate_id), "job_id": int(job_id) if job_id else None,
                "recruiter": recruiter, "note": note, "tags": [t.strip().lower() for t in tags if t.strip()],
                "created_at": dt.datetime.now(dt.timezone.utc), "source": "dashboard"}
    return str(_notes().insert_one(document).inserted_id)


def update_note_tags(note_id, tags):
    """UPDATE: replace the tags of one note ($set). Returns 1 when the note changed."""
    from bson import ObjectId
    return _notes().update_one({"_id": ObjectId(note_id)},
                               {"$set": {"tags": [t.strip().lower() for t in tags if t.strip()]}}).modified_count


def delete_note(note_id):
    """DELETE one note. Returns 1 when it was found."""
    from bson import ObjectId
    return _notes().delete_one({"_id": ObjectId(note_id)}).deleted_count


# --------------------------------------------------------------------------- aggregation
def top_rated(min_endorsements=2, limit=10):
    """Average endorsement rating per candidate (only candidates with enough endorsements)."""
    pipeline = [
        {"$unwind": "$endorsements"},
        {"$group": {"_id": "$_id", "name": {"$first": "$name"}, "endorsements": {"$sum": 1},
                    "average_rating": {"$avg": "$endorsements.rating"}, "likes": {"$first": "$profile_likes"}}},
        {"$match": {"endorsements": {"$gte": int(min_endorsements)}}},
        {"$sort": {"average_rating": -1, "endorsements": -1, "likes": -1}},
        {"$limit": int(limit)},
        {"$project": {"_id": 0, "candidate_id": "$_id", "name": 1, "endorsements": 1,
                      "average_rating": {"$round": ["$average_rating", 2]}, "likes": 1}},
    ]
    return pd.DataFrame(list(_profiles().aggregate(pipeline)))


def skills_summary(limit=12):
    """How often each skill was endorsed and its average rating."""
    pipeline = [
        {"$unwind": "$endorsements"},
        {"$group": {"_id": "$endorsements.skill", "endorsements": {"$sum": 1},
                    "candidates": {"$addToSet": "$_id"}, "average_rating": {"$avg": "$endorsements.rating"}}},
        {"$project": {"_id": 0, "skill": "$_id", "endorsements": 1, "candidates": {"$size": "$candidates"},
                      "average_rating": {"$round": ["$average_rating", 2]}}},
        {"$sort": {"endorsements": -1}},
        {"$limit": int(limit)},
    ]
    return pd.DataFrame(list(_profiles().aggregate(pipeline)))


def activity_by_relation():
    """Endorsements by the endorser's relation to the candidate, with the average rating."""
    pipeline = [
        {"$unwind": "$endorsements"},
        {"$group": {"_id": "$endorsements.relation", "endorsements": {"$sum": 1},
                    "average_rating": {"$avg": "$endorsements.rating"}}},
        {"$project": {"_id": 0, "relation": "$_id", "endorsements": 1,
                      "average_rating": {"$round": ["$average_rating", 2]}}},
        {"$sort": {"endorsements": -1}},
    ]
    return pd.DataFrame(list(_profiles().aggregate(pipeline)))


# --------------------------------------------------------------------------- flow 4
def sync_counts_to_postgres():
    """Write each profile's number of endorsements and likes into agency_platform.candidate.
    Only rows whose numbers changed are updated, all in one PostgreSQL transaction."""
    totals = {d["_id"]: (d["endorsement_count"], d["profile_likes"]) for d in _profiles().aggregate([
        {"$project": {"endorsement_count": {"$size": {"$ifNull": ["$endorsements", []]}},
                      "profile_likes": {"$ifNull": ["$profile_likes", 0]}}}])}
    current = db.pg_query("select candidate_id, endorsement_count, profile_likes from agency_platform.candidate")
    before = {"endorsements": int(current.endorsement_count.sum()), "likes": int(current.profile_likes.sum())}
    changes = []
    for row in current.itertuples():
        new = totals.get(int(row.candidate_id))
        if new and (int(row.endorsement_count), int(row.profile_likes)) != new:
            changes.append((new[0], new[1], int(row.candidate_id)))
    if changes:
        with db.pg_tx() as conn:
            conn.cursor().executemany("""update agency_platform.candidate
                                         set endorsement_count = %s, profile_likes = %s where candidate_id = %s""",
                                      changes)
    after_rows = db.pg_query("select sum(endorsement_count) as e, sum(profile_likes) as l from agency_platform.candidate")
    after = {"endorsements": int(after_rows.e[0]), "likes": int(after_rows.l[0])}
    return {"profiles": len(totals), "changed": len(changes), "before": before, "after": after}


# --------------------------------------------------------------------------- vector (best candidates)
def best_candidates(job_id, limit=5):
    """The candidates whose resume summary is closest in meaning to the job (cosine distance in
    pgvector), joined to PostgreSQL and enriched with endorsements and likes from MongoDB."""
    # twice the rows asked for, because people registered twice are dropped below
    found = db.pg_query("""
        select c.candidate_id, c.first_name || ' ' || c.last_name as name, lower(trim(c.email)) as email,
               initcap(trim(c.city)) as city, c.years_experience,
               round((1 - (ce.embedding <=> je.embedding))::numeric, 3) as similarity,
               exists (select 1 from agency_platform.application a
                       where a.candidate_id = c.candidate_id and a.job_id = je.job_id) as already_applied
        from vector_store.candidate_embeddings ce
        join vector_store.job_embeddings je on je.job_id = %s
        join agency_platform.candidate c on c.candidate_id = ce.candidate_id
        order by ce.embedding <=> je.embedding
        limit %s""", (int(job_id), int(limit) * 2))
    if found.empty:
        return found
    found = found.drop_duplicates("email").head(int(limit))      # people registered twice appear once
    extra = {d["_id"]: d for d in _profiles().aggregate([
        {"$match": {"_id": {"$in": [int(i) for i in found.candidate_id]}}},
        {"$project": {"likes": {"$ifNull": ["$profile_likes", 0]},
                      "endorsements": {"$size": {"$ifNull": ["$endorsements", []]}},
                      "average_rating": {"$round": [{"$avg": "$endorsements.rating"}, 2]}}}])}
    found["endorsements"] = [extra.get(int(i), {}).get("endorsements", 0) for i in found.candidate_id]
    found["average_rating"] = [extra.get(int(i), {}).get("average_rating") for i in found.candidate_id]
    found["likes"] = [extra.get(int(i), {}).get("likes", 0) for i in found.candidate_id]
    return found.drop(columns=["email"])
