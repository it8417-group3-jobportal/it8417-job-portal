"""
Home page: one headline number from each database, the four database roles with their live
status, the main counts of both operational schemas and the seven data flows.
"""
import datetime as dt

import streamlit as st

from app import db, ui

try:
    from app import profiles as pr          # the MongoDB part; without it the endorsements show "-"
except ImportError:
    pr = None

ui.page_setup("Home", ":material/space_dashboard:")
ui.hero("Job Portal integration dashboard",
        "Two job platforms, one warehouse, one document store and one vector search, all connected live. "
        "Change data on one page and watch the other databases respond.",
        ":material/work:", chips=["IT8417 Advanced Cloud Databases", "Group 3", "4 database roles", "7 data flows"])


VECTOR_TABLES = ["vector_store.job_embeddings", "vector_store.vacancy_embeddings", "vector_store.candidate_embeddings"]


@st.cache_data(ttl=120, show_spinner=False)
def headline():
    """One number per role. Only tables that exist are counted, so the page also works while a part
    of the project is not set up yet. The warehouse number comes from the last Sync now in the audit
    log (etl.sync_log), so the Home page does not have to wake up the Databricks warehouse."""
    tables = set(db.pg_query("""select table_schema || '.' || table_name as name from information_schema.tables
                                where table_schema in ('vector_store', 'etl')""").name)
    vectors = " + ".join(f"(select count(*) from {t})" for t in VECTOR_TABLES if t in tables) or "0"
    row = db.pg_query(f"""
        select (select count(*) from agency_platform.application)
             + (select count(*) from partner_board.submission) as applications,
               {vectors} as vectors""").iloc[0].to_dict()
    row.update(facts=None, last_sync=None)
    if "etl.sync_log" in tables:
        log = db.pg_query("""
            select (select fact_rows_after from etl.sync_log where status = 'ok' order by sync_id desc limit 1) as facts,
                   (select started_at from etl.sync_log order by sync_id desc limit 1) as last_sync""").iloc[0]
        row.update(facts=log.facts, last_sync=log.last_sync)
    return row


def mongo_totals():
    """Not cached: one quick count, so a new endorsement shows here at once."""
    return pr.counts() if pr else None


