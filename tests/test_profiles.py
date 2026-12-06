"""Tests for app/profiles.py: input checks (offline) and CRUD, aggregation, sync back and vector search (live)."""
import pytest

from app import db
from app import profiles as pr
from conftest import needs_mongodb, needs_supabase


def test_endorsement_input_is_checked_before_any_database_call():
    with pytest.raises(ValueError, match="name and the skill"):
        pr.add_endorsement(7, "", "colleague", "SQL", 4)
    with pytest.raises(ValueError, match="how the endorser knows"):
        pr.add_endorsement(7, "Sara", "cousin", "SQL", 4)
    with pytest.raises(ValueError, match="between 1 and 5"):
        pr.add_endorsement(7, "Sara", "colleague", "SQL", 9)
    with pytest.raises(ValueError, match="300 characters"):
        pr.add_endorsement(7, "Sara", "colleague", "SQL", 4, "x" * 301)


def test_note_input_is_checked():
    with pytest.raises(ValueError, match="recruiter's name and the note"):
        pr.add_note(7, "", "")
    with pytest.raises(ValueError, match="500 characters"):
        pr.add_note(7, "Omar", "x" * 501)


@pytest.mark.live
@needs_mongodb
@needs_supabase
def test_profiles_keep_the_postgresql_ids():
    ids = set(db.pg_query("select candidate_id from agency_platform.candidate").candidate_id)
    profile_ids = {d["_id"] for d in db.mongo_db()["candidate_profiles"].find({}, {"_id": 1})}
    assert profile_ids == ids
    doc = pr.profile(7)
    assert doc["candidate_id"] == 7 and {"name", "resume_summary", "endorsements", "profile_likes"} <= set(doc)


@pytest.mark.live
@needs_mongodb
def test_name_search_treats_symbols_as_plain_text():
    assert len(pr.search_profiles("a", 5)) > 0
    for text in ["(", "*", "a[", "\\"]:            # each of these used to make MongoDB reject the search
        assert pr.search_profiles(text, 5).empty


@pytest.mark.live
@needs_mongodb
@needs_supabase
def test_endorse_like_and_note_round_trip_leaves_data_unchanged():
    # first remove anything an interrupted earlier run of this test left behind
    for doc in db.mongo_db()["candidate_profiles"].find({"endorsements.endorser": "Test Recruiter"}, {"endorsements": 1}):
        for e in doc["endorsements"]:
            if e.get("endorser") == "Test Recruiter":
                pr.remove_endorsement(doc["_id"], e["endorsement_id"])
    db.mongo_db()["recruiter_notes"].delete_many({"recruiter": "Test Recruiter"})
    before = pr.counts()
    endorsement_id = pr.add_endorsement(7, "Test Recruiter", "recruiter", "SQL", 5, "test")
    likes = pr.like_profile(7)
    note_id = pr.add_note(7, "Test Recruiter", "test note", ["test"])
    try:
        middle = pr.counts()
        assert middle["endorsements"] == before["endorsements"] + 1
        assert middle["likes"] == before["likes"] + 1 and likes >= 1
        assert pr.update_note_tags(note_id, ["test", "follow-up"]) == 1
    finally:
        assert pr.remove_endorsement(7, endorsement_id) == 1
        pr.unlike_profile(7)
        assert pr.delete_note(note_id) == 1
    assert pr.counts() == before


@pytest.mark.live
@needs_mongodb
@needs_supabase
def test_unlike_never_goes_below_zero():
    profiles = db.mongo_db()["candidate_profiles"]
    zero = profiles.find_one({"$or": [{"profile_likes": 0}, {"profile_likes": {"$exists": False}}]}, {"_id": 1})
    if zero is None:
        pytest.skip("every profile has at least one like")
    with pytest.raises(ValueError, match="no likes to remove"):
        pr.unlike_profile(zero["_id"])
    assert pr.profile(zero["_id"]).get("profile_likes", 0) == 0


@pytest.mark.live
@needs_mongodb
@needs_supabase
def test_writes_for_unknown_candidates_are_refused():
    with pytest.raises(ValueError, match="does not exist in PostgreSQL"):
        pr.add_endorsement(999999, "Sara", "colleague", "SQL", 4)


@pytest.mark.live
@needs_mongodb
def test_aggregations_return_sensible_rows():
    top = pr.top_rated()
    assert len(top) > 0 and top.average_rating.between(1, 5).all() and (top.endorsements >= 2).all()
    assert len(pr.skills_summary()) > 0 and len(pr.activity_by_relation()) == len(pr.RELATIONS)


@pytest.mark.live
@needs_mongodb
@needs_supabase
def test_sync_back_makes_postgresql_match_mongodb():
    result = pr.sync_counts_to_postgres()
    totals = pr.counts()
    assert result["after"] == {"endorsements": totals["endorsements"], "likes": totals["likes"]}


@pytest.mark.live
@needs_mongodb
@needs_supabase
def test_best_candidates_are_ranked_by_similarity():
    best = pr.best_candidates(44, 5)
    assert 0 < len(best) <= 5
    assert list(best.similarity) == sorted(best.similarity, reverse=True)
    assert {"endorsements", "average_rating", "likes"} <= set(best.columns)


@pytest.mark.live
@needs_mongodb
@needs_supabase
def test_endorsements_and_notes_never_come_before_the_person_or_the_application():
    def utc(timestamp):
        return timestamp.tz_convert("UTC").tz_localize(None)
    registered = {int(r.candidate_id): utc(r.registered_at) for r in db.pg_query(
        "select candidate_id, registered_at from agency_platform.candidate").itertuples()}
    applied = {(int(r.candidate_id), int(r.job_id)): utc(r.first) for r in db.pg_query(
        "select candidate_id, job_id, min(applied_at) as first from agency_platform.application group by 1, 2").itertuples()}
    mongo = db.mongo_db()
    early_endorsements = sum(1 for p in mongo["candidate_profiles"].find({}, {"endorsements": 1})
                             for e in p.get("endorsements", []) if e["created_at"] < registered[p["_id"]])
    early_notes = sum(1 for n in mongo["recruiter_notes"].find({"job_id": {"$ne": None}})
                      if n["created_at"] < applied[(n["candidate_id"], n["job_id"])])
    assert early_endorsements == early_notes == 0
