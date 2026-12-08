"""
Flow 1: PostgreSQL (both schemas) -> Databricks warehouse. "Sync now" runs run_sync().

  1. EXTRACT    read the source tables from Supabase. Applications and submissions are read
                with a WATERMARK: only rows changed since the last load are copied. The small
                tables (people, jobs, companies, interviews, lookups) are copied in full.
  2. LOAD       write the rows into bronze tables in Databricks: a raw copy plus the load time.
  3. TRANSFORM  rebuild the staging tables (databricks/02_staging.sql) and refresh the star
                schema (databricks/03_refresh_star_schema.sql).
  4. VERIFY     count both systems again and write one audit row to etl.sync_log in PostgreSQL.

While it runs, the Warehouse page draws these steps as five stages: changes, bronze, silver,
gold and check (see app/pipeline.py and the progress argument of run_sync()). Only one sync
runs at a time: a second one stops at once (see one_sync_at_a_time()).

Running it twice in a row copies no applications the second time, because the watermark has
moved. Deleted rows are noticed through the bronze copies of the ids that still exist. If a sync
stops half-way (the page was left while it ran, or an error), the next sync rebuilds staging and
the star schema even when nothing new arrived. Every value sent to Databricks goes through
sql_literal(), which escapes text, so a value can never change the SQL statement.
"""
import datetime as dt
import decimal
import re
import time
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path

from app import db

SQL_DIR = Path(__file__).resolve().parents[1] / "databricks"
BATCH = 500          # rows per INSERT statement
OLDEST = dt.datetime(1900, 1, 1)
UNFINISHED = "_sync_unfinished"    # row in etl_fingerprint from the start of a sync until the star schema is refreshed
SYNC_LOCK = 8417                   # key of the PostgreSQL advisory lock that lets only one sync run at a time
BUSY = "another sync is running; try again in a minute"


@dataclass
class Source:
    table: str               # bronze table in Databricks
    query: str               # SELECT on PostgreSQL
    columns: dict            # column name -> Databricks type
    watermark: str = None    # column for incremental loads; None = copy the whole table


# short names for the Databricks column types used in SOURCES
S, I, TS, NTZ, D = "STRING", "INT", "TIMESTAMP", "TIMESTAMP_NTZ", "DATE"

SOURCES = [
    Source("bronze_ap_company",
           "select * from agency_platform.company",
           {"company_id": I, "company_name": S, "industry": S, "city": S, "country": S, "website": S,
            "company_size": S, "created_at": TS, "account_manager_code": S, "crm_sync_flag": "BOOLEAN"}),
    Source("bronze_ap_candidate",
           "select * from agency_platform.candidate",
           {"candidate_id": I, "first_name": S, "last_name": S, "email": S, "phone": S, "city": S,
            "country": S, "years_experience": I, "education_level": S, "resume_summary": S,
            "endorsement_count": I, "profile_likes": I, "registered_at": TS, "marketing_opt_in": "BOOLEAN",
            "legacy_crm_id": S}),
    Source("bronze_ap_job_posting",
           "select * from agency_platform.job_posting",
           {"job_id": I, "company_id": I, "title": S, "job_category": S, "description": S, "location_city": S,
            "work_mode": S, "employment_type": S, "salary_min": "DECIMAL(10,2)", "salary_max": "DECIMAL(10,2)",
            "currency": S, "posted_date": D, "closing_date": D, "status": S, "internal_budget_code": S,
            "posting_fee": "DECIMAL(8,2)"}),
    Source("bronze_ap_application",
           "select * from agency_platform.application where last_updated > %(wm)s order by last_updated",
           {"application_id": I, "candidate_id": I, "job_id": I, "applied_at": TS, "status": S,
            "source_channel": S, "expected_salary": "DECIMAL(10,2)", "assigned_recruiter": S,
            "last_updated": TS, "recruiter_quota": I, "internal_notes": S},
           watermark="last_updated"),
    Source("bronze_ap_application_ids",          # the ids that still exist (to notice deletions)
           "select application_id from agency_platform.application",
           {"application_id": I}),
    Source("bronze_ap_interview",
           "select * from agency_platform.interview",
           {"interview_id": I, "application_id": I, "interview_round": I, "interview_type": S,
            "scheduled_at": TS, "interviewer": S, "outcome": S, "room_booking_ref": S, "feedback_form_url": S}),
    Source("bronze_pb_referral_source",
           "select * from partner_board.referral_source",
           {"source_code": S, "source_label": S, "source_type": S, "monthly_fee": "DECIMAL(8,2)",
            "contact_email": S}),
    Source("bronze_pb_applicant",
           "select * from partner_board.applicant",
           {"applicant_ref": S, "full_name": S, "email_address": S, "mobile": S, "location": S,
            "experience": S, "cv_text": S, "registered_on": S, "newsletter_flag": S, "referral_code": S}),
    Source("bronze_pb_vacancy",
           "select * from partner_board.vacancy",
           {"vacancy_code": S, "company_name": S, "company_sector": S, "job_title": S, "job_details": S,
            "city": S, "remote_allowed": S, "salary_range": S, "posted_on": D, "closing_on": D,
            "board_fee": "DECIMAL(8,2)", "featured_until": D}),
    Source("bronze_pb_submission",
           """select *, coalesce(stage_updated_on, submitted_on) as change_ts
              from partner_board.submission
              where coalesce(stage_updated_on, submitted_on) > %(wm)s order by change_ts""",
           {"submission_id": I, "applicant_ref": S, "vacancy_code": S, "source_code": S, "submitted_on": NTZ,
            "stage": S, "stage_updated_on": NTZ, "screening_script_id": S, "partner_commission": "DECIMAL(8,2)",
            "change_ts": NTZ},
           watermark="change_ts"),
    Source("bronze_pb_submission_ids",
           "select submission_id from partner_board.submission",
           {"submission_id": I}),
    Source("bronze_vacancy_job_match",           # result of the vector matching (vector/match_vacancies.py)
           "select vacancy_code, job_id, similarity from vector_store.vacancy_job_match",
           {"vacancy_code": S, "job_id": I, "similarity": "DECIMAL(4,3)"}),
]


