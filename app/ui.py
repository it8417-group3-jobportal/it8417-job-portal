"""Shared look and helpers for every dashboard page: page set-up, page header, cards, side menu,
live connection status, errors and the 'Show the query' boxes. The colours and styles are in
app/style.css."""
import ast
import functools
import inspect
import re
import textwrap
from html import escape
from pathlib import Path

import streamlit as st

from app import db

PLATFORMS = {
    "supabase": "Supabase PostgreSQL + pgvector",
    "databricks": "Databricks SQL warehouse",
    "mongodb": "MongoDB Atlas",
}
SHORT_NAMES = {"supabase": "Supabase + pgvector", "databricks": "Databricks", "mongodb": "MongoDB Atlas"}

# The side menu: section -> (page file, title, icon, address). Home.py builds the navigation from it.
PAGES = {
    "Overview": [("app_pages/0_Home.py", "Home", ":material/space_dashboard:", "")],
    "Databases": [("app_pages/1_Operational.py", "Operational", ":material/database:", "Operational"),
                  ("app_pages/2_Warehouse.py", "Warehouse", ":material/analytics:", "Warehouse"),
                  ("app_pages/3_Candidate_Profiles.py", "Candidate Profiles", ":material/badge:", "Candidate_Profiles")],
    "Search": [("app_pages/4_Job_Search.py", "Job Search", ":material/manage_search:", "Job_Search")],
}

STYLE = Path(__file__).with_name("style.css")
ROOT = Path(__file__).resolve().parents[1]
VIEWS_FILE = ROOT / "sql" / "05_views_and_queries.sql"

# Calls that send SQL (the SQL is their first argument) and calls that query MongoDB.
SQL_CALLS = {"pg_query", "pg_fetch", "dbx_query", "execute", "executemany"}
MONGO_CALLS = {"find", "find_one", "find_one_and_update", "aggregate", "count_documents",
               "insert_one", "update_one", "delete_one"}
PLACEHOLDER = re.compile(r"%s|%\(\w+\)s|(?<![:\w]):[a-z_]+")      # %s, %(name)s or :name, not ::casts


def page_setup(title, icon):
    """Call first on every page: browser tab title, wide layout and the shared style.
    (Call page_end() at the END of the page, so the page content appears first.)"""
    st.set_page_config(page_title=f"{title} | IT8417 Job Portal", page_icon=icon, layout="wide")
    st.html(STYLE.read_text(encoding="utf-8").join(["<style>", "</style>"]))


def side_menu(pages, current):
    """Brand and page links at the top of the side menu (pages: section -> list of st.Page);
    the page that is open now is marked. Under them, the 'Show queries' switch (off at the start)."""
    with st.sidebar:
        with st.container(key="brand"):
            st.html('<div class="brand"><div class="brand-tile"><span class="brand-icon">work</span></div><div>'
                    '<div class="brand-name">Job Portal</div>'
                    '<div class="brand-sub">IT8417 · Group 3 · four databases</div></div></div>')
        for section, items in pages.items():
            st.html(f'<div class="menu-section">{section}</div>')
            for page in items:
                with st.container(key="menu_active" if page.url_path == current.url_path else None):
                    st.page_link(page, label=page.title, icon=page.icon, width="stretch")
        st.html('<div class="menu-section">Options</div>')
        st.toggle("Show queries", key="show_queries",
                  help="Adds a 'Show the query' box under each table with the SQL or code behind it.")


def hero(title, subtitle, icon, chips=()):
    """The glossy black header at the top of a page."""
    with st.container(key="hero"):
        st.title(f"{icon} {title}", anchor=False)
        st.markdown(subtitle)
        if chips:
            st.html('<div class="hero-chips">' + "".join(
                f'<span class="hero-chip{" accent" if i == 0 else ""}">{chip}</span>' for i, chip in enumerate(chips))
                + "</div>")


def card(name):
    """A white card for one section of a page:   with ui.card("sync"): ..."""
    return st.container(key=f"card_{name}")


def section(title, icon, caption=None, tag=None):
    """The heading of a card: icon, title, an optional tag on the right and a short explanation."""
    if tag:
        st.html(f'<span class="section-tag">{tag}</span>')
    st.subheader(f"{icon} {title}", anchor=False)
    if caption:
        st.caption(caption)


def num(value):
    """A whole number with thousands separators: 4134 -> '4,134'."""
    return f"{int(value):,}"


def avatar(name, subtitle):
    """A round badge with the person's initials, their name and one line under it."""
    initials = "".join(part[0] for part in name.split()[:2]).upper()
    st.html(f'<div class="profile-head"><div class="avatar">{escape(initials)}</div><div>'
            f'<div class="profile-name">{escape(name)}</div><div class="profile-sub">{escape(subtitle)}</div>'
            '</div></div>')


def page_end():
    """Call at the END of every page: the footer and the live connection status in the side menu."""
    st.html('<div class="page-footer">IT8417 Advanced Cloud Databases · Group 3 · Bahrain Polytechnic · '
            'Semester 1, 2026-2027</div>')
    sidebar_status()


@st.cache_resource(ttl=120, show_spinner="Checking the connections ... (Databricks can take a minute to wake up)")
def platform_status(name):
    """(ok, message, milliseconds) for one platform, re-checked at most every 2 minutes.
    (cache_resource, so clearing the data caches after a change does not re-check every platform.
    The spinner only appears when a check takes longer than half a second.)"""
    return db.check(name)


def available(name):
    """True when the platform answered its last health check."""
    return platform_status(name)[0]


