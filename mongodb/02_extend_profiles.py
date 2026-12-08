"""
Flow 3 (inside MongoDB), step 2 of the two-step population: add data that only exists in MongoDB.

  * candidate_profiles get an embedded array endorsements[] (who endorsed which skill, a
    rating from 1 to 5 and a comment) and a profile_likes counter
  * a second collection, recruiter_notes, gets short notes that recruiters wrote about
    candidates and the jobs they applied for

Profiles that were already extended are skipped, so endorsements and likes added later from
the dashboard are never overwritten. A fixed random seed gives the same sample data every run.
An endorsement is never dated before the person registered, and a note never before the
application it is about (see not_before()).

    .venv\\Scripts\\python mongodb\\02_extend_profiles.py
"""
import datetime as dt
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pymongo import UpdateOne  # noqa: E402

from app import db  # noqa: E402

rng = random.Random(8417)
START, END = dt.datetime(2025, 3, 1), dt.datetime(2026, 11, 20)
ENDORSERS = [("Noora Al-Mansoori", "recruiter"), ("Hamad Salman", "recruiter"), ("Priya Nair", "recruiter"),
             ("Khalid Al-Aradi", "former manager"), ("Sara Mahdi", "former manager"), ("Emma Clarke", "colleague"),
             ("Ahmed Yateem", "colleague"), ("Layla Al-Bassam", "client"), ("Joy Mendoza", "colleague"),
             ("Nasser Khalaf", "former manager")]
COMMENTS = {
    5: ["Excellent {skill} skills. Delivered great work on every project.",
        "One of the best people I have worked with on {skill}."],
    4: ["Very good with {skill} and easy to work with.", "Reliable and strong in {skill}."],
    3: ["Good {skill} basics, needs a bit more experience.", "Solid on {skill}, with room to grow."],
    2: ["Knows some {skill} but is not confident yet."],
    1: ["Struggled with {skill} during the project."],
}
NOTES = ["Called about the {title} role. Available to start in {weeks} weeks.",
         "Strong {skill} skills. Arrange a technical interview.",
         "Asked for a salary above the budget for the {title} role.",
         "Sent the CV to the hiring manager for the {title} role.",
         "Did not answer two calls. Try again next week.",
         "Very good first interview. Hiring manager wants a second round.",
         "Prefers remote or hybrid work. Keep in mind for future roles."]
NOTE_TAGS = {0: ["availability"], 1: ["skills", "interview"], 2: ["salary"], 3: ["shortlist"],
             4: ["follow-up"], 5: ["interview"], 6: ["work-mode"]}
RECRUITERS = ["Noora Al-Mansoori", "Hamad Salman", "Priya Nair", "Fatema Jaffar", "Omar Haddad", "Grace Santos"]


def when():
    """A random moment in the sample period (START to END)."""
    return START + dt.timedelta(seconds=rng.randint(0, int((END - START).total_seconds())))


def not_before(moment, earliest):
    """A date from when() can fall before the person registered (or before the application a
    note is about). Such a date moves, in the same order, into the time between `earliest` and
    the end of the sample period. No random numbers are used, so no other value changes."""
    if moment >= earliest:
        return moment
    end = max(END, earliest + dt.timedelta(hours=12))
    return earliest + (moment - START) / (earliest - START) * (end - earliest)


def naive_utc(timestamp):
    """A PostgreSQL time as MongoDB stores it (UTC without a time zone)."""
    return timestamp.tz_convert("UTC").tz_localize(None).to_pydatetime()


def skills_of(resume):
    """'Skilled in SQL, Python and Excel.' -> ['SQL', 'Python', 'Excel']"""
    found = re.search(r"Skilled in (.+?)\.", resume or "")
    if not found:
        return ["teamwork"]
    return [s.strip() for s in re.split(r",| and ", found.group(1)) if s.strip()]


def endorsements_for(profile, registered):
    """0 to 5 random endorsements of the person's own skills, oldest first, never dated before they
    registered."""
    skills = skills_of(profile.get("resume_summary"))
    result = []
    for number in range(rng.choice([0, 1, 1, 2, 2, 3, 3, 4, 5])):
        endorser, relation = rng.choice(ENDORSERS)
        skill = rng.choice(skills)
        rating = rng.choices([5, 4, 3, 2, 1], weights=[30, 40, 20, 7, 3])[0]
        result.append({"endorsement_id": f"E{profile['_id']}-{number + 1}", "endorser": endorser,
                       "relation": relation, "skill": skill, "rating": rating,
                       "comment": rng.choice(COMMENTS[rating]).format(skill=skill),
                       "created_at": not_before(when(), registered), "source": "seed"})
    return sorted(result, key=lambda e: e["created_at"])


def main():
    """Extend the profiles that are not extended yet, add the recruiter notes once, then print the totals."""
    mongo = db.mongo_db()
    registered = {int(r.candidate_id): naive_utc(r.registered_at) for r in db.pg_query(
        "select candidate_id, registered_at from agency_platform.candidate").itertuples()}
    profiles = list(mongo["candidate_profiles"].find({"extended_at": {"$exists": False}}).sort("_id", 1))
    operations = []
    for profile in profiles:
        endorsements = endorsements_for(profile, registered[profile["_id"]])
        average = sum(e["rating"] for e in endorsements) / len(endorsements) if endorsements else 0
        # people with better ratings tend to get more likes
        likes = max(0, int(rng.gauss(4 + 3 * average, 4)))
        operations.append(UpdateOne({"_id": profile["_id"]},
                                    {"$set": {"endorsements": endorsements, "profile_likes": likes,
                                              "extended_at": dt.datetime.now(dt.timezone.utc)}}))
    if operations:
        mongo["candidate_profiles"].bulk_write(operations, ordered=False)
    print(f"{len(operations)} profile(s) extended with endorsements and likes.")

    if mongo["recruiter_notes"].count_documents({}) == 0:
        applications = db.pg_query("""
            select a.candidate_id, a.job_id, j.title,
                   min(a.applied_at) over (partition by a.candidate_id, a.job_id) as first_applied
            from agency_platform.application a join agency_platform.job_posting j using (job_id)
            order by a.application_id""")
        chosen = applications.sample(n=220, random_state=8417).itertuples()
        notes = []
        for row in chosen:
            profile = mongo["candidate_profiles"].find_one({"_id": int(row.candidate_id)}, {"resume_summary": 1})
            kind = rng.randrange(len(NOTES))
            notes.append({"candidate_id": int(row.candidate_id), "job_id": int(row.job_id),
                          "recruiter": rng.choice(RECRUITERS),
                          "note": NOTES[kind].format(title=row.title, weeks=rng.choice([2, 4, 6]),
                                                     skill=rng.choice(skills_of(profile["resume_summary"]))),
                          "tags": NOTE_TAGS[kind], "created_at": not_before(when(), naive_utc(row.first_applied)),
                          "source": "seed"})
        mongo["recruiter_notes"].insert_many(notes)
        print(f"{len(notes)} recruiter notes added.")
    totals = list(mongo["candidate_profiles"].aggregate([
        {"$group": {"_id": None, "profiles": {"$sum": 1},
                    "endorsements": {"$sum": {"$size": {"$ifNull": ["$endorsements", []]}}},
                    "likes": {"$sum": "$profile_likes"}}}]))[0]
    print(f"candidate_profiles: {totals['profiles']} profiles, {totals['endorsements']} endorsements, "
          f"{totals['likes']} likes; recruiter_notes: {mongo['recruiter_notes'].count_documents({})} notes.")


if __name__ == "__main__":
    main()
