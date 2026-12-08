"""
Warehouse page: the Databricks star schema.

    * Sync now        runs the PostgreSQL -> Databricks ETL, drawn as five stages (bronze, silver,
                      gold) while it runs, and shows the state before and after
    * source filter   agency only / partner board only / combined, for every chart and table
    * charts          applications by channel and by month
    * drill-down      pick a job category to see its jobs
    * data quality    row counts before and after each cleaning step
"""
import altair as alt
import streamlit as st

from app import etl, pipeline, ui
from app import warehouse as wh

ui.page_setup("Warehouse", ":material/analytics:")
ui.hero("Analytical warehouse",
        "Databricks: both operational schemas cleaned and merged into one star schema. Sync now copies only "
        "what changed since the last run.",
        ":material/analytics:",
        chips=["Databricks SQL warehouse", "fact_application + 4 dimensions", "watermark ETL"])

if not (ui.available("databricks") and ui.available("supabase")):
    ui.not_available("databricks" if not ui.available("databricks") else "supabase")
    ui.page_end()
    st.stop()


@st.cache_data(ttl=300, show_spinner="Reading the warehouse ...")
def read(function_name, *args):
    """Cached call of a query function from app/warehouse.py (cleared after Sync now)."""
    return getattr(wh, function_name)(*args)


@st.cache_data(ttl=300, show_spinner="Comparing PostgreSQL with the warehouse ...")
def sync_state():
    """The counts of both systems for the Sync now card (see etl.state())."""
    return etl.state()


# ------------------------------------------------------------------------------- Sync now
with ui.card("sync"):
    ui.section("Sync now", ":material/sync:",
               "Copies new and changed rows from PostgreSQL into bronze (watermark), then rebuilds silver "
               "(staging) and gold (the star schema).", tag="flow 1")
    try:
        now = sync_state()
        last = st.session_state.get("last_sync")
        before = last["before"] if last and last["before"] else None

        def change(key):
            """The difference made by the last Sync now, shown under the number (None = no arrow)."""
            return (now[key] - before[key]) or None if before else None

        a, b, c, d = st.columns(4)
        a.metric(":material/send: PostgreSQL applications", ui.num(now["pg_applications"]))
        b.metric(":material/assignment: PostgreSQL submissions", ui.num(now["pg_submissions"]))
        c.metric(":material/table_rows: Rows in fact_application", ui.num(now["fact_rows"]),
                 delta=change("fact_rows"), help="The arrow shows what the last Sync now changed.")
        d.metric(":material/pending_actions: Changed rows waiting", ui.num(now["waiting"]),
                 help="New, changed or deleted rows in PostgreSQL that the next Sync now will bring in.")
        if now["unfinished"]:
            st.warning("The last sync stopped before it finished (for example, the page was left while it ran). "
                       "Press Sync now to finish it.", icon=":material/sync_problem:")
    except Exception as exc:
        ui.show_error(exc)
        now = None

    st.write("")
    st.caption("A sync takes about a minute. Stay on this page until it has finished.")
    pressed = st.button("Sync now", type="primary", key="sync_now", icon=":material/sync:")
    board = st.empty()                               # the five stages, redrawn at every step of the sync
    busy = False
    if pressed:
        tracker = pipeline.Tracker(board.html)
        result = etl.run_sync(progress=tracker)
        busy = result["status"] == "busy"            # another sync was running, so this one changed nothing
        if not busy:
            st.cache_data.clear()
            st.session_state["last_sync"] = {"result": result, "stages": tracker.stages, "before": now,
                                             "after": sync_state()}
            st.rerun()                               # draw the page again with the new numbers

    last = st.session_state.get("last_sync") or {}
    board.html(pipeline.html(last.get("stages") or pipeline.idle(now)))
    if busy:
        st.warning("Another sync is running at the moment, so this one did not start. Wait about a minute, "
                   "then press Sync now again.", icon=":material/hourglass_top:")
    if last:
        result = last["result"]
        left, right = st.columns([2, 3], gap="medium")
        with left:
            if result["status"] != "ok":
                st.error(f"Last sync failed: {result['message']}", icon=":material/error:")
            elif result["message"] == "nothing to do":
                st.success(f"Last sync finished in {result['seconds']} s. Nothing had changed, so the warehouse "
                           "was already up to date.", icon=":material/check_circle:")
            else:
                st.success(f"Last sync finished in {result['seconds']} s.", icon=":material/check_circle:")
        if last["before"] and last["after"]:
            with right:
                st.markdown("**Before and after the last sync**")
                st.dataframe({
                    "": ["Rows in fact_application", "agency rows", "partner-board rows", "changed rows waiting"],
                    "before": [last["before"][k] for k in ("fact_rows", "fact_agency", "fact_partner", "waiting")],
                    "after": [last["after"][k] for k in ("fact_rows", "fact_agency", "fact_partner", "waiting")],
                }, hide_index=True, width="stretch")

    # the two incremental extracts (the others copy a whole table), then the star-schema refresh
    incremental = [(f"app/etl.py · {src.table}: only the rows changed after the watermark", src.query)
                   for src in etl.SOURCES if src.watermark]
    ui.show_query(*incremental, "databricks/03_refresh_star_schema.sql",
                  note="%(wm)s is the watermark: the newest change that is already in bronze.")

