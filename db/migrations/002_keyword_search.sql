-- 002_keyword_search.sql
-- Add full-text search vector representation to chunks

-- 1. Add the tsvector column as a generated column.
-- This ensures that content_tsvector is perfectly synchronized with content
-- without requiring application-side sync or database triggers.
-- The explicit cast to 'english'::regconfig ensures the function is IMMUTABLE,
-- which is required for generated columns.
ALTER TABLE chunks 
ADD COLUMN IF NOT EXISTS content_tsvector TSVECTOR 
GENERATED ALWAYS AS (to_tsvector('english'::regconfig, content)) STORED;

-- 2. Create the GIN index for efficient full text search retrieval
CREATE INDEX IF NOT EXISTS idx_chunks_content_tsvector 
ON chunks USING GIN (content_tsvector);
