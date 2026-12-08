"""
Candidate Profiles page: the MongoDB collections candidate_profiles and recruiter_notes.

    * one profile, split into what was imported from PostgreSQL and what was added in MongoDB
    * Like / Unlike: the like count changes at once ($inc) and the same person stays chosen
    * endorsements ($push / $pull) and recruiter notes: add and remove
    * aggregations: best-rated candidates, most endorsed skills
    * flow 4: sync the endorsement and like totals back to PostgreSQL
    * vector search: the best candidates for a job (resume embeddings in pgvector)

Nothing is chosen in the two remove lists until you pick it, except the endorsement or note you
have just added, so a click on Remove cannot delete imported data by accident.
"""
import streamlit as st

from app import operational as op
from app import profiles as pr
from app import ui

ui.page_setup("Candidate Profiles", ":material/badge:")
ui.hero("Candidate profiles",
        "MongoDB Atlas: each profile was copied from PostgreSQL with its id, then extended with endorsements, "
        "likes and recruiter notes that exist only here.",
        ":material/badge:",
        chips=["MongoDB Atlas M0", "candidate_profiles", "recruiter_notes", "3 indexes"])

if not (ui.available("mongodb") and ui.available("supabase")):
    ui.not_available("mongodb" if not ui.available("mongodb") else "supabase")
    ui.page_end()
    st.stop()


def remember(message, icon=":material/check_circle:"):
    """Keep a message for the next run, where it appears as a toast. The last sync-back result is
    forgotten, because it no longer matches the data."""
    st.session_state["profile_toast"] = (message, icon)
    st.session_state.pop("sync_back_result", None)


def changed(message, icon=":material/check_circle:"):
    """Keep the message (see remember()) and draw the page again at once."""
    remember(message, icon)
    st.rerun()


def stars(rating):
    """A 1 to 5 rating as five stars, e.g. 4 -> four full stars and one empty one."""
    rating = max(0, min(5, int(rating or 0)))
    return "★" * rating + "☆" * (5 - rating)


def save_endorsement(candidate_id, name):
    """Form callback. After a mistake the typed text stays and the reason is shown. After saving,
    the text boxes are emptied and the new endorsement is chosen in the remove list. (A callback runs
    before the page is drawn, so a toast shows that it is working instead of a spinner.)"""
    st.toast("Saving the endorsement ...", icon=":material/hourglass_top:")
    s = st.session_state
    try:
        new_id = pr.add_endorsement(candidate_id, s.get("end_name"), s.get("end_relation"), s.get("end_skill"),
                                    s.get("end_rating", 4), s.get("end_comment"))
    except Exception as exc:
        s["endorse_error"] = ui.error_text(exc)
        return
    for key in ("end_name", "end_skill", "end_comment"):
        s[key] = ""
    s["endorsement_pick"] = new_id
    remember(f"Endorsement saved for {name}.", ":material/rate_review:")


def save_note(candidate_id):
    """Form callback, like save_endorsement."""
    st.toast("Saving the note ...", icon=":material/hourglass_top:")
    s = st.session_state
    try:
        new_id = pr.add_note(candidate_id, s.get("note_recruiter"), s.get("note_text"),
                             (s.get("note_tags") or "").split(","))
    except Exception as exc:
        s["note_error"] = ui.error_text(exc)
        return
    for key in ("note_recruiter", "note_text", "note_tags"):
        s[key] = ""
    s["note_pick"] = new_id
    remember("Note saved.", ":material/sticky_note_2:")


@st.cache_data(ttl=300, show_spinner=False)
def all_jobs():
    """Every agency job for the 'Best candidates for a job' list, kept for 5 minutes."""
    return op.job_pipeline()


st.write("")
try:
    totals = pr.counts()
    a, b, c, d = st.columns(4)
    a.metric(":material/badge: Profiles", ui.num(totals["profiles"]))
    b.metric(":material/reviews: Endorsements", ui.num(totals["endorsements"]))
    c.metric(":material/thumb_up: Likes", ui.num(totals["likes"]))
    d.metric(":material/sticky_note_2: Recruiter notes", ui.num(totals["notes"]))
except Exception as exc:
    ui.show_error(exc)
    ui.page_end()
    st.stop()

if "profile_toast" in st.session_state:
    message, icon = st.session_state.pop("profile_toast")
    st.toast(message, icon=icon)

