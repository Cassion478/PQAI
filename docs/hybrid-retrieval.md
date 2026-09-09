# Hybrid Retrieval Baseline

This document outlines the Phase 1 — Day 6 implementation of the Hybrid Retrieval system, which combines the BGE semantic vector space (Day 4) with PostgreSQL Full-Text Search (Day 5).

## 1. Architecture & Rationale
While semantic vector search (`<->` cosine distance on embeddings) captures conceptual meaning well, it frequently struggles with precise terminology, acronyms, or proper nouns (e.g., "PostgreSQL" vs "Database"). Keyword search (`tsvector` & `GIN`) explicitly solves terminology matches but fails to understand semantic synonyms. 

The **HybridSearchService** runs both isolated pipelines independently, preserving the raw database results, and mathematically merges their rank orders.

## 2. Reciprocal Rank Fusion (RRF)
To safely merge two completely distinct scoring domains (Cosine Distance from `pgvector` vs Cover Density from `ts_rank_cd`), we utilize **Reciprocal Rank Fusion**. Instead of scaling and normalizing scores (which is highly volatile between models), RRF only considers the *ordinal rank* from each search path.

**Formula**:
```math
RRF\_score(d) = \sum_{i} \frac{1}{k + rank_i(d)}
```

### Configuration
*   $k = 60$ (The standard sensible default for RRF, proven empirically across many IR systems to lightly penalize the top results while maintaining a long, useful tail).
*   $rank_i$ is 1-indexed (e.g., the top result from keyword search gets a rank of 1).

### Deterministic Tie-Breaking
In cases where $RRF\_score$ is perfectly equal (e.g., two chunks retrieved only at rank 10 from one system), the system tie-breaks alphabetically using the unique `chunk_id` to guarantee strictly deterministic search results for evaluation.

## 3. Results Output Structure
The system returns a cleanly structured `HybridResult` dataclass:
*   `chunk_id`
*   `paper_id`
*   `content`
*   `rrf_score` (The computed RRF mathematically bound to $[0.0, \frac{2}{61}]$)
*   **Traceability**: Both the original `distance`/`similarity` from vectors and `fts_rank` from keywords are preserved for upstream analytics.

## 4. Synthetic Benchmark Results
A synthetic test measured on 1,000 dense chunks (Local DB):
*   **Embedding Generation (Warm):** ~500 ms (Dominant cost)
*   **Vector DB Retrieval:** ~50-60 ms (pgvector HNSW)
*   **Keyword DB Retrieval:** ~10 ms (pure GIN lookup)
*   **Fusion Logic (Python):** < 1 ms

*Note: Because CPU-based ONNX inference dominates the pipeline (~500ms), "Total Hybrid Latency" numbers are highly sensitive to cache and CPU scheduling variance. The benchmark deliberately decouples the embedding cost to prove that the actual retrieval and fusion phases add negligible overhead.*

## 5. What is NOT Proven
*   **Deep Pagination Fusion**: Currently, the system merges the `Top-K` from both sources to yield a final `Top-K`. Advanced implementations often fetch `Top-(K*2)` from both sources to ensure higher fusion overlap. This optimization is deferred to a future tuning phase.
*   **Reranking**: The current baseline does not apply a Cross-Encoder or LLM-based reranking pass on the final RRF candidates.
