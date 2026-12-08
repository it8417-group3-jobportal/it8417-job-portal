"""
Connections to the three cloud platforms behind the job portal.

    Supabase PostgreSQL (+ pgvector)   psycopg                    pg_query()   pg_tx()
    Databricks SQL warehouse           databricks-sql-connector   dbx_query()  dbx_cursor()
    MongoDB Atlas                      pymongo                    mongo_db()

Every function reads its connection details from ONE place, get_settings(), which looks at
    1. Streamlit secrets      (.streamlit/secrets.toml, or the Streamlit Cloud "Secrets" box)
    2. the same file read directly (for command-line scripts and tests)
    3. environment variables  (SUPABASE_*, DATABRICKS_*, MONGODB_*)
so the dashboard, the scripts and the tests all use the same settings.

Values are always sent as query parameters (%s for PostgreSQL, :name for Databricks),
never pasted into the SQL text.
"""
import os
import re
import time
import tomllib
from contextlib import contextmanager
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SECRETS_FILE = ROOT / ".streamlit" / "secrets.toml"

ENV_NAMES = {
    "supabase": {"host": "SUPABASE_HOST", "port": "SUPABASE_PORT", "database": "SUPABASE_DATABASE",
                 "user": "SUPABASE_USER", "password": "SUPABASE_PASSWORD"},
    "databricks": {"server_hostname": "DATABRICKS_SERVER_HOSTNAME", "http_path": "DATABRICKS_HTTP_PATH",
                   "access_token": "DATABRICKS_TOKEN", "catalog": "DATABRICKS_CATALOG",
                   "schema": "DATABRICKS_SCHEMA"},
    "mongodb": {"uri": "MONGODB_URI", "database": "MONGODB_DATABASE"},
}
REQUIRED = {
    "supabase": ["host", "user", "password"],
    "databricks": ["server_hostname", "http_path", "access_token"],
    "mongodb": ["uri"],
}
# example values left from secrets.toml.example, such as <password> or xxxx
PLACEHOLDER = re.compile(r"<[^>]*>|xxxx|\[YOUR", re.I)


# --------------------------------------------------------------------------- settings
def _from_streamlit(section):
    """The section from Streamlit's secrets (the local secrets.toml or the Streamlit Cloud Secrets box)."""
    try:
        import streamlit as st
        if section in st.secrets:
            return dict(st.secrets[section])
    except Exception:          # no secrets file, or not running inside Streamlit
        pass
    return {}


def _from_file(section):
    """The section read straight from .streamlit/secrets.toml, for scripts and tests that run without
    Streamlit."""
    if SECRETS_FILE.exists():
        return dict(tomllib.loads(SECRETS_FILE.read_text(encoding="utf-8")).get(section, {}))
    return {}


def get_settings(section):
    """Connection details for 'supabase', 'databricks' or 'mongodb' as a dict."""
    settings = _from_streamlit(section) or _from_file(section)
    for key, env in ENV_NAMES[section].items():
        if key not in settings and env in os.environ:
            settings[key] = os.environ[env]
    return settings


def settings_problems(section):
    """List what is missing for one platform (an empty list means the settings look usable)."""
    settings = get_settings(section)
    problems = []
    for key in REQUIRED[section]:
        value = str(settings.get(key, "")).strip()
        if not value:
            problems.append(f"'{key}' is missing")
        elif PLACEHOLDER.search(value):
            problems.append(f"'{key}' still holds the example text")
    return problems


# --------------------------------------------------------------------------- PostgreSQL
def pg_connect():
    """Open a connection to Supabase (session pooler). autocommit: every statement is saved at once."""
    import psycopg
    s = get_settings("supabase")
    conn = psycopg.connect(host=s["host"], port=int(s.get("port", 5432)), dbname=s.get("database", "postgres"),
                           user=s["user"], password=s["password"], sslmode="require", connect_timeout=10,
                           autocommit=True, prepare_threshold=None)
    try:
        from pgvector.psycopg import register_vector
        register_vector(conn)          # lets Python send and receive the vector type
    except Exception:                  # pgvector not enabled yet: plain SQL still works
        pass
    return conn


_pg_reader = None


def _reader():
    """One connection that stays open and is reused for SELECTs. Opening a new encrypted
    connection to the pooler takes 1-3 seconds, so reusing one keeps the dashboard fast."""
    global _pg_reader
    if _pg_reader is None or _pg_reader.closed or _pg_reader.broken:
        _pg_reader = pg_connect()
    return _pg_reader


def pg_query(sql, params=None):
    """Run one SELECT on PostgreSQL and return the rows as a pandas DataFrame."""
    global _pg_reader
    import psycopg
    for attempt in (1, 2):
        try:
            cur = _reader().execute(sql, params)
            columns = [c.name for c in cur.description]
            return pd.DataFrame(cur.fetchall(), columns=columns)
        except (psycopg.OperationalError, psycopg.InterfaceError):
            _pg_reader = None              # the connection was dropped (e.g. idle too long): reconnect once
            if attempt == 2:
                raise


