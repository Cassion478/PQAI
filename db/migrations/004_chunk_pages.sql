-- 004_chunk_pages.sql
-- Extension E3: Document Chunking Page Metadata Support

-- 1. Add page_numbers column to track PDF page citations
ALTER TABLE chunks
ADD COLUMN page_numbers INTEGER[];

-- 2. Add constraint for personal document chunks uniqueness
-- Scientific corpus already has UNIQUE (paper_id, chunk_index, chunking_strategy).
-- This new index guards document_id similarly.
CREATE UNIQUE INDEX idx_chunks_document_unique 
ON chunks (document_id, chunk_index, chunking_strategy)
WHERE document_id IS NOT NULL;
