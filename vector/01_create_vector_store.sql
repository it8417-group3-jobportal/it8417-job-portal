-- =====================================================================================
-- IT8417 Job Portal - vector role (pgvector): schema vector_store
-- Embeddings live next to the relational data, so one query can rank by meaning AND
-- join back to the operational tables. Vectors have 384 numbers (all-MiniLM-L6-v2).
-- Safe to re-run (the embedding scripts fill the tables again).
-- =====================================================================================

create extension if not exists vector with schema extensions;
create schema if not exists vector_store;

-- One vector per agency job description (filled by vector/embed_jobs.py) -------------
create table if not exists vector_store.job_embeddings (
    job_id       integer      primary key
                 references agency_platform.job_posting (job_id) on delete cascade,
    description  text         not null,          -- the text that was embedded (title + description)
    embedding    extensions.vector(384) not null,
    embedded_at  timestamptz  not null default now()
);

-- HNSW index for fast nearest-neighbour search with cosine distance (<=>)
create index if not exists ix_job_embeddings_hnsw
    on vector_store.job_embeddings using hnsw (embedding extensions.vector_cosine_ops);

comment on schema vector_store is 'Job portal vector role: embeddings for semantic search and matching.';