# ------------------------------------------------------------------------------- helpers
def sql_literal(value, sql_type):
    """One Python value as a Databricks SQL literal of the given type."""
    if value is None:
        return "NULL"
    kind = sql_type.upper()
    if kind in ("INT", "BIGINT"):
        return str(int(value))
    if kind.startswith("DECIMAL"):
        return format(decimal.Decimal(str(value)), "f")
    if kind == "BOOLEAN":
        return "TRUE" if value else "FALSE"
    if kind == "DATE":
        return f"DATE'{value.isoformat()}'"
    if kind == "TIMESTAMP":                      # an instant in time: keep the time-zone offset
        if value.tzinfo is None:
            value = value.replace(tzinfo=dt.timezone.utc)
        return f"TIMESTAMP'{value.isoformat(sep=' ')}'"
    if kind == "TIMESTAMP_NTZ":                  # local time without a time zone (partner board)
        return f"TIMESTAMP_NTZ'{value.replace(tzinfo=None).isoformat(sep=' ')}'"
    text = str(value).replace("\\", "\\\\").replace("'", "\\'")
    return f"'{text}'"


def statements(path):
    """The SQL statements of one file (split at a semicolon that ends a line)."""
    text = Path(path).read_text(encoding="utf-8")
    parts = re.split(r";[ \t]*(?:--[^\n]*)?\n", text + "\n")
    return [p.strip() for p in parts if re.sub(r"--[^\n]*", "", p).strip()]


def target(statement):
    """The table a statement writes: 'INSERT OVERWRITE dim_job ...' -> 'dim_job'."""
    found = re.search(r"\b(?:TABLE|OVERWRITE|INTO)\s+(\w+)", re.sub(r"--[^\n]*", "", statement), re.I)
    return found.group(1) if found else ""


def run_sql_file(cur, path, step=None):
    """Run the statements of one .sql file in order, one by one. step(i, n, table), when given, is
    called before each statement, so the page can show how far the file has got."""
    parts = statements(path)
    for i, statement in enumerate(parts, start=1):
        if step:
            step(i, len(parts), target(statement))
        cur.execute(statement)


def ensure_bronze(cur):
    """Create any missing bronze table: the source's columns plus _loaded_at."""
    for src in SOURCES:
        cols = ", ".join(f"{name} {kind}" for name, kind in src.columns.items())
        cur.execute(f"CREATE TABLE IF NOT EXISTS {src.table} ({cols}, _loaded_at TIMESTAMP)")