def pg_fetch(sql, params=None):
    """Run one SELECT and return (column names, list of row tuples) with the original Python types
    (the ETL needs exact values: decimals, dates and timestamps, not pandas conversions)."""
    global _pg_reader
    import psycopg
    for attempt in (1, 2):
        try:
            cur = _reader().execute(sql, params)
            return [c.name for c in cur.description], cur.fetchall()
        except (psycopg.OperationalError, psycopg.InterfaceError):
            _pg_reader = None              # the connection was dropped (e.g. idle too long): reconnect once
            if attempt == 2:
                raise


@contextmanager
def pg_tx():
    """One PostgreSQL TRANSACTION: everything inside the 'with' block is saved together,
    or undone together if an error happens.     with pg_tx() as conn: conn.execute(...)"""
    conn = pg_connect()
    try:
        with conn.transaction():
            yield conn
    finally:
        conn.close()


# --------------------------------------------------------------------------- Databricks
@contextmanager
def dbx_cursor():
    """One Databricks SQL session (connect once, run several statements)."""
    from databricks import sql
    s = get_settings("databricks")
    options = dict(server_hostname=s["server_hostname"], http_path=s["http_path"], access_token=s["access_token"])
    if s.get("catalog"):
        options["catalog"] = s["catalog"]
    if s.get("schema"):
        options["schema"] = s["schema"]
    with sql.connect(**options) as conn:
        with conn.cursor() as cur:
            yield cur


def dbx_query(sql, params=None):
    """Run one SELECT on the SQL warehouse; params is a dict for :name markers."""
    with dbx_cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()
        columns = [c[0] for c in cur.description]
        return pd.DataFrame([tuple(r) for r in rows], columns=columns)


# --------------------------------------------------------------------------- MongoDB
_mongo_client = None


def mongo_db():
    """The MongoDB database (one client is reused, as pymongo recommends)."""
    global _mongo_client
    import pymongo
    s = get_settings("mongodb")
    if _mongo_client is None:
        _mongo_client = pymongo.MongoClient(s["uri"], serverSelectionTimeoutMS=8000)
    return _mongo_client[s.get("database", "jobportal")]


# --------------------------------------------------------------------------- health checks
def check_supabase():
    """The PostgreSQL version and whether pgvector is enabled."""
    row = pg_query("select version() as v, (select extversion from pg_extension where extname = 'vector') as pgvector")
    version = row["v"][0].split(",")[0]
    vector = row["pgvector"][0]
    return f"{version}; pgvector {vector}" if vector else f"{version}; pgvector NOT enabled"


def check_databricks():
    """The catalog and schema that the warehouse connection uses."""
    row = dbx_query("select current_catalog() as cat, current_schema() as sch")
    return f"catalog {row['cat'][0]}, schema {row['sch'][0]}"


def check_mongodb():
    """Ping the cluster and count the collections of the database."""
    db = mongo_db()
    db.command("ping")
    return f"database {db.name}; {len(db.list_collection_names())} collection(s)"


CHECKS = {"supabase": check_supabase, "databricks": check_databricks, "mongodb": check_mongodb}

# (pattern in the error text, plain-language hint) for the most common connection problems
HINTS = [
    (r"Tenant or user not found|password authentication failed",
     "Supabase: wrong user or password. With the session pooler the user is postgres.<project-ref>."),
    (r"could not translate host|getaddrinfo|Network is unreachable",
     "Supabase: use the Session pooler host (...pooler.supabase.com), not db.<ref>.supabase.co."),
    (r"timeout|timed out|ServerSelectionTimeout",
     "No answer: check Network Access in Atlas, or that the Supabase project is not paused."),
    (r"bad auth|Authentication failed",
     "MongoDB Atlas: wrong database-user name or password (this is not the Atlas website login)."),
    (r"Invalid access token|401|403|Unauthorized",
     "Databricks: the access token is wrong, expired or revoked."),
    (r"does not exist|TABLE_OR_VIEW_NOT_FOUND|UndefinedTable",
     "A table is missing: run the set-up scripts listed in the README first."),
]


def hint_for(error):
    """A short, plain-language hint for the most common connection errors."""
    for pattern, text in HINTS:
        if re.search(pattern, str(error), re.I):
            return text
    return ""


def check(name):
    """Run one health check. Returns (ok, message, milliseconds); never raises."""
    problems = settings_problems(name)
    if problems:
        return False, "not configured: " + "; ".join(problems), 0.0
    started = time.perf_counter()
    try:
        message = CHECKS[name]()
        return True, message, (time.perf_counter() - started) * 1000
    except Exception as exc:
        text = str(exc).splitlines()[0][:200] if str(exc) else type(exc).__name__
        hint = hint_for(exc)
        return False, f"{text}" + (f"  (hint: {hint})" if hint else ""), (time.perf_counter() - started) * 1000
