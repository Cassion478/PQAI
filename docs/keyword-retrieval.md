# Keyword Retrieval Baseline

This document outlines the Phase 1 — Day 5 implementation of the keyword/full-text retrieval baseline for PQAI. This operates completely independently of the vector semantic search pipeline established in Day 4.

## 1. Architecture & Rationale
We selected native **PostgreSQL Full-Text Search (FTS)** rather than integrating an external search engine (like Elasticsearch). 
*   **Minimal operational overhead:** PQAI relies on a unified database.
*   **Data synchronization:** Using generated columns, the full-text search representations stay instantly synchronized with the raw chunk contents without any application-layer synchronization loops.

## 2. PostgreSQL Full-Text Search Design
### `tsvector` Generation
We added `content_tsvector` to the `chunks` table as a native stored generated column:
```sql
ALTER TABLE chunks ADD COLUMN content_tsvector TSVECTOR 
GENERATED ALWAYS AS (to_tsvector('english'::regconfig, content)) STORED;
```
By explicitly casting `'english'::regconfig`, the function becomes `IMMUTABLE`, allowing PostgreSQL to efficiently manage the lifecycle of the text representation.

### GIN Indexing
To make retrieval fast at scale, we added a Generalized Inverted Index (GIN) on the new column:
```sql
CREATE INDEX idx_chunks_content_tsvector ON chunks USING GIN (content_tsvector);
```

### Search & Ranking Queries
The query converts user strings using `websearch_to_tsquery`. This enables robust features without strict formatting:
*   Unquoted terms are joined by `&` (AND).
*   Quoted terms `"like this"` search for exact phrases.
*   Terms prefixed with `-` act as exclusions.

Results are ranked using `ts_rank_cd`, which computes the Cover Density (how close matching words are to each other in the document).

## 3. Semantics and Security
*   **Rank (fts_rank)**: The mathematical score calculated by `ts_rank_cd`. Higher is better. This is intentionally *not* called "similarity" since it is not mathematically bound to a [-1, 1] vector cosine distance space.
*   **Security Validation**: The SQL query does NOT dynamically inject user input. The `query` string is safely parameterized via `%s` and handled securely by the `psycopg` driver. `top_k` is validated strictly to an integer between 1 and 100 before execution.

## 4. Benchmark & EXPLAIN Verification
The `test_keyword_search.py` suite explicitly confirmed via `EXPLAIN` that the retrieval query utilizes `Bitmap Index Scan on idx_chunks_content_tsvector`. 

### Limitations
This is a **keyword-only baseline**. It does not perform semantic retrieval and does not understand conceptual synonyms. Furthermore, it does not combine results with the Vector Baseline (Hybrid Retrieval and Reciprocal Rank Fusion are deferred to a future implementation phase).