def _insert(cur, src, columns, rows, overwrite):
    """Write rows into a bronze table, 500 rows per INSERT. overwrite=True replaces the whole table (small
    tables); otherwise the rows are added."""
    names = list(src.columns)
    position = {name: i for i, name in enumerate(columns)}     # match columns by name, not by order
    now = sql_literal(dt.datetime.now(dt.timezone.utc), "TIMESTAMP")
    if overwrite and not rows:
        cur.execute(f"TRUNCATE TABLE {src.table}")
    for start in range(0, len(rows), BATCH):
        values = ",\n".join(
            "(" + ", ".join(sql_literal(row[position[name]], src.columns[name]) for name in names) + f", {now})"
            for row in rows[start:start + BATCH])
        verb = "INSERT OVERWRITE" if overwrite and start == 0 else "INSERT INTO"
        cur.execute(f"{verb} {src.table} ({', '.join(names)}, _loaded_at) VALUES\n{values}")


def watermark(cur, src):
    """The newest change already copied to bronze (the source's watermark column), or 1900-01-01 when bronze
    is empty."""
    cur.execute(f"SELECT max({src.watermark}) FROM {src.table}")
    value = cur.fetchone()[0]
    if value is None:
        return OLDEST.replace(tzinfo=dt.timezone.utc) if src.columns[src.watermark] == TS else OLDEST
    if src.columns[src.watermark] == TS and value.tzinfo is None:
        value = value.replace(tzinfo=dt.timezone.utc)
    return value


def fingerprint(src):
    """An md5 of all rows of a small source table, computed in PostgreSQL. If it has not changed
    since the last sync, the table is not copied again."""
    _, rows = db.pg_fetch(f"select md5(coalesce(string_agg(t::text, '|' order by t::text), '')) from ({src.query}) t")
    return rows[0][0]


def changed_rows(src, mark):
    """How many rows of an incremental source changed after its watermark: the rows load() will copy."""
    _, rows = db.pg_fetch(f"select count(*) from ({src.query}) t", {"wm": mark})
    return rows[0][0]


def plural(n, word):
    """'1 table', '12 tables'."""
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def load(cur, src, known_fingerprints, print_=None):
    """Copy one source table into bronze. Returns (rows copied, fingerprint or None). print_ is the
    table's fingerprint when it is already known (run_sync() computes them while looking for changes)."""
    if src.watermark:
        columns, rows = db.pg_fetch(src.query, {"wm": watermark(cur, src)})
        _insert(cur, src, columns, rows, overwrite=False)    # append: bronze keeps every version
        return len(rows), None
    print_ = print_ or fingerprint(src)
    if known_fingerprints.get(src.table) == print_:
        return 0, print_                                     # unchanged since the last sync
    columns, rows = db.pg_fetch(src.query)
    _insert(cur, src, columns, rows, overwrite=True)         # small table: replace the copy
    return len(rows), print_


def save_fingerprints(cur, prints):
    """Store the fingerprints of the small tables. This also removes the UNFINISHED row."""
    cur.execute("INSERT OVERWRITE etl_fingerprint VALUES " + ", ".join(
        f"({sql_literal(t, 'STRING')}, {sql_literal(p, 'STRING')})" for t, p in prints.items() if p))


# ------------------------------------------------------------------------------- state and sync
def state():
    """Both systems side by side, for the before/after picture on the dashboard. 'waiting' counts
    the rows the next sync will bring in: new or changed rows, and rows deleted in PostgreSQL."""
    with db.dbx_cursor() as cur:
        cur.execute("""SELECT (SELECT count(*) FROM fact_application),
                              (SELECT count(*) FROM fact_application WHERE source_system = 'agency_platform'),
                              (SELECT count(*) FROM fact_application WHERE source_system = 'partner_board'),
                              (SELECT max(last_updated) FROM bronze_ap_application),
                              (SELECT max(change_ts) FROM bronze_pb_submission),
                              (SELECT count(*) FROM etl_fingerprint WHERE table_name = '""" + UNFINISHED + "')")
        facts, agency, partner, app_wm, sub_wm, unfinished = cur.fetchone()
        cur.execute("SELECT application_id FROM bronze_ap_application_ids")
        copied_applications = {int(r[0]) for r in cur.fetchall()}
        cur.execute("SELECT submission_id FROM bronze_pb_submission_ids")
        copied_submissions = {int(r[0]) for r in cur.fetchall()}
    # no watermark yet, or one without a time zone: treat it as UTC
    app_wm = (app_wm or OLDEST).replace(tzinfo=dt.timezone.utc) if (app_wm is None or app_wm.tzinfo is None) else app_wm
    pg = db.pg_query("""
        select (select count(*) from agency_platform.application) as applications,
               (select count(*) from partner_board.submission) as submissions,
               (select count(*) from agency_platform.application where last_updated > %s) as new_applications,
               (select count(*) from partner_board.submission
                 where coalesce(stage_updated_on, submitted_on) > %s) as new_submissions""",
                     (app_wm, sub_wm or OLDEST)).iloc[0]
    application_ids = {int(i) for i in db.pg_query("select application_id from agency_platform.application").application_id}
    submission_ids = {int(i) for i in db.pg_query("select submission_id from partner_board.submission").submission_id}
    result = {"pg_applications": int(pg.applications), "pg_submissions": int(pg.submissions),
              "pending_applications": int(pg.new_applications), "pending_submissions": int(pg.new_submissions),
              "deleted_applications": len(copied_applications - application_ids),
              "deleted_submissions": len(copied_submissions - submission_ids),
              "fact_rows": int(facts), "fact_agency": int(agency), "fact_partner": int(partner),
              "watermark_applications": app_wm, "watermark_submissions": sub_wm, "unfinished": unfinished > 0}
    result["waiting"] = (result["pending_applications"] + result["pending_submissions"]
                         + result["deleted_applications"] + result["deleted_submissions"])
    return result


