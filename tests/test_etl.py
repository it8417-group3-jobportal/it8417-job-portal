"""Tests for the PostgreSQL -> Databricks ETL (app/etl.py, databricks/*.sql) and the warehouse queries."""
import datetime as dt
import decimal

import pytest

from app import db, etl, pipeline
from app import operational as op
from app import warehouse as wh
from conftest import ROOT, needs_databricks, needs_supabase


def quiet(_message):
    """run_sync() prints its steps; the tests do not need them."""


def test_text_values_are_escaped():
    assert etl.sql_literal("O'Brien", "STRING") == "'O\\'Brien'"
    assert etl.sql_literal("C:\\temp", "STRING") == "'C:\\\\temp'"
    assert etl.sql_literal(None, "STRING") == "NULL"


def test_numbers_dates_and_flags():
    assert etl.sql_literal(7, "INT") == "7"
    assert etl.sql_literal(decimal.Decimal("950.50"), "DECIMAL(10,2)") == "950.50"
    assert etl.sql_literal(True, "BOOLEAN") == "TRUE"
    assert etl.sql_literal(dt.date(2026, 1, 2), "DATE") == "DATE'2026-01-02'"


def test_timestamps_keep_or_drop_the_time_zone():
    moment = dt.datetime(2026, 3, 4, 7, 30, tzinfo=dt.timezone.utc)
    assert etl.sql_literal(moment, "TIMESTAMP") == "TIMESTAMP'2026-03-04 07:30:00+00:00'"
    assert etl.sql_literal(moment.replace(tzinfo=None), "TIMESTAMP") == "TIMESTAMP'2026-03-04 07:30:00+00:00'"
    assert etl.sql_literal(dt.datetime(2026, 3, 4, 10, 30), "TIMESTAMP_NTZ") == "TIMESTAMP_NTZ'2026-03-04 10:30:00'"


def test_every_source_is_complete():
    tables = [s.table for s in etl.SOURCES]
    assert len(tables) == len(set(tables))
    for src in etl.SOURCES:
        assert src.table.startswith("bronze_") and src.columns
        if src.watermark:
            assert src.watermark in src.columns and "%(wm)s" in src.query


def test_sql_files_split_into_statements():
    staging = etl.statements(ROOT / "databricks" / "02_staging.sql")
    star = etl.statements(ROOT / "databricks" / "03_refresh_star_schema.sql")
    assert len(staging) == 9 and all("CREATE OR REPLACE TABLE" in s for s in staging)
    assert len(star) == 5 and all("INSERT OVERWRITE" in s for s in star)
    assert [etl.target(s) for s in star] == ["dim_candidate", "dim_job", "dim_source", "dim_date", "fact_application"]
    assert etl.target(staging[0]) == "stg_person_rows" and etl.target(staging[-1]) == "etl_quality"


def test_the_pipeline_shows_five_stages_joined_by_arrows():
    page = pipeline.html(pipeline.idle())
    assert page.count('<div class="pipe-step') == 5 and page.count("pipe-arrow") == 4
    assert page.startswith('<div class="pipe-frame">')       # style.css sizes the boxes by this frame
    assert "Bronze" in page and "Silver" in page and "Gold" in page


def test_the_tracker_follows_a_sync_and_marks_the_stages_that_did_not_run():
    drawn = []
    tracker = pipeline.Tracker(drawn.append)
    tracker(1, "running", "connecting to PostgreSQL and Databricks")
    tracker(1, "done", "1 row changed")
    tracker(2, "running", "bronze_ap_company (1 of 12)")
    assert "pipe-step running bronze" in drawn[-1] and "pipe-arrow active" in drawn[-1]
    tracker(2, "failed", "<b>timeout</b>")
    tracker(5, "done", "audit row saved")
    assert [s["state"] for s in tracker.stages] == ["done", "failed", "not-run", "not-run", "done"]
    assert drawn[-1].count("pipe-arrow passed") == 1          # the data only went from stage 1 to stage 2
    assert "&lt;b&gt;timeout&lt;/b&gt;" in drawn[-1] and "<b>" not in drawn[-1]    # details are escaped
    assert len(drawn) == 6                                    # drawn at the start and after every step


def test_a_sync_that_cannot_reach_postgresql_fails_with_the_reason(monkeypatch):
    def unreachable():
        raise OSError("PostgreSQL cannot be reached")
    monkeypatch.setattr(db, "pg_connect", unreachable)
    events = []
    result = etl.run_sync(log=quiet, progress=lambda *event: events.append(event))
    assert result["status"] == "failed" and result["message"] == "PostgreSQL cannot be reached"
    assert events[-2:] == [(1, "failed", "PostgreSQL cannot be reached"), (5, "failed", "audit row not saved")]


