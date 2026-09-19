-- 003_personal_collections.sql
-- Extension E1: Personal Document Intelligence Schema

-- 1. USERS
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username VARCHAR UNIQUE NOT NULL,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- 2. COLLECTIONS
CREATE TABLE IF NOT EXISTS collections (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name VARCHAR NOT NULL,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- 3. DOCUMENTS
CREATE TABLE IF NOT EXISTS documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    collection_id UUID NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
    filepath TEXT NOT NULL,
    filename TEXT NOT NULL,
    content_hash TEXT NOT NULL, -- Intended: SHA-256 of actual file bytes
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    modified_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (collection_id, content_hash)
);

-- 4. ALTER CHUNKS FOR EXCLUSIVE ARC
-- Add document_id reference
ALTER TABLE chunks 
ADD COLUMN document_id UUID REFERENCES documents(id) ON DELETE CASCADE;

-- Drop NOT NULL constraint on paper_id to allow personal documents
ALTER TABLE chunks 
ALTER COLUMN paper_id DROP NOT NULL;

-- Enforce that exactly one source (paper or document) is referenced
ALTER TABLE chunks 
ADD CONSTRAINT chk_chunk_single_source 
CHECK (num_nonnulls(paper_id, document_id) = 1);

-- 5. NEW INDEXES
CREATE INDEX idx_collections_user_id ON collections(user_id);
CREATE INDEX idx_documents_collection_id ON documents(collection_id);
CREATE INDEX idx_chunks_document_id ON chunks(document_id);
