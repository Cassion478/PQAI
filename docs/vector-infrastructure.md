# Vector Infrastructure Documentation

## 1. Embedding Model
*   **Selected Model:** `BAAI/bge-small-en-v1.5`
*   **Dimensions:** 384 (Verified programmatically)
*   **Similarity Metric:** Cosine Distance (`<=>` in pgvector)
*   **Rationale:** We are using `fastembed`, an ONNX-based execution engine. This entirely bypasses PyTorch, which is historically brittle with cutting-edge Python versions (like our Python 3.13). BGE-small is highly ranked for retrieval, lightweight, and completely reproducible locally.

## 2. Storage Strategy
*   **Table:** `chunk_embeddings`
*   **Generic Vector Safety:** The table uses a generic `VECTOR` column. The constraint `CHECK (vector_dims(embedding) = dimensions)` enforces mathematical integrity.
*   **Identity Constraint:** `UNIQUE (chunk_id, embedding_model, model_version)` ensures identical generation sweeps don't create duplicates.

## 3. HNSW Index Design (Hypothesis)
*   **Challenge:** pgvector's HNSW index requires fixed dimensions. 
*   **Solution:** We use PostgreSQL partial indexes paired with inline casting:
    ```sql
    CREATE INDEX idx_chunk_embed_hnsw_bge_small 
    ON chunk_embeddings 
    USING hnsw ((embedding::vector(384)) vector_cosine_ops) 
    WHERE dimensions = 384 AND embedding_model = 'BAAI/bge-small-en-v1.5';
*   **Status:** Validated via `scripts/benchmark_hnsw.py`.
*   **Findings:** The benchmark proved that PostgreSQL correctly recognizes and utilizes the expression index `(embedding::vector(384))` when queried with a matching `ORDER BY embedding::vector(384) <=> query::vector` and explicit limit. In a 1,000-vector synthetic benchmark, HNSW achieved 10/10 overlap (100% recall).
*   **Limitation & Future Work:** At tiny scales (1,000 vectors), brute-force sequential search is organically faster due to the index traversal overhead. HNSW is expected to become increasingly beneficial as vector cardinality grows, but large-scale performance characteristics (e.g., 100k+ rows) have not yet been benchmarked.
*   **Security Constraint:** Because the index expression requires a static integer dimension, SQL queries must dynamically inject the dimension string. This integer MUST be explicitly type-checked and validated in the application layer before SQL construction to prevent injection.
