"""Tests for app/search.py: input checks (offline) and the semantic search with its joins (live)."""
import pandas as pd
import pytest

from app import search
from conftest import needs_databricks, needs_mongodb, needs_supabase


def test_wrong_search_input_is_refused_before_any_database_call():
    with pytest.raises(ValueError, match="three letters"):
        search.search_jobs("  a ")
    with pytest.raises(ValueError, match="300 characters"):
        search.search_jobs("x" * 301)
    with pytest.raises(ValueError, match="Work mode"):
        search.search_jobs("data analyst", work_mode="sometimes")
    with pytest.raises(ValueError, match="Platform"):
        search.search_jobs("data analyst", platform="LinkedIn")
    with pytest.raises(ValueError, match="between 1 and 50"):
        search.search_jobs("data analyst", limit=500)


@pytest.mark.live
@needs_supabase
def test_results_are_ranked_and_a_data_job_comes_first():
    found = search.search_jobs("remote data analyst role with Python", 10)
    assert len(found) == 10
    assert list(found.similarity) == sorted(found.similarity, reverse=True)
    assert "Data" in found.title.iloc[0]
    assert set(found.platform) <= {"Agency", "Partner board"}


def test_an_empty_result_is_not_a_weak_match():
    assert not search.weak_match(pd.DataFrame({"similarity": []}))


@pytest.mark.live
@needs_supabase
def test_random_letters_give_only_weak_matches():
    assert search.weak_match(search.search_jobs("fghdsjhghfdjshkhfkjfewjkj"))
    assert not search.weak_match(search.search_jobs("help customers on the phone"))


@pytest.mark.live
@needs_supabase
def test_filters_work():
    remote = search.search_jobs("data analyst", 10, work_mode="remote")
    assert len(remote) > 0 and (remote.work_mode == "remote").all()
    agency = search.search_jobs("data analyst", 10, platform="Agency", open_only=True)
    assert len(agency) > 0 and (agency.platform == "Agency").all() and (agency.status == "open").all()


@pytest.mark.live
@needs_supabase
def test_a_job_on_both_platforms_is_shown_once():
    from app import db
    matched = set(db.pg_query("select vacancy_code from vector_store.vacancy_job_match").vacancy_code)
    found = search.search_jobs("customer service representative", 50)
    assert not matched & set(found.ref)                 # matched vacancies never appear on their own
    assert (found.also_on_partner_board != "").any()     # they appear next to their agency job


@pytest.mark.live
@needs_supabase
def test_details_come_from_both_schemas():
    job, stages = search.job_details("Agency", "44")
    assert job["title"] == "Data Analyst" and len(job["description"]) > 50
    assert stages.applications.sum() > 0
    vacancy, _ = search.job_details("Partner board", "VAC-1010")
    assert vacancy["company"] == vacancy["company"].strip()
    with pytest.raises(ValueError, match="not found"):
        search.job_details("Agency", "999999")


@pytest.mark.live
@needs_databricks
def test_warehouse_numbers_for_a_job_on_both_platforms():
    numbers = search.warehouse_numbers("Agency", "44")
    assert set(numbers.platform) <= {"Agency", "Partner board"} and numbers.applications.sum() > 0


@pytest.mark.live
@needs_mongodb
def test_recruiter_notes_for_a_job():
    total, newest = search.notes_for_job(105)
    assert total > 0 and 0 < len(newest) <= 3
    assert list(newest.created_at) == sorted(newest.created_at, reverse=True)
