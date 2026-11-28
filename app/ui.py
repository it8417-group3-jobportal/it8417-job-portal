"""Shared look and helpers for every dashboard page: page set-up, page header, cards, side menu,
live connection status and errors. The colours and styles are in app/style.css."""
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


def page_setup(title, icon):
    """Call first on every page: browser tab title, wide layout and the shared style.
    (Call page_end() at the END of the page, so the page content appears first.)"""
    st.set_page_config(page_title=f"{title} | IT8417 Job Portal", page_icon=icon, layout="wide")
    st.html(STYLE.read_text(encoding="utf-8").join(["<style>", "</style>"]))


def side_menu(pages, current):
    """Brand and page links at the top of the side menu (pages: section -> list of st.Page);
    the page that is open now is marked."""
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
    st.warning(f"{PLATFORMS[name]} is not connected, so this part of the page is switched off. "
               f"Check .streamlit/secrets.toml and press 'Re-check connections'.", icon=":material/cloud_off:")