def time_ago(moment):
    """How long ago a moment was, in words: 'just now', '5 min ago', '3 h ago' or '2 days ago'."""
    minutes = int((dt.datetime.now(dt.timezone.utc) - moment).total_seconds() // 60)
    if minutes < 1:
        return "just now"
    if minutes < 60:
        return f"{minutes} min ago"
    if minutes < 48 * 60:
        return f"{minutes // 60} h ago"
    return f"{minutes // 1440} days ago"


st.write("")
a, b, c, d = st.columns(4)
try:
    top = headline() if ui.available("supabase") else None
except Exception as exc:
    ui.show_error(exc)
    top = None
if top:
    a.metric(":material/database: Applications in PostgreSQL", ui.num(top["applications"]),
             help="agency_platform.application + partner_board.submission")
    b.metric(":material/analytics: Rows in the warehouse", ui.num(top["facts"]) if top["facts"] else "-",
             help="fact_application after the last Sync now"
                  + (f" ({time_ago(top['last_sync'])})" if top["last_sync"] else ""))
    d.metric(":material/hub: Vectors in pgvector", ui.num(top["vectors"]),
             help="job, vacancy and resume embeddings")
else:
    a.metric(":material/database: Applications in PostgreSQL", "-")
    b.metric(":material/analytics: Rows in the warehouse", "-")
    d.metric(":material/hub: Vectors in pgvector", "-")
try:
    totals = mongo_totals() if ui.available("mongodb") else None
    endorsements = totals["endorsements"] if totals else None
except Exception:
    endorsements = None
c.metric(":material/description: Endorsements in MongoDB", ui.num(endorsements) if endorsements is not None else "-",
         help="endorsements added to the candidate profiles")

ROLES = [  # (platform to check, icon, role, platform name, what it holds, page)
    ("supabase", ":material/database:", "Operational", "Supabase PostgreSQL",
     "Schemas agency_platform (5 tables) and partner_board (4 tables): the daily work of both platforms.",
     "app_pages/1_Operational.py"),
    ("databricks", ":material/analytics:", "Analytical", "Databricks SQL warehouse",
     "Bronze, staging and a star schema: fact_application with candidate, job, date and source.",
     "app_pages/2_Warehouse.py"),
    ("mongodb", ":material/description:", "Documents", "MongoDB Atlas",
     "candidate_profiles with endorsements and likes, and recruiter_notes.",
     "app_pages/3_Candidate_Profiles.py"),
    ("supabase", ":material/hub:", "Vector", "PostgreSQL + pgvector",
     "Job, vacancy and resume embeddings (384 numbers each) for search by meaning.",
     "app_pages/4_Job_Search.py"),
]

st.write("")
for column, (name, icon, role, platform, holds, page) in zip(st.columns(4), ROLES):
    with column, ui.card(f"role_{role.lower()}"):
        st.subheader(f"{icon} {role}", anchor=False)
        st.markdown(f"**{platform}**")
        st.caption(holds)
        ok, _message, ms = ui.platform_status(name)
        st.markdown(f":green[:material/check_circle: Connected, {ms:.0f} ms]" if ok
                    else ":red[:material/cancel: Not connected]")
        try:
            st.page_link(page, label="Open the page", icon=":material/arrow_forward:")
        except Exception:
            pass                                  # page links only work when the app runs from Home.py


@st.cache_data(ttl=300, show_spinner=False)
def operational_counts():
    """The row counts of the six main tables of both schemas, in one query."""
    return db.pg_query("""
        select (select count(*) from agency_platform.candidate)   as candidates,
               (select count(*) from agency_platform.job_posting) as jobs,
               (select count(*) from agency_platform.application) as applications,
               (select count(*) from partner_board.applicant)     as applicants,
               (select count(*) from partner_board.vacancy)       as vacancies,
               (select count(*) from partner_board.submission)    as submissions""").iloc[0]


with ui.card("counts"):
    ui.section("Operational data at a glance", ":material/monitoring:",
               "Row counts read live from both PostgreSQL schemas.", tag="live")
    if ui.available("supabase"):
        try:
            counts = operational_counts()
            left, right = st.columns(2, gap="large")
            with left:
                st.markdown("**agency_platform** (the recruitment agency)")
                a, b, c = st.columns(3)
                a.metric(":material/person: Candidates", ui.num(counts.candidates))
                b.metric(":material/work: Job postings", ui.num(counts.jobs))
                c.metric(":material/send: Applications", ui.num(counts.applications))
            with right:
                st.markdown("**partner_board** (the partner job board)")
                a, b, c = st.columns(3)
                a.metric(":material/person_add: Applicants", ui.num(counts.applicants))
                b.metric(":material/campaign: Vacancies", ui.num(counts.vacancies))
                c.metric(":material/assignment: Submissions", ui.num(counts.submissions))
        except Exception as exc:
            ui.show_error(exc)
    else:
        ui.not_available("supabase")

with ui.card("flows"):
    ui.section("How the data flows", ":material/account_tree:",
               "The seven data flows between the four roles. Flow 7 brings everything to this dashboard.")
    st.graphviz_chart("""
    digraph flows {
        rankdir=LR; bgcolor="transparent"; nodesep=0.35; ranksep=0.7;
        node [shape=box, style="rounded,filled", fillcolor="#FFFFFF", color="#15171C", penwidth=1.3,
              fontname="Helvetica", fontsize=11, fontcolor="#15171C", margin="0.22,0.1"];
        edge [color="#DC343B", penwidth=1.2, arrowsize=0.7, fontname="Helvetica", fontsize=9, fontcolor="#5B6472"];
        pg [label="PostgreSQL\\nagency_platform + partner_board", fillcolor="#E9F5F8"];
        dbx [label="Databricks\\nbronze -> staging -> star schema"];
        mongo [label="MongoDB Atlas\\ncandidate_profiles, recruiter_notes"];
        vec [label="pgvector\\njob, vacancy and resume vectors", fillcolor="#E9F5F8"];
        ui [label="Streamlit dashboard", fillcolor="#15171C", fontcolor="#FFFFFF"];
        pg -> dbx [label="1 ETL (Sync now)"];
        pg -> mongo [label="2 import, ids kept"];
        mongo -> mongo [label="3 endorsements, likes"];
        mongo -> pg [label="4 totals synced back"];
        pg -> vec [label="5 embed jobs"];
        mongo -> vec [xlabel=<<table border="0" cellpadding="5"><tr><td>5 embed resumes</td></tr></table>>,
                      constraint=false];
        vec -> pg [label="6 similarity + join back"];
        pg -> ui [label="7"]; dbx -> ui [label="7"]; mongo -> ui [label="7"]; vec -> ui [label="7"];
    }""", width="stretch")

st.caption("Connection details are read from .streamlit/secrets.toml, which is never stored in the repository.")

ui.page_end()
