# Job Portal: Multi-Database Integration

IT8417 Advanced Cloud Databases, Group 3, Bahrain Polytechnic (Semester 1, 2026-2027).

**Live dashboard:** https://it8417-group3-jobs.streamlit.app (no login needed)

![Home page of the dashboard](docs/images/home.png)

## What this project does

Two job platforms keep their own data: a recruitment agency and a partner job board.
Candidates apply to jobs, recruiters screen them, and people search for jobs by skill.
We connect the two platforms with four database roles and show everything in one live
Streamlit dashboard. A change made on one page shows up in the other databases.

## The four databases

| Role | Platform | What is in it |
|---|---|---|
| Operational | Supabase PostgreSQL | schemas `agency_platform` (5 tables) and `partner_board` (4 tables) |
| Analytical | Databricks SQL warehouse | star schema: `fact_application` with 4 dimensions |
| Documents | MongoDB Atlas | `candidate_profiles` (with endorsements and likes) and `recruiter_notes` |
| Vector | PostgreSQL + pgvector | schema `vector_store`: job, vacancy and resume embeddings |

## How the data flows

![The seven data flows between the four databases and the dashboard](docs/images/flows.png)

1. Sync now copies new, changed and deleted rows from both PostgreSQL schemas into the Databricks star schema.
2. Candidates are copied into MongoDB with their PostgreSQL ids.
3. MongoDB adds endorsements and likes that exist only there.
4. The endorsement and like totals are written back to PostgreSQL.
5. Job and vacancy texts (PostgreSQL) and resume summaries (MongoDB) become vectors in pgvector.
6. A search finds the closest vectors and joins them back to the job and company tables.
7. The dashboard reads all four databases.

## Dashboard pages

| Page | What you can do |
|---|---|
| Home | see one headline number per database, the four roles and whether each platform is connected |
| Operational | browse and compare both PostgreSQL schemas, add, change and delete an application, add and delete a partner-board submission |
| Warehouse | run **Sync now** (it brings in new, changed and deleted rows), see the charts, filter by source, drill down by job category |
| Candidate Profiles | like a profile, add and remove endorsements and recruiter notes, see the best candidates for a job |
| Job Search | search the jobs of both platforms by meaning, then see one job from all four databases |

<table>
<tr>
<td width="50%" valign="top"><img src="docs/images/operational.png" alt="Operational page comparing both schemas"><br>Operational: both schemas side by side</td>
<td width="50%" valign="top"><img src="docs/images/profiles.png" alt="Candidate Profiles page with likes and an endorsement"><br>Candidate Profiles: likes and endorsements from MongoDB</td>
</tr>
<tr>
<td width="50%" valign="top"><img src="docs/images/warehouse.png" alt="Warehouse page with two charts"><br>Warehouse: charts from the star schema</td>
<td width="50%" valign="top"><img src="docs/images/job_search.png" alt="Job Search page with results ranked by similarity"><br>Job Search: jobs ranked by meaning</td>
</tr>
</table>

## Tutor access

Every platform uses one group account: **it8417.group3.jobportal@gmail.com**.
The password is in the separate access file handed in with the project. It is not stored here.

| Platform | How to log in | Where to look |
|---|---|---|
| Dashboard | no login needed | https://it8417-group3-jobs.streamlit.app |
| GitHub | Sign in with Google | this repository |
| Supabase | Continue with GitHub | project `it8417-job-portal` > Table Editor > schema `agency_platform` or `partner_board` |
| Databricks | Continue with Google | https://dbc-57e459ca-6fc4.cloud.databricks.com > Catalog > `workspace.jobportal` |
| MongoDB Atlas | Continue with Google | cluster `jobportal-cluster` > Browse Collections > database `jobportal` |
| Streamlit Community Cloud | Continue with GitHub | https://share.streamlit.io > app `it8417-group3-jobs` (settings and logs) |

## The online dashboard

The dashboard runs on Streamlit Community Cloud from the `main` branch of this repository
(main file `Home.py`, Python 3.12). Its connection details are kept in the app's Secrets
settings, not in the repository. Every push to `main` updates the online app.

If nobody has opened the dashboard for a while, it goes to sleep. Click
**Yes, get this app back up!** and wait about a minute.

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

## Rebuild the data

The databases already hold the sample data. Run these steps only to build everything again
from the start, in this order.

<details>
<summary>1. PostgreSQL schemas and sample data</summary>

This deletes both schemas and creates them again with the sample data:

```
python tools\run_sql.py sql\01_create_agency_platform.sql sql\02_create_partner_board.sql
python tools\run_sql.py sql\03_seed_agency_platform.sql sql\04_seed_partner_board.sql
python tools\run_sql.py sql\05_views_and_queries.sql
```

The two seed files are made by `python sql\generate_seed_data.py` and are the same on every run.
`sql\06_crud_examples.sql` shows create, read, update and delete; it undoes its changes at the end.

</details>

<details>
<summary>2. Job vectors in pgvector</summary>

```
python tools\run_sql.py vector\01_create_vector_store.sql
python vector\embed_jobs.py
```

The first run downloads the embedding model (about 90 MB). `vector\02_similarity_search.sql`
finds the jobs closest to one job, joined back to the job and company tables.

</details>

<details>
<summary>3. Databricks warehouse</summary>

```
python vector\match_vacancies.py
python tools\run_sql.py databricks\00_create_audit_log.sql
python databricks\run_etl.py --setup
```

`match_vacancies.py` finds the partner vacancies that are the same job as an agency posting.
`run_etl.py --setup` creates the star schema and loads everything. After that,
`python databricks\run_etl.py` or the **Sync now** button on the Warehouse page copies only new,
changed and deleted rows. Only one sync runs at a time: a second one stops at once and says so.
`databricks\04_analytical_queries.sql` has the analytical queries for the Databricks SQL Editor.

</details>

<details>
<summary>4. MongoDB profiles and resume vectors</summary>

```
python mongodb\01_import_candidates.py
python mongodb\02_extend_profiles.py
python mongodb\03_create_indexes.py
python mongodb\05_sync_back.py
python vector\embed_candidates.py
```

`mongodb\04_crud_and_aggregation.js` has the CRUD and aggregation examples for mongosh or the
Atlas shell (run `use jobportal` first). It removes what it adds, so the data stays the same.

</details>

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
docs/images/   the screenshots in this README
```

## Team

| Member | Main part |
|---|---|
| Sayed Fadhul Hashem | PostgreSQL schemas and data, job embeddings, Home, Operational and Job Search pages |
| Mohamed Alradhi | Databricks warehouse, ETL and Sync now, vacancy matching, Warehouse page |
| Ali Haji | MongoDB profiles and sync back, candidate embeddings, Candidate Profiles page |
