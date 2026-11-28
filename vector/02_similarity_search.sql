-- =====================================================================================
-- IT8417 Job Portal - similarity search with pgvector, joined back to the relational data
-- (flow 6). In the dashboard the query vector comes from the text the user types; here we
-- use the vector of an existing job, so the query can run in any SQL editor.
-- <=> is cosine distance: 0 = same meaning, 1 = unrelated. similarity = 1 - distance.
-- =====================================================================================

-- Jobs most similar to job 44, with company and application numbers from the operational schema
with query as (
    select embedding from vector_store.job_embeddings where job_id = 44
)
select j.job_id,
       j.title,
       c.company_name,
       j.work_mode,
       j.location_city,
       round((1 - (e.embedding <=> q.embedding))::numeric, 3) as similarity,
       (select count(*) from agency_platform.application a where a.job_id = j.job_id) as applications
from vector_store.job_embeddings e
cross join query q
join agency_platform.job_posting j on j.job_id = e.job_id
join agency_platform.company c on c.company_id = j.company_id
where e.job_id <> 44
order by e.embedding <=> q.embedding
limit 5;

-- How the HNSW index is used (look for "Index Scan using ix_job_embeddings_hnsw")
explain
select job_id
from vector_store.job_embeddings
order by embedding <=> (select embedding from vector_store.job_embeddings where job_id = 44)
limit 5;