def _write_log(row):
    """Write the audit row of a sync into etl.sync_log (PostgreSQL). Returns False instead of raising, so a
    logging problem never hides the result of the sync."""
    try:
        with db.pg_tx() as conn:
            conn.execute("""insert into etl.sync_log (seconds, rows_extracted, fact_rows_before, fact_rows_after,
                                                      status, message) values (%s, %s, %s, %s, %s, %s)""", row)
        return True
    except Exception:
        return False


class _NothingToDo(Exception):
    """Raised inside run_sync() when there is nothing new to load."""


class _Busy(Exception):
    """Raised by one_sync_at_a_time() while another sync runs."""


@contextmanager
def one_sync_at_a_time():
    """Lets only one sync write to the warehouse at a time. Every sync uses the same PostgreSQL
    database (the app online, the app on a laptop, the tests), so a sync holds a PostgreSQL advisory
    lock while it runs, and a second sync raises _Busy at once instead of waiting. The lock belongs
    to a transaction on a connection of its own, so it is freed when that transaction ends, also
    when the app crashes."""
    conn = db.pg_connect()
    try:
        conn.execute("begin")
        if not conn.execute("select pg_try_advisory_xact_lock(%s)", (SYNC_LOCK,)).fetchone()[0]:
            raise _Busy
        yield
    finally:
        with suppress(Exception):          # a lost connection has already ended the transaction
            conn.execute("rollback")       # ending the transaction frees the lock at once
        conn.close()


