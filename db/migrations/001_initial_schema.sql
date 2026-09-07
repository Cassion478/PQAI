-- 001_initial_schema.sql
-- Core normalized PostgreSQL relational schema

CREATE EXTENSION IF NOT EXISTS vector;

-- 1. PAPERS
CREATE TABLE IF NOT EXISTS papers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    arxiv_id VARCHAR UNIQUE,
    title TEXT NOT NULL,
    abstract TEXT NOT NULL,
    published_date DATE,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- 2. AUTHORS
-- Without external author IDs, we use 'name' as a unique constraint to avoid
-- trivial duplication. True disambiguation requires future external identifiers.
CREATE TABLE IF NOT EXISTS authors (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR UNIQUE NOT NULL,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- 3. PAPER_AUTHORS
CREATE TABLE IF NOT EXISTS paper_authors (
    paper_id UUID NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    author_id UUID NOT NULL REFERENCES authors(id) ON DELETE RESTRICT,
    author_order INTEGER,
    PRIMARY KEY (paper_id, author_id)
);

-- 4. CATEGORIES
CREATE TABLE IF NOT EXISTS categories (
    id VARCHAR PRIMARY KEY, -- e.g., 'cs.AI'
    description TEXT
);

-- 5. PAPER_CATEGORIES
CREATE TABLE IF NOT EXISTS paper_categories (
    paper_id UUID NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    category_id VARCHAR NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    is_primary BOOLEAN DEFAULT false,
    PRIMARY KEY (paper_id, category_id)
);

-- 6. CHUNKS
CREATE TABLE IF NOT EXISTS chunks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    paper_id UUID NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL CHECK (chunk_index >= 0),
    content TEXT NOT NULL,
    token_count INTEGER,
    chunking_strategy VARCHAR NOT NULL,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (paper_id, chunk_index, chunking_strategy)
);

-- 7. CHUNK_EMBEDDINGS
-- HNSW index is explicitly deferred to later phases.
CREATE TABLE IF NOT EXISTS chunk_embeddings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    chunk_id UUID NOT NULL REFERENCES chunks(id) ON DELETE CASCADE,
    embedding_model VARCHAR NOT NULL,
    model_version VARCHAR NOT NULL,
    dimensions INTEGER NOT NULL CHECK (dimensions > 0),
    embedding VECTOR NOT NULL,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (chunk_id, embedding_model, model_version),
    CHECK (vector_dims(embedding) = dimensions)
);

-- 8. DATASETS
CREATE TABLE IF NOT EXISTS datasets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR NOT NULL,
    version VARCHAR NOT NULL,
    description TEXT,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (name, version)
);

-- 9. DATASET_PAPERS
-- Represents explicit dataset corpus scopes.
CREATE TABLE IF NOT EXISTS dataset_papers (
    dataset_id UUID NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    paper_id UUID NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    PRIMARY KEY (dataset_id, paper_id)
);

-- 10. EXPERIMENTS
CREATE TABLE IF NOT EXISTS experiments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id UUID NOT NULL REFERENCES datasets(id) ON DELETE RESTRICT,
    name VARCHAR NOT NULL,
    configuration JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- 11. QUERY_LOGS
-- Operational logging only. Not for evaluation results.
CREATE TABLE IF NOT EXISTS query_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    experiment_id UUID REFERENCES experiments(id) ON DELETE CASCADE,
    query_text TEXT NOT NULL,
    timestamp TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    route VARCHAR,
    latency_ms INTEGER,
    status VARCHAR,
    execution_metadata JSONB DEFAULT '{}'::jsonb
);

-- Basic Relational Indexes (Foreign Key Support)
CREATE INDEX idx_paper_authors_author_id ON paper_authors(author_id);
CREATE INDEX idx_paper_categories_category_id ON paper_categories(category_id);
CREATE INDEX idx_chunks_paper_id ON chunks(paper_id);
CREATE INDEX idx_chunk_embeddings_chunk_id ON chunk_embeddings(chunk_id);
CREATE INDEX idx_dataset_papers_paper_id ON dataset_papers(paper_id);
CREATE INDEX idx_experiments_dataset_id ON experiments(dataset_id);
CREATE INDEX idx_query_logs_experiment_id ON query_logs(experiment_id);