def sidebar_status():
    """Live connection status of the three platforms, at the bottom of the side menu."""
    with st.sidebar:
        with st.container(key="connections"):
            rows = []
            for name, label in SHORT_NAMES.items():
                ok, _message, ms = platform_status(name)
                state = f'<span class="conn-ms">{ms:.0f} ms</span>' if ok else '<span class="conn-ms">offline</span>'
                rows.append(f'<div class="conn-row"><span><span class="conn-dot {"ok" if ok else "down"}"></span>'
                            f'{label}</span>{state}</div>')
            st.html('<div class="conn-title">Live connections</div>' + "".join(rows))
            if st.button("Re-check connections", key="recheck", icon=":material/refresh:", width="stretch"):
                platform_status.clear()
                st.cache_data.clear()
                st.rerun()


def error_text(exc):
    """An error in plain language: its first line and, when the cause is known, a hint."""
    first_line = str(exc).splitlines()[0][:300] if str(exc) else type(exc).__name__
    hint = db.hint_for(exc)
    return first_line + (f"\n\nHint: {hint}" if hint else "")


def show_error(exc):
    """Show a database error in plain language instead of a long traceback."""
    st.error(error_text(exc), icon=":material/error:")


def not_available(name):
    """The message shown instead of a part of a page whose platform is not connected."""
    st.warning(f"{PLATFORMS[name]} is not connected, so this part of the page is switched off. "
               f"Check .streamlit/secrets.toml and press 'Re-check connections'.", icon=":material/cloud_off:")


# ------------------------------------------------------------------------------- Show the query
def show_query(*sources, view=None, note=None):
    """A closed 'Show the query' box under a table, with the code behind it. Each source is
        a function     its SQL, read from the function the page calls, so the box always shows
                       what really runs (MongoDB or mixed functions show their Python code)
        'x/y.sql'      a whole SQL file of the project
        (title, sql)   a ready SQL text
    view= adds the definition of a view from sql/05_views_and_queries.sql.
    The boxes appear only while 'Show queries' is switched on in the side menu."""
    if not st.session_state.get("show_queries"):
        return
    blocks = [(f"sql/05_views_and_queries.sql · {view}", "sql", view_sql(view))] if view else []
    for source in sources:
        if callable(source):
            blocks.append((f"{source_file(source)} · {source.__name__}()", *code_of(source)))
        elif isinstance(source, str):
            blocks.append((source, "sql", (ROOT / source).read_text(encoding="utf-8").strip()))
        else:
            blocks.append((source[0], "sql", _tidy(source[1]).rstrip(";") + ";"))
    with st.expander("Show the query", icon=":material/code:"):
        for title, language, text in blocks:
            st.caption(title)
            # long SQL lines wrap; Python keeps its lines, because its indentation shows the structure
            options = {"language": language, "wrap_lines": language == "sql"}
            if text.count("\n") > 30:                     # long files scroll inside the box
                options["height"] = 420
            st.code(text, **options)
        if note:
            st.caption(note)
        elif any(language == "sql" and PLACEHOLDER.search(text) for _, language, text in blocks):
            st.caption("%s, %(name)s and :name are placeholders: the values are sent separately as "
                       "parameters, never pasted into the SQL.")


@functools.cache
def code_of(function):
    """('sql', the SQL statements of a function, in order) or ('python', its whole code) when it
    uses MongoDB or builds its SQL in another way (e.g. a table name quoted with sql.Identifier)."""
    source = textwrap.dedent(inspect.getsource(function))
    calls = sorted((node for node in ast.walk(ast.parse(source))
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)),
                   key=lambda node: (node.lineno, node.col_offset))
    if not any(call.func.attr in MONGO_CALLS for call in calls):
        texts = [_value(call.args[0], function.__globals__) for call in calls
                 if call.func.attr in SQL_CALLS and call.args]
        if texts and None not in texts:
            return "sql", "\n\n".join(_tidy(text) + ";" for text in texts)
    return "python", source.strip()


def _value(node, names):
    """The text of a string in the code, also an f-string or strings joined with +, where a name
    is a text constant of the module (e.g. _FILTER). None when it cannot be known before running."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        value = names.get(node.id)
        return value if isinstance(value, str) else None
    if isinstance(node, ast.FormattedValue):
        return _value(node.value, names) if node.format_spec is None and node.conversion == -1 else None
    if isinstance(node, ast.JoinedStr):
        parts = [_value(part, names) for part in node.values]
        return None if None in parts else "".join(parts)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _value(node.left, names), _value(node.right, names)
        return None if None in (left, right) else left + right
    return None


def _tidy(sql):
    """SQL as it was written, without the Python indentation (the first line may start right
    after the quotes). %% is how psycopg writes a plain %."""
    first, _, rest = sql.strip("\n").partition("\n")
    text = textwrap.dedent(sql.strip("\n")) if first[:1].isspace() else first + "\n" + textwrap.dedent(rest)
    return text.strip().replace("%%", "%")


@functools.cache
def view_sql(view):
    """The definition of a view in sql/05_views_and_queries.sql, with the comment above it."""
    found = re.search(rf"^(?:--[^\n]*\n)*create or replace view {re.escape(view)} as\b.*?;",
                      VIEWS_FILE.read_text(encoding="utf-8"), re.M | re.S)
    return found.group(0) if found else f"-- {view} is defined in sql/05_views_and_queries.sql"


def source_file(function):
    """The function's file inside the project, e.g. app/warehouse.py."""
    path = Path(inspect.getsourcefile(function)).resolve()
    return path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.name