@pytest.mark.live
@needs_databricks
def test_star_schema_keys_are_consistent():
    row = db.dbx_query("""
        SELECT (SELECT count(*) FROM fact_application) AS facts,
               (SELECT count(*) FROM stg_application) AS staged,
               (SELECT count(*) FROM fact_application f LEFT ANTI JOIN dim_candidate c USING (candidate_key)) AS bad_candidates,
               (SELECT count(*) FROM fact_application f LEFT ANTI JOIN dim_job j USING (job_key)) AS bad_jobs,
               (SELECT count(*) FROM fact_application f LEFT ANTI JOIN dim_date d USING (date_key)) AS bad_dates,
               (SELECT count(*) FROM fact_application f LEFT ANTI JOIN dim_source s USING (source_key)) AS bad_sources,
               (SELECT count(*) - count(DISTINCT job_key) FROM dim_job) AS repeated_jobs,
               (SELECT count(*) - count(DISTINCT candidate_key) FROM dim_candidate) AS repeated_people""").iloc[0]
    assert row.facts == row.staged > 0
    assert row.bad_candidates == row.bad_jobs == row.bad_dates == row.bad_sources == 0
    assert row.repeated_jobs == row.repeated_people == 0


@pytest.mark.live
@needs_databricks
@needs_supabase
def test_matched_vacancies_share_one_job_row():
    matches = int(db.pg_query("select count(*) as n from vector_store.vacancy_job_match").n[0])
    both = int(db.dbx_query("SELECT count(*) AS n FROM dim_job WHERE on_agency AND on_partner_board").n[0])
    assert both == matches


@pytest.mark.live
@needs_databricks
def test_cleaning_removed_rows_and_the_queries_answer():
    quality = wh.quality()
    assert len(quality) == 7
    assert (quality.rows_after <= quality.rows_before).all()
    for platform in wh.PLATFORMS:
        assert len(wh.by_channel(platform)) > 0
    assert len(wh.by_category()) > 0 and len(wh.candidate_groups()) == 3


@pytest.mark.live
@needs_databricks
@needs_supabase
def test_a_deleted_application_leaves_the_warehouse_after_the_next_sync():
    assert etl.run_sync(log=quiet)["status"] == "ok"          # start from a warehouse that is up to date
    start = etl.state()
    assert start["waiting"] == 0 and not start["unfinished"]
    job = op.open_jobs().iloc[0]
    applied = set(db.pg_query("select candidate_id from agency_platform.application where job_id = %s",
                              (int(job.job_id),)).candidate_id)
    candidate = next(c for c in op.find_candidates("", 300).candidate_id if c not in applied)
    new_id = op.add_application(int(candidate), int(job.job_id), "Referral", 850)
    events = []                                                 # (stage, state, detail), as the page sees them
    try:
        assert etl.state()["pending_applications"] == 1
        assert etl.run_sync(log=quiet, progress=lambda *event: events.append(event))["status"] == "ok"
    finally:
        op.delete_application(new_id)
    done = {stage: detail for stage, state, detail in events if state == "done"}
    assert sorted(done) == [1, 2, 3, 4, 5] and done[5] == "audit row saved"
    assert done[1] == "1 row, 1 table changed" and done[2] == "+1 row, 1 table copied"   # the new row and the ids
    assert done[4] == f"{start['fact_rows']:,} → {start['fact_rows'] + 1:,} fact rows"
    assert etl.state()["deleted_applications"] == 1             # the warehouse still has it ...
    result = etl.run_sync(log=quiet)
    assert result["status"] == "ok" and result["fact_after"] == start["fact_rows"]   # ... until the next sync
    assert etl.state()["waiting"] == 0
    events.clear()                                              # nothing changed since: silver and gold are skipped
    assert etl.run_sync(log=quiet, progress=lambda *event: events.append(event))["message"] == "nothing to do"
    assert [stage for stage, state, _ in events if state == "skipped"] == [3, 4]


@pytest.mark.live
@needs_databricks
@needs_supabase
def test_a_sync_that_stopped_half_way_is_finished_by_the_next_one():
    assert etl.run_sync(log=quiet)["status"] == "ok"
    with db.dbx_cursor() as cur:            # what a sync leaves behind when the page is left while it runs
        cur.execute(f"INSERT INTO etl_fingerprint VALUES ('{etl.UNFINISHED}', 'yes')")
    assert etl.state()["unfinished"]
    result = etl.run_sync(log=quiet)
    assert result["status"] == "ok" and result["message"] != "nothing to do"
    assert any("rebuilt now" in step for step in result["steps"])
    assert not etl.state()["unfinished"]


@pytest.mark.live
@needs_supabase
def test_only_one_sync_runs_at_a_time():
    with etl.one_sync_at_a_time():                  # a sync that is running holds the lock ...
        result = etl.run_sync(log=quiet)            # ... so a second one stops at once and changes nothing
    assert result["status"] == "busy" and result["copied"] == {} and result["steps"] == [f"Busy: {etl.BUSY}."]
    with etl.one_sync_at_a_time():                  # free again as soon as the first one has finished
        pass
