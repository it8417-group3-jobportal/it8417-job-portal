"""Tests for app/operational.py: input checks (offline) and a full CRUD round trip (live)."""
import pytest

from app import db
from app import operational as op
from conftest import needs_supabase


def test_unknown_schema_or_table_is_refused():
    with pytest.raises(ValueError):
        op.schema_overview("pg_catalog")
    with pytest.raises(ValueError):
        op.preview("agency_platform", "pg_shadow")


def test_unknown_status_is_refused_before_touching_the_database():
    with pytest.raises(ValueError, match="Unknown status"):
        op.update_application_status(1, "lost")


def test_bad_channel_and_salary_are_refused():
    with pytest.raises(ValueError, match="channel"):
        op.add_application(1, 1, "Carrier pigeon")
    with pytest.raises(ValueError, match="salary"):
        op.add_application(1, 1, "LinkedIn", -5)


@pytest.mark.live
@needs_supabase
def test_both_schemas_have_their_tables_and_rows():
    agency = op.schema_overview("agency_platform")
    partner = op.schema_overview("partner_board")
    assert set(agency.table_name) == set(op.TABLES["agency_platform"])
    assert set(partner.table_name) == set(op.TABLES["partner_board"])
    assert (agency.rows > 0).all() and (partner.rows > 0).all()


@pytest.mark.live
@needs_supabase
def test_views_and_two_schema_queries_return_rows():
    assert len(op.job_pipeline()) > 0
    assert len(op.application_detail(10)) == 10
    assert len(op.vacancy_summary()) > 0
    assert len(op.people_on_both()) >= 60
    assert len(op.jobs_on_both()) >= 25


@pytest.mark.live
@needs_supabase
def test_create_update_delete_round_trip():
    count = "select (select count(*) from agency_platform.application) as a, (select count(*) from agency_platform.interview) as i"
    before = db.pg_query(count).iloc[0].tolist()
    job = op.open_jobs().iloc[0]
    applied = set(db.pg_query("select candidate_id from agency_platform.application where job_id = %s",
                              (int(job.job_id),)).candidate_id)
    candidate = next(c for c in op.find_candidates("", 300).candidate_id if c not in applied)

    new_id = op.add_application(int(candidate), int(job.job_id), "Referral", 850)
    try:
        assert int(job.job_id) in op.jobs_applied_by(int(candidate))   # the form stops offering this job
        with pytest.raises(ValueError, match="already applied"):
            op.add_application(int(candidate), int(job.job_id), "Referral", 850)
        op.update_application_status(new_id, "interview")
        row = db.pg_query("""select a.status, count(i.interview_id) as interviews
                             from agency_platform.application a
                             left join agency_platform.interview i using (application_id)
                             where a.application_id = %s group by a.status""", (new_id,)).iloc[0]
        assert row.status == "interview" and row.interviews == 1
    finally:
        op.delete_application(new_id)
    assert db.pg_query(count).iloc[0].tolist() == before


@pytest.mark.live
@needs_supabase
def test_partner_submission_add_and_delete_round_trip():
    count = "select count(*) as n from partner_board.submission"
    before = int(db.pg_query(count).n[0])
    new_id = op.add_submission("PBA-00001", "VAC-1070", "PB-WEB", "Applied")
    try:
        assert int(op.latest_submissions(1).submission_id[0]) == new_id
    finally:
        assert op.delete_submission(new_id) == new_id
    assert int(db.pg_query(count).n[0]) == before
    with pytest.raises(ValueError, match="does not exist"):
        op.delete_submission(new_id)
