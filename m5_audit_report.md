# Phase 2 — M5: First-Stage Retrieval Quality Audit Report

## 1. M5 Analysis & Diagnosis
After validating the M4 Cross-Encoder, the strict 52-query evaluation revealed that **Hybrid Candidate Recall@50 was 91.8%**. The Cross-Encoder is mathematically incapable of rescuing relevant chunks if they do not exist in the candidate pool.

An in-depth analysis of the 10 failed targets revealed a **consistent, reproducible root cause**:
*   The `char_split_1000_100` ingestion strategy naively splits papers without structural awareness.
*   **Chunk 0** consistently contains the paper's title and abstract introduction. It ranks highly in vector search because its embedding benefits from strong semantic context.
*   **Chunk 1** (and beyond) contains continuation text. It lacks the title context and is semantically orphaned. Its embedding drifts significantly from the query intent.
*   As a result, when the ground truth lies in Chunk 1, Vector Search ranks Chunk 0 high, but ranks Chunk 1 very poorly (often >100). The Hybrid RRF fusion step drops Chunk 1 before it ever reaches the top-50 candidate pool, making it impossible for the Cross-Encoder to evaluate the actual relevant text.

## 2. Experimental Verification
Various standard fixes were tested and eliminated:
*   **RRF Constant Tuning**: Adjusting $k$ from 10 to 100 had exactly zero effect on the candidate pool.
*   **Keyword OR Expansion**: Modifying PostgreSQL full-text search to use `OR` instead of `AND` increased keyword recall but *degraded* RRF Candidate Recall from 0.9186 to 0.9070 due to noise displacement.
*   **Deep Fetching**: Fetching up to 200 chunks per sub-retriever had no effect, as the orphaned embeddings ranked too far below the top 200.

The successful experiment: **Paper-Level Sibling Expansion**.
*   We modified the search pipeline to look at the retrieved candidate pool, fetch ALL sibling chunks belonging to any retrieved paper, and inject them into the pool at a slight penalty (so they don't displace confident matches).
*   This approach trusts the Cross-Encoder to read the expanded pool and select the best chunk per paper.
*   **Result**: Candidate Recall@50 skyrocketed from **0.9186 to 0.9884**, recovering 6 out of the 7 missed target queries without requiring expensive corpus re-ingestion.

## 3. Production Implementation
M5 was fully implemented and integrated:
1.  **`SiblingExpansionHybridSearchService`**: Created a robust wrapper service that handles the DB lookups and sibling injection cleanly.
2.  **API Integration**: Updated `api/app.py` to use sibling expansion for all queries utilizing the Cross-Encoder reranker. Pure vector/keyword endpoints remain lean.
3.  **Evaluation Updates**: Added `M5 Sibling Hybrid` and `M5 Sibling Hybrid + Rerank` strategies to `domain_eval.py`.
4.  **Regression Safety**: Added rigorous unit tests in `test_hybrid_search.py` demonstrating that sibling chunks are retrieved and scored correctly. Tests pass successfully.

## 4. Next Steps
The first-stage retrieval bottleneck has been scientifically bypassed. The pipeline now effectively leverages the Cross-Encoder across all chunks of relevant papers. 
M5 is complete. We are now ready to proceed to Phase 3.
