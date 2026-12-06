# Job Portal: Multi-Database Integration

IT8417 Advanced Cloud Databases, Group 3, Bahrain Polytechnic (Semester 1, 2026-2027).

Candidates apply to jobs, recruiters screen them, and jobs are searched by skill. Two job platforms
(a recruitment agency and a partner job board) keep their own databases. This project joins them
using four database roles and shows everything in one live Streamlit dashboard.

## The four databases

| Role | Platform | What is in it |
|---|---|---|
| Operational | Supabase PostgreSQL | schemas `agency_platform` (5 tables) and `partner_board` (4 tables) |
| Analytical | Databricks SQL warehouse | star schema: `fact_application` with 4 dimensions |
| Documents | MongoDB Atlas | `candidate_profiles` (with endorsements and likes) and `recruiter_notes` |
| Vector | PostgreSQL + pgvector | schema `vector_store`: job, vacancy and resume embeddings |

## Dashboard pages

| Page | What you can do |
|---|---|
| Home | see one headline number per database, the four roles and whether each platform is connected |
| Operational | browse and compare both PostgreSQL schemas, add, change and delete an application, add and delete a partner-board submission |
| Warehouse | run **Sync now** (it brings in new, changed and deleted rows), see the charts, filter by source, drill down by job category |
| Candidate Profiles | like a profile, add and remove endorsements and recruiter notes, see the best candidates for a job |
| Job Search | search the jobs of both platforms by meaning, then see one job from all four databases |

## Tutor access

Every platform uses one group account: **it8417.group3.jobportal@gmail.com**.
The password is in the separate access file handed in with the project. It is not stored here.

| Platform | How to log in | Where to look |
|---|---|---|
| GitHub | Sign in with Google | this repository |
| Supabase | Continue with GitHub | project `it8417-job-portal` > Table Editor > schema `agency_platform` or `partner_board` |
| Databricks | Continue with Google | https://dbc-57e459ca-6fc4.cloud.databricks.com > Catalog > `workspace.jobportal` |
| MongoDB Atlas | Continue with Google | cluster `jobportal-cluster` > Browse Collections > database `jobportal` |
| Dashboard | no login needed | link added after deployment |

## Run it on your computer

You need Python 3.12. In the project folder:

```
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

1. Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and fill in the values.
   This file holds the passwords, so it is never committed.
2. Check the connections: `python tools\check_connections.py`
3. Start the dashboard: `streamlit run Home.py` (it opens http://localhost:8501)

On macOS or Linux use `python3 -m venv .venv` and `source .venv/bin/activate`.

## Rebuild the PostgreSQL data

This deletes both schemas and creates them again with the sample data. Run it in this order:

```
python tools\run_sql.py sql\01_create_agency_platform.sql sql\02_create_partner_board.sql
python tools\run_sql.py sql\03_seed_agency_platform.sql sql\04_seed_partner_board.sql
python tools\run_sql.py sql\05_views_and_queries.sql
```

The two seed files are made by `python sql\generate_seed_data.py` and are the same on every run.
`sql\06_crud_examples.sql` shows create, read, update and delete; it undoes its changes at the end.

## Build the job vectors

```
python tools\run_sql.py vector\01_create_vector_store.sql
python vector\embed_jobs.py
```

The first run downloads the embedding model (about 90 MB). `vector\02_similarity_search.sql`
finds the jobs closest to one job, joined back to the job and company tables.

## Build the warehouse

```
python vector\match_vacancies.py
python tools\run_sql.py databricks\00_create_audit_log.sql
python databricks\run_etl.py --setup
```

`match_vacancies.py` finds the partner vacancies that are the same job as an agency posting.
`run_etl.py --setup` creates the star schema and loads everything. After that,
`python databricks\run_etl.py` or the **Sync now** button on the Warehouse page copies only new,
changed and deleted rows. `databricks\04_analytical_queries.sql` has the analytical queries for
the Databricks SQL Editor.

## Build the MongoDB part

```
python mongodb\01_import_candidates.py
python mongodb\02_extend_profiles.py
python mongodb\03_create_indexes.py
python mongodb\05_sync_back.py
python vector\embed_candidates.py
```

`mongodb\04_crud_and_aggregation.js` has the CRUD and aggregation examples for mongosh or the
Atlas shell (run `use jobportal` first). It removes what it adds, so the data stays the same.

## Tests

```
python -m pytest
```

Tests that need a database are skipped when `.streamlit/secrets.toml` is missing.

## Project layout

```
Home.py        dashboard start page
app_pages/     one file per dashboard page (Home.py builds the side menu)
app/           database connections and queries used by the pages
sql/           PostgreSQL scripts: schemas, sample data, views, CRUD
vector/        pgvector scripts: embeddings, similarity search, vacancy matching
databricks/    warehouse scripts: staging, star schema, analytical queries, ETL runner
mongodb/       MongoDB scripts: import, extend, indexes, CRUD and aggregation, sync back
tools/         connection check and SQL runner
tests/         automated tests
```

## Team

| Member | Main part |
|---|---|
| Sayed Fadhul Hashem | PostgreSQL schemas and data, job embeddings, Home, Operational and Job Search pages |
| Mohamed Alradhi | Databricks warehouse, ETL and Sync now, vacancy matching, Warehouse page |
| Ali Haji | MongoDB profiles and sync back, candidate embeddings, Candidate Profiles page |
