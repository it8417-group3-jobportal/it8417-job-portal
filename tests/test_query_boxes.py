"""The 'Show the query' boxes (app/ui.py): the code they show is read from the functions the
pages call, so it is always the code that really runs. No database is needed."""
import re

from streamlit.testing.v1 import AppTest

from app import operational as op
from app import profiles as pr
from app import search, ui
from app import warehouse as wh
from conftest import ROOT


def test_sql_is_read_from_the_function_that_runs():
    language, text = ui.code_of(wh.by_channel)
    assert language == "sql"
    assert "WHERE (:platform = 'Combined' OR s.platform = :platform)" in text     # the f-string is filled in
    assert "{_FILTER}" not in text


def test_sql_is_shown_as_postgresql_receives_it():
    _, text = ui.code_of(op.jobs_on_both)
    assert r"'\s+(w\.l\.l\.|co\.)\s*$'" in text           # the Python escapes (\\s) are resolved
    assert "like '%' ||" in text and "%%" not in text       # psycopg's %% is a plain %
    _, text = ui.code_of(search.search_jobs)                 # the SEARCH_SQL constant
    assert text.startswith("with query as (") and text.endswith("limit %(limit)s;")


def test_queries_c_and_d_on_the_page_match_sql_05():
    script = (ROOT / "sql" / "05_views_and_queries.sql").read_text(encoding="utf-8")

    def words(text):
        return re.sub(r"\s+", " ", text).strip()

    for function in (op.people_on_both, op.jobs_on_both):
        assert words(ui.code_of(function)[1]) in words(script), function.__name__


def test_mongodb_and_mixed_functions_show_their_python_code():
    for function in (pr.top_rated, pr.best_candidates, search.notes_for_job, op.preview):
        language, text = ui.code_of(function)
        assert language == "python" and text.startswith(f"def {function.__name__}("), function.__name__


def test_views_come_from_sql_05_with_their_comment():
    views = ["agency_platform.v_job_pipeline", "agency_platform.v_application_detail",
             "partner_board.v_vacancy_summary"]
    for number, view in enumerate(views, start=1):
        text = ui.view_sql(view)
        assert text.startswith(f"-- View {number} ") and f"create or replace view {view} as" in text
        body = text[text.index("create or replace"):]
        assert body.endswith(";") and body.count(";") == 1                # the whole view and nothing more


BOX = """
from app import ui, warehouse as wh
ui.show_query(wh.by_channel, "databricks/03_refresh_star_schema.sql", view="agency_platform.v_job_pipeline")
"""


def test_the_boxes_appear_only_while_the_switch_is_on():
    at = AppTest.from_string(BOX).run()
    assert not at.exception and len(at.expander) == 0          # 'Show queries' is off at the start
    at.session_state["show_queries"] = True
    assert len(at.run().expander) == 1


def test_a_box_shows_each_source_under_its_file_name():
    at = AppTest.from_string(BOX)
    at.session_state["show_queries"] = True
    at.run()
    assert not at.exception
    box = at.expander[0]
    assert box.label == "Show the query" and len(box.code) == 3
    titles = [c.value for c in box.caption]
    assert titles[:3] == ["sql/05_views_and_queries.sql · agency_platform.v_job_pipeline",
                          "app/warehouse.py · by_channel()", "databricks/03_refresh_star_schema.sql"]
    assert "placeholders" in titles[3]