# ------------------------------------------------------------------------------- one profile
with ui.card("profile"):
    ui.section("A candidate's profile", ":material/person_search:",
               "Step 1 copied candidate_id, name and resume_summary from PostgreSQL (ids kept). "
               "Step 2 added endorsements and likes, which exist only in MongoDB.")
    left, right = st.columns([1, 2])
    search = left.text_input("Find a candidate by name", key="profile_search", placeholder="Type a name")
    doc = None
    try:
        found = pr.search_profiles(search, 50)
        if found.empty:
            right.info("No profile matches that name.", icon=":material/search_off:")
        else:
            # The options are candidate ids, and the labels hold nothing that changes (no like count),
            # so the chosen person stays chosen after Like, Unlike or a new endorsement.
            names = {int(r.candidate_id): f"{r.candidate_id} - {r.name}" for r in found.itertuples(index=False)}
            chosen = right.selectbox("Candidate (most liked first)", list(names), key="profile_pick",
                                     format_func=lambda i: names.get(i, str(i)))
            doc = pr.profile(chosen)
    except Exception as exc:
        ui.show_error(exc)
    if doc is not None:
        endorsements = doc.get("endorsements", [])
        likes = int(doc.get("profile_likes", 0))
        ratings = [e["rating"] for e in endorsements if e.get("rating")]
        ui.avatar(doc["name"], f"candidate_id {doc['candidate_id']} · {len(endorsements)} "
                  f"endorsement{'' if len(endorsements) == 1 else 's'}"
                  + (f" · average rating {sum(ratings) / len(ratings):.1f} of 5" if ratings else ""))
        left, right = st.columns(2, gap="large")
        with left:
            st.markdown("##### :material/download: Imported from PostgreSQL")
            st.markdown(f"**candidate_id:** {doc['candidate_id']}  \n**name:** {doc['name']}")
            st.info(doc.get("resume_summary") or "No resume summary.", icon=":material/description:")
        with right:
            st.markdown("##### :material/add_circle: Added in MongoDB")
            like_col, unlike_col, count_col = st.columns([1, 1, 1.4])
            try:
                if like_col.button("Like", key="like", type="primary", icon=":material/thumb_up:", width="stretch"):
                    with st.spinner("Saving the like ..."):
                        total = pr.like_profile(doc["_id"])
                    changed(f"Liked. {doc['name']} now has {total} likes.", ":material/thumb_up:")
                if unlike_col.button("Unlike", key="unlike", icon=":material/thumb_down:", width="stretch",
                                     disabled=likes == 0, help="No likes to remove yet." if likes == 0 else None):
                    with st.spinner("Removing the like ..."):
                        total = pr.unlike_profile(doc["_id"])
                    changed(f"Like removed. {doc['name']} now has {total} likes.", ":material/thumb_down:")
            except ValueError as exc:
                changed(str(exc), ":material/info:")
            except Exception as exc:
                ui.show_error(exc)
            count_col.metric(":material/favorite: profile_likes", ui.num(likes))
            if endorsements:
                st.dataframe([{"endorser": e.get("endorser"), "relation": e.get("relation"), "skill": e.get("skill"),
                               "rating": stars(e.get("rating")), "comment": e.get("comment"), "source": e.get("source")}
                              for e in endorsements], hide_index=True, width="stretch")
            else:
                st.caption("No endorsements yet.")
    ui.show_query(pr.search_profiles, pr.profile, pr.like_profile)

if doc is not None:
    left, right = st.columns(2, gap="medium")
    with left, ui.card("endorse"):
        ui.section("Endorsements", ":material/rate_review:",
                   f"Add one to {doc['name']}'s profile (\\$push) or remove one (\\$pull). The profile above "
                   "changes straight away.", tag="$push / $pull")    # \$: a plain $ sign, not a maths formula
        with st.form("endorse"):
            f1, f2 = st.columns(2)
            f1.text_input("Your name", key="end_name")
            f2.selectbox("You are the candidate's", pr.RELATIONS, key="end_relation")
            f3, f4 = st.columns([3, 1])
            f3.text_input("Skill", key="end_skill")
            f4.number_input("Rating", 1, 5, 4, key="end_rating")
            st.text_input("Comment (optional)", key="end_comment")
            if "endorse_error" in st.session_state:
                st.error(st.session_state.pop("endorse_error"), icon=":material/error:")
            st.form_submit_button("Save endorsement", type="primary", icon=":material/save:",
                                  on_click=save_endorsement, args=(doc["_id"], doc["name"]))
        labels = {e["endorsement_id"]: f"{e.get('endorser')} · {e.get('skill')} · {stars(e.get('rating'))} "
                                       f"({e['endorsement_id']})"
                  for e in reversed(endorsements) if e.get("endorsement_id")}
        if labels:
            r1, r2 = st.columns([2, 1], vertical_alignment="bottom")
            pick = r1.selectbox("Remove an endorsement (newest first)", list(labels), index=None,
                                key="endorsement_pick", placeholder="Choose an endorsement",
                                format_func=lambda i: labels.get(i, str(i)))
            if r2.button("Remove", key="remove_endorsement", icon=":material/delete:", width="stretch",
                         disabled=pick is None):
                try:
                    with st.spinner("Removing the endorsement ..."):
                        pr.remove_endorsement(doc["_id"], pick)
                    changed("Endorsement removed.", ":material/delete:")
                except Exception as exc:
                    ui.show_error(exc)
        ui.show_query(pr.add_endorsement, pr.remove_endorsement)

    with right, ui.card("notes"):
        ui.section("Recruiter notes", ":material/sticky_note_2:",
                   f"Notes about {doc['name']} in the recruiter_notes collection, newest first.")
        try:
            notes = pr.notes_for(doc["_id"])
        except Exception as exc:
            ui.show_error(exc)
            notes = None
        if notes is not None and notes.empty:
            st.caption("No notes yet.")
        elif notes is not None:
            st.dataframe(notes.drop(columns=["note_id"]), hide_index=True, width="stretch", height=150)
        with st.form("note"):
            n1, n2 = st.columns([1, 2])
            n1.text_input("Recruiter", key="note_recruiter")
            n2.text_input("Note", key="note_text")
            st.text_input("Tags, separated by commas", key="note_tags", placeholder="interview, follow-up")
            if "note_error" in st.session_state:
                st.error(st.session_state.pop("note_error"), icon=":material/error:")
            st.form_submit_button("Save note", type="primary", icon=":material/save:",
                                  on_click=save_note, args=(doc["_id"],))
        if notes is not None and not notes.empty:
            note_labels = {n.note_id: f"{n.created_at:%Y-%m-%d} · {n.recruiter} · {n.note[:50]}"
                           for n in notes.itertuples(index=False)}
            d1, d2 = st.columns([2, 1], vertical_alignment="bottom")
            to_delete = d1.selectbox("Delete a note (newest first)", list(note_labels), index=None, key="note_pick",
                                     placeholder="Choose a note", format_func=lambda i: note_labels.get(i, str(i)))
            if d2.button("Delete note", key="delete_note", icon=":material/delete:", width="stretch",
                         disabled=to_delete is None):
                try:
                    with st.spinner("Deleting the note ..."):
                        pr.delete_note(to_delete)
                    changed("Note deleted.", ":material/delete:")
                except Exception as exc:
                    ui.show_error(exc)
        ui.show_query(pr.notes_for, pr.add_note, pr.delete_note)

