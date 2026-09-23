# Phase E5: Personal Document Retrieval

This phase implements semantic search for personal documents using `pgvector`, while ensuring strict data isolation between collections and keeping the existing scientific retrieval unaffected.

## Database Query Structure

The retrieval system is powered by PostgreSQL's `pgvector` extension and the `<=>` cosine distance operator. 

```sql
SELECT ce.chunk_id, c.document_id, d.filename, c.page_numbers, c.chunk_index, c.content, 
       (ce.embedding::vector({dim}) <=> %s::vector) as distance,
       ce.embedding_model, ce.model_version
FROM chunk_embeddings ce
JOIN chunks c ON ce.chunk_id = c.id
JOIN documents d ON c.document_id = d.id
WHERE ce.embedding_model = %s 
  AND ce.model_version = %s 
  AND ce.dimensions = %s
  AND c.paper_id IS NULL
  AND c.document_id IS NOT NULL
  AND d.collection_id = %s
ORDER BY ce.embedding::vector({dim}) <=> %s::vector
LIMIT %s
```

## Isolation Mechanisms

### `d.collection_id = %s`
Personal documents are isolated by their `collection_id`. The database layer explicitly enforces this boundary via a `JOIN` to the `documents` table and filtering by `d.collection_id`. Because this filter is applied inside the database during the search, it is impossible for a query in Collection A to ever retrieve chunks belonging to Collection B.

### `c.paper_id IS NULL`
Scientific and personal documents share the same `chunk_embeddings` and `chunks` tables. We enforce a strict separation of concerns using `paper_id` vs `document_id`.
Personal chunks will always have `document_id IS NOT NULL` and `paper_id IS NULL`. The `c.paper_id IS NULL` clause explicitly guarantees that scientific chunks never leak into the personal retrieval endpoint.

Similarly, we updated the existing scientific retrieval endpoint (`VectorRepository.search`) to explicitly enforce `c.paper_id IS NOT NULL`, preventing personal documents from leaking into global public scientific searches.

## pgvector `<=>` Operator
The `<=>` operator computes the cosine distance between two vectors. Since we require cosine similarity (where higher is better), we sort the results using `ORDER BY distance ASC`, and then compute `similarity = 1.0 - distance` in Python. We explicitly cast the dynamic `{dim}` into `ce.embedding::vector({dim})` to enable PostgreSQL to leverage the internal HNSW expression index effectively.
