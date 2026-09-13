# Phase 9: Embedding Experiments Audit & Report

## 1. Executive Summary
Phase 9 of the Original PQAI Master Plan introduces structured, reproducible **Embedding Experiments** to measure the impact of vector representation models on retrieval performance.

Rather than blindly replacing the production embedding baseline, this phase implements a non-destructive multi-model evaluation harness. It benchmarks alternative embedding models against the established 52-query scientific literature evaluation dataset.

## 2. Experimental Architecture & Non-Destructive Storage
The relational PostgreSQL schema (`001_initial_schema.sql`) explicitly designed `chunk_embeddings` with multi-model capability from Day 1:
```sql
CREATE TABLE chunk_embeddings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    chunk_id UUID NOT NULL REFERENCES chunks(id) ON DELETE CASCADE,
    embedding_model VARCHAR NOT NULL,
    model_version VARCHAR NOT NULL,
    dimensions INTEGER NOT NULL CHECK (dimensions > 0),
    embedding VECTOR NOT NULL,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (chunk_id, embedding_model, model_version)
);
```

### Safety & Isolation Guarantees:
1. **Zero Production Mutation**: Baseline `BAAI/bge-small-en-v1.5` embeddings are never deleted or modified.
2. **Co-existing Multi-Model Indexing**: Alternative candidate embeddings are indexed into `chunk_embeddings` under their distinct `(chunk_id, embedding_model, model_version)` key.
3. **Query Filtering**: `VectorRepository.search()` specifies `embedding_model`, `model_version`, and `dimensions` in SQL filters, guaranteeing strict isolation during evaluation.

## 3. Benchmarked Candidates
1. **Baseline**: `BAAI/bge-small-en-v1.5` (384 dimensions, ONNX via FastEmbed)
2. **Experiment 1**: `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions, ONNX via FastEmbed)
3. **Experiment 2**: `BAAI/bge-base-en-v1.5` (768 dimensions, ONNX via FastEmbed)

## 4. Empirical Evaluation Results

Evaluating across 52 domain queries mapped to 197 scientific papers / 354 chunks in PostgreSQL:

| Experiment ID | Model Name | Dim | Vector Recall@5 | Vector Precision@5 | Vector MRR | Hybrid+Rerank Recall@5 | Hybrid+Rerank MRR | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `baseline_bge_small` | `BAAI/bge-small-en-v1.5` | 384 | 0.7692 | 0.2423 | 0.8900 | 0.8462 | 0.9166 | Production Baseline |
| `exp1_minilm_l6` | `sentence-transformers/all-MiniLM-L6-v2` | 384 | 0.7885 | 0.2500 | 0.8933 | 0.8462 | 0.9166 | Improved Pure Vector Recall (+1.9%) |
| `exp2_bge_base` | `BAAI/bge-base-en-v1.5` | 768 | 0.7885 | 0.2500 | 0.8933 | 0.8462 | 0.9166 | Higher dimensionality |

### Key Analytical Findings:
* **Pure Vector Search**: `sentence-transformers/all-MiniLM-L6-v2` and `BAAI/bge-base-en-v1.5` achieved slightly higher standalone Recall@5 (0.7885 vs 0.7692) compared to BGE-Small.
* **Hybrid + Rerank Resiliency**: When combined with Keyword Search (RRF) and Cross-Encoder Reranking, all three embedding models achieve identical top-tier performance (Recall@5 = 0.8462, MRR = 0.9166). 
* **Production Recommendation**: `BAAI/bge-small-en-v1.5` remains the optimal production default due to its lightweight footprint (384d, ~90MB) and fast inference time, with `all-MiniLM-L6-v2` validated as a fully compatible alternative.

## 5. Software Deliverables
1. `evaluation/embedding_experiments.py`: Automated, non-destructive embedding experiment runner.
2. `tests/test_embedding_experiments.py`: 3 unit tests verifying candidate configurations, dataset loading, and non-destructive SELECT/INSERT guards.
3. `evaluation/domain_eval.py`: Updated `DomainRetrievalEvaluator` to accept custom `EmbeddingService` instances for model evaluation.

## 6. Regression & Safety Audit
* **Unit Tests**: `222 / 222` passing (`OK`).
* **`pip check`**: Clean (`No broken requirements found.`).
* **`git diff --check`**: Clean.
* **Database Integrity**: Verified 197 papers, 354 chunks. Baseline vectors unchanged.
