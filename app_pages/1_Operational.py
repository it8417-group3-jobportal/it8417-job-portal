"""
Operational page: the two PostgreSQL schemas (agency_platform and partner_board).

    * schema switch       agency_platform / partner_board / compare both  (two-schema comparison toggle)
    * browse              tables with row counts, a preview of any table, the views from sql/05
    * change data         CREATE an application (a simulated new transaction), UPDATE its status,
                          DELETE it, and CREATE or DELETE a partner-board submission - the tables
                          update at once. A new row's id is filled in for the next step, and the id
                          boxes start empty, so nothing is changed by accident.
"""
import streamlit as st

from app import operational as op
from app import ui

ui.page_setup("Operational", ":material/database:")
ui.hero("Operational data",
        "Supabase PostgreSQL: the agency and the partner board keep the same kind of data in two schemas "
        "with different structures.",
        ":material/database:",
        chips=["Supabase PostgreSQL 17", "agency_platform: 5 tables", "partner_board: 4 tables", "3 views"])

if not ui.available("supabase"):
    ui.not_available("supabase")
    ui.page_end()
    st.stop()


@st.cache_data(ttl=300, show_spinner=False)
def read(function_name, *args):
    """Cached call of a read function from app/operational.py (cleared after every change)."""
    return getattr(op, function_name)(*args)


def changed(message, fill=None, untick=()):
    """After a change: clear the cached reads, keep the message, fill widgets for the next step
    (fill, e.g. the new application id) or untick confirmation boxes, and draw the page again.
    A box that is already on the page cannot be changed in this run, so it is unticked at the
    start of the next run (see below), which also updates the box in the browser."""
    st.cache_data.clear()
    st.session_state["last_change"] = message
    for key, value in (fill or {}).items():
        st.session_state[key] = value
    st.session_state["untick_next_run"] = list(untick)
    st.rerun()


for box in st.session_state.pop("untick_next_run", []):
    st.session_state[box] = False


st.write("")
view = st.radio("Schema", ["agency_platform", "partner_board", "Compare both schemas"], horizontal=True,
                key="schema_view")

try:
    if view in op.TABLES:
        left, right = st.columns([1, 2], gap="medium")
        with left, ui.card("tables"):
            ui.section(f"Tables in {view}", ":material/table_chart:", "Columns and rows of each table.")
            st.dataframe(read("schema_overview", view), hide_index=True, width="stretch")
            ui.show_query(op.schema_overview)
        with right, ui.card("preview"):
            ui.section("Table preview", ":material/visibility:", "The newest 50 rows of the chosen table.")
            table = st.selectbox("Table", op.TABLES[view], key=f"table_{view}")
            st.dataframe(read("preview", view, table, 50), hide_index=True, width="stretch", height=280)
            ui.show_query(op.preview)

        if view == "agency_platform":
            with ui.card("pipeline"):
                ui.section("Hiring pipeline per job", ":material/filter_alt:",
                           "View v_job_pipeline: the applications, interviews and hires of each job.", tag="view")
                categories = ["All"] + sorted(read("job_pipeline")["job_category"].unique())
                category = st.selectbox("Job category", categories, key="op_category")
                st.dataframe(read("job_pipeline", None if category == "All" else category),
                             hide_index=True, width="stretch")
                ui.show_query(op.job_pipeline, view="agency_platform.v_job_pipeline")
            with ui.card("application_detail"):
                ui.section("Latest applications with their last interview", ":material/event_note:",
                           "View v_application_detail.", tag="view")
                st.dataframe(read("application_detail", 100), hide_index=True, width="stretch", height=300)
                ui.show_query(op.application_detail, view="agency_platform.v_application_detail")
        else:
            with ui.card("vacancies"):
                ui.section("Submissions per vacancy", ":material/assignment:",
                           "View v_vacancy_summary. There is no company table and no interview table here: the "
                           "company is read from the vacancy row, and the free-text stage is grouped with pattern "
                           "matching.", tag="view")
                st.dataframe(read("vacancy_summary"), hide_index=True, width="stretch")
                ui.show_query(op.vacancy_summary, view="partner_board.v_vacancy_summary")
    else:
        with ui.card("structures"):
            ui.section("Same entities, different structures", ":material/compare_arrows:",
                       "The columns of every table in both schemas.")
            a_col, p_col = st.columns(2, gap="medium")
            with a_col:
                st.markdown("**agency_platform**: normalised, numeric keys")
                st.dataframe(read("table_columns", "agency_platform"), hide_index=True, width="stretch", height=360)
            with p_col:
                st.markdown("**partner_board**: denormalised, text keys and free text")
                st.dataframe(read("table_columns", "partner_board"), hide_index=True, width="stretch", height=360)
            ui.show_query(op.table_columns)
        people, jobs = read("people_on_both"), read("jobs_on_both")
        left, right = st.columns(2, gap="medium")
        with left, ui.card("people"):
            ui.section(f"{len(people)} candidate rows match a partner-board applicant", ":material/group:",
                       "Matched on the e-mail after removing spaces and letter case: the only key both schemas "
                       "share. The warehouse merges these people into one dim_candidate row.", tag="query C")
            st.dataframe(people, hide_index=True, width="stretch", height=250)
            ui.show_query(op.people_on_both)
        with right, ui.card("jobs"):
            ui.section(f"{len(jobs)} agency jobs were also advertised on the partner board", ":material/work_history:",
                       "Matched on the normalised company name, city, title and posting date.", tag="query D")
            st.dataframe(jobs, hide_index=True, width="stretch", height=250)
            ui.show_query(op.jobs_on_both)
