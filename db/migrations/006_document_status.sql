-- 006_document_status.sql
-- F2: Document Ingestion Reliability State

ALTER TABLE documents 
ADD COLUMN status VARCHAR NOT NULL DEFAULT 'PROCESSING';

ALTER TABLE documents 
ADD COLUMN processing_started_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP;

ALTER TABLE documents ADD COLUMN IF NOT EXISTS processing_owner VARCHAR;

-- 1. Mark documents as READY if they have chunks and ALL chunks have at least one embedding
UPDATE documents d
SET status = 'READY', processing_started_at = NULL, processing_owner = NULL
WHERE EXISTS (SELECT 1 FROM chunks c WHERE c.document_id = d.id)
  AND NOT EXISTS (
    SELECT 1 
    FROM chunks c 
    LEFT JOIN chunk_embeddings ce ON c.id = ce.chunk_id 
    WHERE c.document_id = d.id AND ce.id IS NULL
  );

-- 2. Mark ALL remaining documents as FAILED to allow clean recovery
UPDATE documents 
SET status = 'FAILED', processing_started_at = NULL, processing_owner = NULL
WHERE status = 'PROCESSING';

-- 3. Add CHECK constraint
ALTER TABLE documents
ADD CONSTRAINT processing_requires_owner 
CHECK (status <> 'PROCESSING' OR processing_owner IS NOT NULL);