# ------------------------------------------------------------------------------- aggregations
left, right = st.columns(2, gap="medium")
with left, ui.card("top_rated"):
    ui.section("Best-rated candidates", ":material/star:",
               "Average rating of candidates with at least two endorsements.", tag="aggregation")
    try:
        st.dataframe(pr.top_rated(), hide_index=True, width="stretch")
    except Exception as exc:
        ui.show_error(exc)
    ui.show_query(pr.top_rated)
with right, ui.card("skills"):
    ui.section("Most endorsed skills", ":material/trending_up:",
               "How often each skill was endorsed and its average rating.", tag="aggregation")
    try:
        st.dataframe(pr.skills_summary(8), hide_index=True, width="stretch")
    except Exception as exc:
        ui.show_error(exc)
    ui.show_query(pr.skills_summary)

# ------------------------------------------------------------------------------- flow 4
with ui.card("sync_back"):
    ui.section("Sync counts to PostgreSQL", ":material/cloud_sync:",
               "Writes each profile's number of endorsements and likes into agency_platform.candidate "
               "(endorsement_count, profile_likes). Only changed rows are updated.", tag="flow 4")
    if st.button("Sync counts to PostgreSQL", key="sync_back", type="primary", icon=":material/sync:"):
        try:
            with st.spinner("Writing the counts to PostgreSQL ..."):
                st.session_state["sync_back_result"] = pr.sync_counts_to_postgres()
            st.cache_data.clear()                 # the other pages read the candidate table again
        except Exception as exc:
            ui.show_error(exc)
    if "sync_back_result" in st.session_state:
        r = st.session_state["sync_back_result"]
        st.success(f"{r['changed']} candidate row(s) updated in PostgreSQL.", icon=":material/check_circle:")
        st.dataframe({"": ["endorsements in PostgreSQL", "likes in PostgreSQL"],
                      "before": [r["before"]["endorsements"], r["before"]["likes"]],
                      "after": [r["after"]["endorsements"], r["after"]["likes"]]}, hide_index=True, width="content")
    ui.show_query(pr.sync_counts_to_postgres)

# ------------------------------------------------------------------------------- vector search
with ui.card("best"):
    ui.section("Best candidates for a job", ":material/how_to_reg:",
               "Each resume summary (from MongoDB) and each job description is stored as a vector in pgvector. "
               "The closest resumes are shown with their endorsements and likes from MongoDB.", tag="pgvector")
    try:
        jobs = all_jobs()
        job = st.selectbox("Job", list(jobs.itertuples(index=False)), key="best_job",
                           format_func=lambda j: f"{j.job_id} - {j.title} at {j.company_name}")
        if job is not None:
            best = pr.best_candidates(job.job_id, 5)
            if not best.empty:
                best["similarity"] = best["similarity"].astype(float)
            st.dataframe(best, hide_index=True, width="stretch", column_config={
                "similarity": st.column_config.ProgressColumn("similarity", min_value=0.0, max_value=1.0,
                                                              format="%.3f", width="small")})
    except Exception as exc:
        ui.show_error(exc)
    ui.show_query(pr.best_candidates)

ui.page_end()
