"""The Candidate Profiles page must run without errors, and Like / Unlike must update the count."""
import re

from streamlit.testing.v1 import AppTest

from app import db
from conftest import ROOT, needs_mongodb, needs_supabase


def run_page(queries=False):
    """Run the page; queries=True turns on 'Show queries' (the switch in the side menu)."""
    at = AppTest.from_file(str(ROOT / "app_pages" / "3_Candidate_Profiles.py"), default_timeout=300)
    if queries:
        at.session_state["show_queries"] = True
    return at.run()


def likes_in(messages):
    return int(re.search(r"now has (\d+) likes", messages[0]).group(1))


def test_profiles_page_runs():
    at = run_page()
    assert not at.exception


@needs_mongodb
@needs_supabase
def test_the_chosen_candidate_stays_chosen_after_like_and_unlike():
    profiles = db.mongo_db()["candidate_profiles"]
    likes_before = {d["_id"]: d.get("profile_likes", 0) for d in profiles.find({}, {"profile_likes": 1})}
    try:
        at = run_page(queries=True)
        assert [e.label for e in at.expander].count("Show the query") == 7               # one per card
        at.selectbox(key="profile_pick").select_index(2).run()      # not the most liked person at the top
        chosen = at.selectbox(key="profile_pick").value
        at.button(key="like").click().run()
        assert at.selectbox(key="profile_pick").value == chosen
        at.button(key="unlike").click().run()
        assert at.selectbox(key="profile_pick").value == chosen
        assert not at.exception
    finally:                                   # put every like count back, even if the test failed
        for d in profiles.find({}, {"profile_likes": 1}):
            if d.get("profile_likes", 0) != likes_before.get(d["_id"], 0):
                profiles.update_one({"_id": d["_id"]}, {"$set": {"profile_likes": likes_before[d["_id"]]}})


@needs_mongodb
@needs_supabase
def test_like_then_unlike_updates_the_count_at_once():
    at = run_page()
    at.button(key="like").click().run()
    after_like = likes_in([t.value for t in at.toast])
    at.button(key="unlike").click().run()
    after_unlike = likes_in([t.value for t in at.toast])
    assert not at.exception
    assert after_unlike == after_like - 1