# ------------------------------------------------------------------------------- analysis
st.write("")
platform = st.radio("Show applications from", wh.PLATFORMS, horizontal=True, key="platform")
try:
    channels = read("by_channel", platform)
    months = read("by_month", platform)
    left, right = st.columns(2, gap="medium")
    with left, ui.card("by_source"):
        ui.section("Applications by source", ":material/bar_chart:",
                   "Applications and hires per platform and channel (query Q1).", tag="Q1")
        bars = alt.Chart(channels).mark_bar(cornerRadiusEnd=3).encode(
            x=alt.X("applications:Q", title="applications"),
            y=alt.Y("channel:N", sort="-x", title=None, axis=alt.Axis(labelLimit=260, labelOverlap=False)),
            color=alt.Color("platform:N", legend=alt.Legend(orient="bottom", title=None)),
            tooltip=["platform", "channel", "applications", "hires", "hire_rate_pct"])
        st.altair_chart(bars.properties(height=440, background="transparent"), width="stretch")
        with st.expander("Show the numbers", icon=":material/table:"):
            st.dataframe(channels, hide_index=True, width="stretch")
        ui.show_query(wh.by_channel)
    with right, ui.card("by_month"):
        ui.section("Applications per month", ":material/show_chart:",
                   "How many applications each platform received every month (query Q2).", tag="Q2")
        line = alt.Chart(months).mark_line(point=alt.OverlayMarkDef(size=36), strokeWidth=2.4).encode(
            x=alt.X("month:T", title=None, axis=alt.Axis(format="%b %Y", labelAngle=0)),
            y=alt.Y("applications:Q", title="applications"),
            color=alt.Color("platform:N", legend=alt.Legend(orient="bottom", title=None)),
            tooltip=[alt.Tooltip("month:T", format="%B %Y"), "platform", "applications"])
        st.altair_chart(line.properties(height=440, background="transparent"), width="stretch")
        with st.expander("Show the numbers", icon=":material/table:"):
            st.dataframe(months, hide_index=True, width="stretch")
        ui.show_query(wh.by_month)

    with ui.card("drill_down"):
        ui.section("Drill down by job category", ":material/account_tree:",
                   "Demand and hires per job category (query Q3). Pick a category to see its jobs and whether "
                   "each one was advertised by the agency, the partner board or both.", tag="Q3")
        categories = read("by_category", platform)
        st.dataframe(categories, hide_index=True, width="stretch")
        category = st.selectbox("Job category", categories["job_category"].tolist(), key="wh_category")
        if category:
            st.dataframe(read("jobs_in_category", category, platform), hide_index=True, width="stretch")
        ui.show_query(wh.by_category, wh.jobs_in_category)

    left, right = st.columns(2, gap="medium")
    with left, ui.card("both_platforms"):
        ui.section("Candidates on both platforms", ":material/group:",
                   "People who applied on one platform or on both (query Q4).", tag="Q4")
        st.dataframe(read("candidate_groups"), hide_index=True, width="stretch")
        ui.show_query(wh.candidate_groups)
    with right, ui.card("quality"):
        ui.section("Data cleaning: rows before and after", ":material/cleaning_services:",
                   "Each cleaning step in staging and how many rows it removed or merged.")
        st.dataframe(read("quality"), hide_index=True, width="stretch")
        ui.show_query(wh.quality, "databricks/02_staging.sql",
                      note="Every Sync now runs 02_staging.sql, which cleans the data and writes these counts "
                           "into etl_quality.")
except Exception as exc:
    ui.show_error(exc)

ui.page_end()
