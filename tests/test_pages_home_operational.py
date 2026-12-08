"""The Home and Operational pages must run without errors, with or without live connections."""
import re

from streamlit.testing.v1 import AppTest

from app import operational as op
from conftest import ROOT, needs_supabase


def run_page(path, queries=False):
    """Run one page; queries=True turns on 'Show queries' (the switch in the side menu)."""
    at = AppTest.from_file(str(ROOT / path), default_timeout=120)
    if queries:
        at.session_state["show_queries"] = True
    return at.run()


def test_home_page_runs():
    at = run_page("Home.py")
    assert not at.exception
    assert "Job Portal" in at.title[0].value
    assert at.toggle(key="show_queries").value is False          # the query boxes are hidden at the start


def test_operational_page_runs():
    at = run_page("app_pages/1_Operational.py")
    assert not at.exception


@needs_supabase
def test_operational_page_switches_schemas():
    at = run_page("app_pages/1_Operational.py", queries=True)
    boxes = {"partner_board": 7, "Compare both schemas": 7, "agency_platform": 8}   # 4 of them on the change tabs
    for view in ["partner_board", "Compare both schemas", "agency_platform"]:
        at.radio(key="schema_view").set_value(view).run()
        assert not at.exception, view
        assert not at.error, view
        shown = [e for e in at.expander if e.label == "Show the query"]
        assert len(shown) == boxes[view] and all(e.code for e in shown), view


def button(at, label):
    return next(b for b in at.button if b.label == label)


def choice(at, label):
    return next(s for s in at.selectbox if s.label == label)


@needs_supabase
def test_a_new_application_can_be_changed_and_deleted_without_typing_its_id():
    at = run_page("app_pages/1_Operational.py")
    assert at.number_input(key="upd_id").value is None and at.number_input(key="del_id").value is None
    button(at, "Save application").click().run()
    assert "Choose a candidate" in at.warning[0].value          # nothing is saved until you choose
    choice(at, "Candidate").select_index(0).run()
    button(at, "Save application").click().run()
    assert "Choose an open job" in at.warning[0].value
    choice(at, "Open job").select_index(0)
    button(at, "Save application").click().run()
    new_id = int(re.search(r"Application (\d+) saved", at.success[0].value).group(1))
    try:
        assert at.number_input(key="upd_id").value == new_id and at.number_input(key="del_id").value == new_id
        at.checkbox(key="del_sure").check()
        button(at, "Delete").click().run()
        assert f"Application {new_id} deleted" in at.success[0].value
        assert at.checkbox(key="del_sure").value is False          # the next delete must be confirmed again
        new_id = None
    finally:
        if new_id:
            op.delete_application(new_id)
    assert not at.exception