except Exception as exc:
    ui.show_error(exc)

# ------------------------------------------------------------------------------- write actions
with ui.card("changes"):
    ui.section("Change the operational data", ":material/edit_square:",
               "Every action runs in one PostgreSQL transaction. New applications are picked up by Sync now "
               "on the Warehouse page.", tag="write")
    notice = st.container()        # always here, so the tabs below never move when a message appears
    if "last_change" in st.session_state:
        notice.success(st.session_state.pop("last_change"), icon=":material/check_circle:")

    # key + on_change: the open tab is remembered, so it stays open after Save, Update or Delete
    create_tab, update_tab, delete_tab, partner_tab = st.tabs([
        ":material/add_circle: New application", ":material/sync_alt: Update status",
        ":material/delete: Delete application", ":material/post_add: Partner-board submission"],
        key="change_tab", on_change="rerun")

    with create_tab:
        try:
            search = st.text_input("Find a candidate (name or e-mail)", key="cand_search",
                                   placeholder="Type a name or an e-mail")
            candidates = read("find_candidates", search, 50)
            if candidates.empty:
                st.caption("No candidate matches that search.")
            # Nothing is chosen until you pick someone (unless the search found exactly one person).
            # No key: the choice is cleared whenever the search changes the list.
            candidate = st.selectbox("Candidate", list(candidates.itertuples(index=False)),
                                     index=0 if len(candidates) == 1 else None, placeholder="Choose a candidate",
                                     format_func=lambda c: f"{c.candidate_id} - {c.name} ({c.email})")
            jobs = read("open_jobs")
            if candidate is not None:   # only offer the open jobs this person has not applied to yet
                jobs = jobs[~jobs.job_id.isin(read("jobs_applied_by", candidate.candidate_id))]
            with st.form("new_application"):
                job = st.selectbox("Open job", list(jobs.itertuples(index=False)), index=None,
                                   placeholder="Choose an open job",
                                   format_func=lambda j: f"{j.job_id} - {j.title} at {j.company_name}")
                left, right = st.columns(2)
                channel = left.selectbox("Channel", op.CHANNELS)
                salary = right.number_input("Expected salary (BHD per month, 0 = not given)", 0, 20000, 900, step=50)
                if st.form_submit_button("Save application", type="primary", icon=":material/save:"):
                    if candidate is None:
                        st.warning("Choose a candidate first.", icon=":material/info:")
                    elif jobs.empty:
                        st.warning("This candidate has already applied to every open job.", icon=":material/info:")
                    elif job is None:
                        st.warning("Choose an open job first.", icon=":material/info:")
                    else:
                        with st.spinner("Saving the application ..."):
                            new_id = op.add_application(candidate.candidate_id, job.job_id, channel, salary or None)
                        changed(f"Application {new_id} saved for candidate {candidate.candidate_id} "
                                f"and job {job.job_id}. Its id is already filled in on the Update status "
                                "and Delete application tabs.", fill={"upd_id": new_id, "del_id": new_id})
        except ValueError as exc:
            st.error(str(exc))
        except Exception as exc:
            ui.show_error(exc)
        st.markdown("**Newest applications**")
        st.dataframe(read("latest_applications", 8), hide_index=True, width="stretch")
        ui.show_query(op.add_application, note="The three checks and the insert run in one transaction.")

    with update_tab:
        with st.form("update_status"):
            left, right = st.columns(2)
            app_id = left.number_input("Application id", min_value=1, step=1, value=None, key="upd_id",
                                       placeholder="Type an id")
            status = right.selectbox("New status", op.STATUSES, index=2)
            st.caption("Moving an application to 'interview' also books the next interview round. "
                       "Use an application you added, so the original data stays as it is.")
            if st.form_submit_button("Update status", type="primary", icon=":material/sync_alt:"):
                if app_id is None:
                    st.warning("Type the application id first.", icon=":material/info:")
                else:
                    try:
                        with st.spinner("Updating the status ..."):
                            op.update_application_status(app_id, status)
                        changed(f"Application {app_id} is now '{status}'.")
                    except ValueError as exc:
                        st.error(str(exc))
                    except Exception as exc:
                        ui.show_error(exc)
        ui.show_query(op.update_application_status,
                      note="The insert only runs when the new status is 'interview', in the same transaction.")

    with delete_tab:
        with st.form("delete_application"):
            del_id = st.number_input("Application id", min_value=1, step=1, value=None, key="del_id",
                                     placeholder="Type an id")
            sure = st.checkbox("Yes, delete this application and its interviews", key="del_sure")
            if st.form_submit_button("Delete", icon=":material/delete:"):
                if del_id is None:
                    st.warning("Type the application id first.", icon=":material/info:")
                elif not sure:
                    st.warning("Tick the box to confirm.", icon=":material/info:")
                else:
                    try:
                        with st.spinner("Deleting the application ..."):
                            op.delete_application(del_id)
                        changed(f"Application {del_id} deleted.", untick=("del_sure",))
                    except ValueError as exc:
                        st.error(str(exc))
                    except Exception as exc:
                        ui.show_error(exc)
        ui.show_query(op.delete_application,
                      note="Its interviews are deleted with it by the foreign key (ON DELETE CASCADE).")

    with partner_tab:
        with st.form("new_submission"):
            left, right = st.columns(2)
            ref = left.text_input("Applicant ref", "PBA-00001")
            code = right.text_input("Vacancy code", "VAC-1070")
            source = left.selectbox("Source", ["PB-WEB", "PB-APP", "PB-SOC", "PB-UNI", "PB-EMP", "PB-NEWS"])
            stage = right.selectbox("Stage (free text on this platform)", op.PARTNER_STAGES)
            if st.form_submit_button("Save submission", type="primary", icon=":material/save:"):
                try:
                    with st.spinner("Saving the submission ..."):
                        new_id = op.add_submission(ref.strip(), code.strip(), source, stage)
                    changed(f"Submission {new_id} saved on the partner board. Its id is already filled in "
                            "below, so you can delete it again.", fill={"del_sub_id": new_id})
                except ValueError as exc:
                    st.error(str(exc))
                except Exception as exc:
                    ui.show_error(exc)
        st.markdown("**Newest submissions**")
        st.dataframe(read("latest_submissions", 5), hide_index=True, width="stretch")
        with st.form("delete_submission"):
            left, right = st.columns([1, 2], vertical_alignment="bottom")
            sub_id = left.number_input("Submission id", min_value=1, step=1, value=None, key="del_sub_id",
                                       placeholder="Type an id")
            sure_sub = right.checkbox("Yes, delete this submission", key="del_sub_sure")
            if st.form_submit_button("Delete submission", icon=":material/delete:"):
                if sub_id is None:
                    st.warning("Type the submission id first.", icon=":material/info:")
                elif not sure_sub:
                    st.warning("Tick the box to confirm.", icon=":material/info:")
                else:
                    try:
                        with st.spinner("Deleting the submission ..."):
                            op.delete_submission(sub_id)
                        changed(f"Submission {sub_id} deleted.", untick=("del_sub_sure",))
                    except ValueError as exc:
                        st.error(str(exc))
                    except Exception as exc:
                        ui.show_error(exc)
        ui.show_query(op.add_submission, op.delete_submission)

ui.page_end()