def run_sync(log=print, setup=False, progress=None):
    """Run the whole ETL once. `log` gets one line per step (the steps are also returned).
    setup=True also creates the star-schema tables (first run only).
    progress(stage, state, detail), when given, follows the five stages the Warehouse page draws
    (app/pipeline.py): 1 changes, 2 bronze, 3 silver (staging), 4 gold (star schema), 5 check
    (audit row); state is 'running', 'done', 'skipped' or 'failed'.
    While another sync runs, nothing is changed and the status is 'busy'."""
    started = time.perf_counter()
    steps = []
    stage = 1

    def say(message):
        """Keep the step for the result and show it at once."""
        steps.append(message)
        log(message)

    def report(number, state, detail=""):
        """Tell the page which stage is running or has finished."""
        nonlocal stage
        stage = number
        if progress:
            progress(number, state, detail)

    def writing(number):
        """The step() for run_sql_file(): stage `number` shows the table it is writing."""
        return lambda i, n, table: report(number, "running", f"{table} ({i} of {n})")

    status, message, copied, before, after, refreshed = "ok", "", {}, None, None, False
    try:
        report(1, "running", "connecting to PostgreSQL and Databricks")
        with one_sync_at_a_time(), db.dbx_cursor() as cur:        # raises _Busy while another sync runs
            if setup:
                run_sql_file(cur, SQL_DIR / "01_create_star_schema.sql")
            ensure_bronze(cur)
            cur.execute("CREATE TABLE IF NOT EXISTS etl_fingerprint (table_name STRING, fingerprint STRING)")
            cur.execute("SELECT table_name, fingerprint FROM etl_fingerprint")
            known = dict(cur.fetchall())
            unfinished = known.pop(UNFINISHED, None) is not None     # the last sync stopped half-way
            if not unfinished:                                       # removed again once the star schema is refreshed
                cur.execute(f"INSERT INTO etl_fingerprint VALUES ({sql_literal(UNFINISHED, 'STRING')}, 'yes')")
            cur.execute("SELECT count(*) FROM fact_application")
            before = cur.fetchone()[0]
            report(1, "running", "reading the watermarks")
            marks = {s.table: watermark(cur, s) for s in SOURCES if s.watermark}
            say("1. Watermarks: applications changed after "
                f"{marks['bronze_ap_application']:%Y-%m-%d %H:%M} UTC and submissions changed after "
                f"{marks['bronze_pb_submission']:%Y-%m-%d %H:%M} are new.")
            # what changed: rows after the watermarks, and small tables whose fingerprint is new
            report(1, "running", "comparing the tables")
            new_rows = sum(changed_rows(s, marks[s.table]) for s in SOURCES if s.watermark)
            prints = {s.table: fingerprint(s) for s in SOURCES if not s.watermark}
            new_tables = sum(known.get(t) != p for t, p in prints.items())
            found = [plural(n, word) for n, word in ((new_rows, "row"), (new_tables, "table")) if n]
            report(1, "done", (", ".join(found) + " changed" if found else "no changes")
                   + ("; last sync unfinished" if unfinished else ""))
            skipped = 0
            for i, src in enumerate(SOURCES, start=1):
                report(2, "running", f"{src.table} ({i} of {len(SOURCES)})")
                copied[src.table], prints[src.table] = load(cur, src, known, prints.get(src.table))
                skipped += 1 if prints[src.table] and copied[src.table] == 0 else 0
            small = sum(n for t, n in copied.items() if t not in ("bronze_ap_application", "bronze_pb_submission"))
            say(f"2. Extract and load: {copied['bronze_ap_application']} new or changed application(s) and "
                f"{copied['bronze_pb_submission']} submission(s) appended to bronze; {small} rows of changed "
                f"small tables copied in full, {skipped} unchanged table(s) skipped."
                + (" The last sync stopped before it finished, so staging and the star schema are rebuilt now."
                   if unfinished else ""))
            appended = copied["bronze_ap_application"] + copied["bronze_pb_submission"]
            loaded = [f"+{plural(appended, 'row')}"] * bool(appended)
            loaded += [f"{plural(new_tables, 'table')} copied"] * bool(new_tables)
            report(2, "done", ", ".join(loaded) or "nothing new")
            if sum(copied.values()) == 0 and not (setup or unfinished):
                save_fingerprints(cur, prints)                       # also removes the UNFINISHED row
                after = before
                say("3. Nothing has changed since the last sync, so staging and the star schema are already up to date.")
                report(3, "skipped", "already up to date")
                report(4, "skipped", "already up to date")
                raise _NothingToDo
            run_sql_file(cur, SQL_DIR / "02_staging.sql", step=writing(3))
            cur.execute("SELECT step, rows_before, rows_after FROM etl_quality WHERE step <= 4 ORDER BY step")
            q = {step: (b, a) for step, b, a in cur.fetchall()}
            say(f"3. Transform: staging rebuilt. People {q[1][0]} -> {q[1][1]}, jobs {q[2][0]} -> {q[2][1]}, "
                f"applications {q[3][0]} -> {q[4][1]} after removing duplicates.")
            report(3, "done", f"{q[3][0]:,} → {q[4][1]:,} applications")
            run_sql_file(cur, SQL_DIR / "03_refresh_star_schema.sql", step=writing(4))
            save_fingerprints(cur, prints)                           # finished: removes the UNFINISHED row
            cur.execute("SELECT count(*) FROM fact_application")
            after = cur.fetchone()[0]
            refreshed = True
            report(4, "done", f"{before:,} → {after:,} fact rows")
    except _Busy:
        say(f"Busy: {BUSY}.")
        return {"status": "busy", "message": BUSY, "seconds": round(time.perf_counter() - started, 1),
                "copied": {}, "fact_before": None, "fact_after": None, "steps": steps}
    except _NothingToDo:
        message = "nothing to do"
    except Exception as exc:
        status, message = "failed", (str(exc).splitlines() or [type(exc).__name__])[0][:300]
        say(f"FAILED: {message}")
        report(stage, "failed", message)
    seconds = round(time.perf_counter() - started, 1)
    logged = _write_log((seconds, sum(copied.values()), before, after, status, message))   # before the last messages
    report(5, "done" if logged else "failed", "audit row saved" if logged else "audit row not saved")
    if refreshed:
        say(f"4. Load: star schema refreshed. fact_application has {after} rows (before: {before}).")
    say(f"5. Verify: finished in {seconds} s" + ("; audit row written to etl.sync_log." if logged else
                                                  "; the audit row could not be written."))
    return {"status": status, "message": message, "seconds": seconds, "copied": copied,
            "fact_before": before, "fact_after": after, "steps": steps}
