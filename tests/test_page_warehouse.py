"""The Warehouse page must run without errors, with or without live connections."""
from streamlit.testing.v1 import AppTest

from conftest import ROOT, needs_databricks, needs_supabase


def run_page(queries=False):
    """Run the page; queries=True turns on 'Show queries' (the switch in the side menu)."""
    at = AppTest.from_file(str(ROOT / "app_pages" / "2_Warehouse.py"), default_timeout=240)
    if queries:
        at.session_state["show_queries"] = True
    return at.run()


def test_warehouse_page_runs():
    at = run_page()
    assert not at.exception


@needs_databricks
@needs_supabase
def test_source_filter_works_for_every_option():
    at = run_page(queries=True)
    for platform in ["Agency", "Partner board", "Combined"]:
        at.radio(key="platform").set_value(platform).run()
        assert not at.exception, platform
        assert not at.error, platform
        assert [e.label for e in at.expander].count("Show the query") == 6, platform    # one per card
