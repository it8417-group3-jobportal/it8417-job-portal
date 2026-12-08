"""
Job Search page (flow 6): search the jobs of both platforms by meaning.

    * the search text becomes a vector (all-MiniLM-L6-v2) and pgvector ranks the job vectors
    * the results are joined back to job_posting and company (agency) and vacancy (partner board)
    * for one chosen job: its record and applications (PostgreSQL), the cleaned numbers from the
      warehouse (Databricks) and the recruiter notes about it (MongoDB)
"""
import streamlit as st

from app import embeddings, search, ui

ui.page_setup("Job Search", ":material/manage_search:")
ui.hero("Job search by meaning",
        "Type what you want in your own words. The text becomes a vector with the same model as the job texts, "
        "and pgvector ranks the jobs of both platforms by cosine similarity (1 = same meaning).",
        ":material/manage_search:",
        chips=["pgvector 0.8.2", "all-MiniLM-L6-v2", "agency + partner board"])

if not ui.available("supabase"):
    ui.not_available("supabase")
    ui.page_end()
    st.stop()


@st.cache_resource(show_spinner="Loading the language model (only the first search after the dashboard starts) ...")
def language_model():
    """The language model, loaded once and shared by every visitor."""
    return embeddings.get_model()


@st.cache_data(ttl=300, show_spinner="Searching ...")
def find_jobs(text, limit, work_mode, platform, open_only):
    """The search results; the same search within 5 minutes is not run again."""
    return search.search_jobs(text, limit, work_mode, platform, open_only)


@st.cache_data(ttl=300, show_spinner="Asking the warehouse ...")
def warehouse(platform, ref):
    """The warehouse numbers of one job, kept for 5 minutes (Databricks is the slowest platform)."""
    return search.warehouse_numbers(platform, ref)


def show_details(pick):
    """PostgreSQL record and applications, warehouse numbers and recruiter notes for one result."""
    try:
        job, stages = search.job_details(pick.platform, pick.ref)
    except Exception as exc:
        ui.show_error(exc)
        return
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.markdown(f"#### {job['title']}")
        st.markdown(f":material/apartment: **{job['company']}** ({job['industry']})  \n"
                    f":material/location_on: {pick.city}, {pick.work_mode}  \n"
                    f":material/payments: {pick.salary}")
        st.caption(f"Posted {job['posted']}, closing {job['closing']}")
        st.write(job["description"] or "No description on this vacancy.")      # 2 partner vacancies have none
    with right:
        st.markdown("**:material/database: PostgreSQL: applications as they are stored**")
        st.dataframe(stages, hide_index=True, width="stretch")
        st.markdown("**:material/analytics: Databricks: both platforms, duplicates merged** (as of the last Sync now)")
        if ui.available("databricks"):
            try:
                st.dataframe(warehouse(pick.platform, pick.ref), hide_index=True, width="stretch")
            except Exception as exc:
                ui.show_error(exc)
        else:
            ui.not_available("databricks")
    if pick.platform == "Agency":
        st.markdown("**:material/description: MongoDB: recruiter notes about this job**")
        if ui.available("mongodb"):
            total, newest = search.notes_for_job(int(pick.ref))
            if total == 0:
                st.caption("No recruiter notes about this job yet.")
            else:
                st.caption(f"{total} note(s); the newest are shown.")
                st.dataframe(newest, hide_index=True, width="stretch")
        else:
            ui.not_available("mongodb")


def use_example():
    """A click on an example search copies it into the search box."""
    if st.session_state.get("example_pick"):
        st.session_state["job_query"] = st.session_state["example_pick"]
    st.session_state["example_pick"] = None


st.write("")
st.session_state.setdefault("job_query", search.EXAMPLES[0])      # the first search shown when the page opens
with ui.card("search"):
    ui.section("What job are you looking for?", ":material/search:", tag="flow 6")
    text = st.text_input("What job are you looking for?", max_chars=300, key="job_query",
                         label_visibility="collapsed", placeholder="For example: remote data analyst role with Python")
    st.pills("Or try one of these", search.EXAMPLES, key="example_pick", on_change=use_example)
    a, b, c, d = st.columns([3, 3, 1, 1], vertical_alignment="bottom")
    platform = a.radio("Platforms", search.PLATFORMS, horizontal=True, key="search_platform")
    work_mode = b.radio("Work mode", search.WORK_MODES, horizontal=True, key="search_mode")
    limit = c.number_input("Results", min_value=3, max_value=30, value=10, key="search_limit")
    open_only = d.checkbox("Open jobs only", key="search_open")

try:
    language_model()
    results = find_jobs(text, int(limit), work_mode, platform, open_only)
except ValueError as exc:
    st.warning(str(exc), icon=":material/info:")
    results = None
except Exception as exc:
    ui.show_error(exc)
    results = None

if results is not None and results.empty:
    st.info("No job matches these filters. Try another work mode or untick 'Open jobs only'.",
            icon=":material/search_off:")
elif results is not None:
    if search.weak_match(results):
        st.info("None of these jobs is close in meaning to your words, so they are only the nearest ones. "
                "Try describing the job in a few words, for example 'help customers on the phone'.",
                icon=":material/help:")
    with ui.card("results"):
        ui.section(f"{len(results)} best matches", ":material/format_list_numbered:",
                   "Best match first. A job advertised on both platforms is listed once, with its partner-board "
                   "vacancy code under 'partner copy'.", tag="pgvector")
        st.dataframe(results, hide_index=True, width="stretch", column_order=[
            "similarity", "platform", "ref", "title", "company", "work_mode", "salary", "status", "applications",
            "also_on_partner_board"], column_config={
            "similarity": st.column_config.ProgressColumn("similarity", min_value=0.0, max_value=1.0, format="%.3f",
                                                          width="small"),
            "ref": "job / vacancy", "work_mode": "work mode", "applications": "applied",
            "also_on_partner_board": "partner copy"})
        ui.show_query(search.search_jobs, note="%(vector)s is your search text as 384 numbers. <=> is the cosine "
                                               "distance in pgvector, so similarity = 1 - distance.")
    with ui.card("details"):
        ui.section("One job in detail", ":material/work:",
                   "The chosen job from all four roles: PostgreSQL, the warehouse and MongoDB.")
        choice = st.selectbox("Job", list(results.itertuples(index=False)), key="search_pick",
                              format_func=lambda r: f"{r.title} at {r.company} ({r.platform} {r.ref}, "
                                                    f"similarity {r.similarity:.3f})")
        show_details(choice)
        ui.show_query(search.job_details, search.warehouse_numbers, search.notes_for_job,
                      note="job_details() runs the first two queries for an agency job and the last two for a "
                           "partner-board vacancy.")

ui.page_end()
