"""The Job Search page must run without errors, and its search box and filters must work."""
from streamlit.testing.v1 import AppTest

from conftest import ROOT, needs_supabase


def run_page(queries=False):
    """Run the page; queries=True turns on 'Show queries' (the switch in the side menu)."""
    at = AppTest.from_file(str(ROOT / "app_pages" / "4_Job_Search.py"), default_timeout=300)
    if queries:
        at.session_state["show_queries"] = True
    return at.run()


def test_search_page_runs():
    at = run_page()
    assert not at.exception


@needs_supabase
def test_search_box_and_filters_change_the_results():
    at = run_page(queries=True)
    first = at.dataframe[0].value
    assert len(first) == 10 and "Data" in first.title.iloc[0]
    at.radio(key="search_mode").set_value("remote").run()
    assert (at.dataframe[0].value.work_mode == "remote").all()
    assert [e.label for e in at.expander].count("Show the query") == 2
    at.text_input(key="job_query").input("fghdsjhghfdjshkhfkjfewjkj").run()
    assert "close in meaning" in at.info[0].value and len(at.dataframe[0].value) > 0   # the nearest jobs stay
    at.text_input(key="job_query").input("x").run()
    assert not at.exception and "three letters" in at.warning[0].value
