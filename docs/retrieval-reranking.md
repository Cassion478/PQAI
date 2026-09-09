# Retrieval Reranking Baseline

This document describes the Phase 1 — Day 9 implementation of the deterministic linear combination reranker for Hybrid Retrieval.

## Why Reranking Exists

Vector retrieval (`similarity`) and keyword retrieval (`fts_rank`) produce different signals on entirely different scales. The hybrid baseline (Reciprocal Rank Fusion) fuses them purely using their integer *rank*, deliberately ignoring the magnitude of the underlying scores. 

While RRF is highly robust, it discards confidence. A vector match with `similarity=0.99` and one with `similarity=0.30` both just get a rank. 

The **Reranking Baseline** introduces an optional second pass over the fused `HybridSearchService` candidate pool. It normalizes the original underlying scores and combines them mathematically to promote candidates that have strong actual signal magnitudes.

## Architecture

```
Query
  ↓
HybridSearchService.search(top_k * 2) 
  ↓ (Candidate Pool: list of HybridResult)
Reranker.rerank()
  │
  ├── 1. Extract signals: similarity, fts_rank, rrf_score
  ├── 2. Min-max normalize each signal to [0, 1] across the pool
  ├── 3. Calculate: α*(norm_sim) + β*(norm_fts) + γ*(norm_rrf)
  └── 4. Sort descending by score, tie-break by chunk_id
  ↓
Truncate to top_k 
  ↓
API Response
```

## Scoring Formula & Normalization

The baseline uses a linear combination:

`rerank_score = α * norm(similarity) + β * norm(fts_rank) + γ * norm(rrf_score)`

Where `norm(x)` is a **min-max normalization** applied only over the retrieved candidate pool.

### Missing Signals (The "Absent" Case)

Because the candidate pool comes from a hybrid search, some candidates were found *only* by vector search or *only* by keyword search. 

If a signal is missing (e.g., `fts_rank` is `None`), it is treated as **0.0** after normalization. This explicitly punishes candidates that lack corroborating evidence from the other retrieval method.

### The Zero-Range Case

If all candidates have the exact same value for a signal (e.g., only one candidate, or they all tied perfectly), min-max normalization would normally divide by zero. In this framework, when `max == min`, all present values map to `1.0`. This ensures the weight contributes equally to all valid candidates rather than zeroing them out.

## Configuration

By default, the reranker is configured to lean heavily on semantic relevance:

- `α (alpha)` = 0.5 (Vector Similarity)
- `β (beta)` = 0.2 (Keyword FTS Rank)
- `γ (gamma)` = 0.3 (RRF Fusion Confidence)

The reranker accepts a `max_candidates` limit (default 200, hard limit 500) to act as a DoS guard against unbounded normalization logic.

## Evaluation Results

Running the synthetic evaluation (`evaluation/retrieval_eval.py`):

```text
Hybrid:
  Recall@5: 1.0000
  Recall@10: 1.0000
  Precision@5: 0.2667
  Precision@10: 0.2222
  MRR: 1.0000

Hybrid+Rerank:
  Recall@5: 1.0000
  Recall@10: 1.0000
  Precision@5: 0.2667
  Precision@10: 0.2222
  MRR: 1.0000
```

### Analysis

The evaluation results are mathematically identical. 

**Why did reranking not "improve" the benchmark?**
Our synthetic dataset is an extreme edge-case test designed specifically to measure absolute bounds (e.g. "Can vector search find a chunk with zero overlapping keywords?"). The base retrieval methods (Vector and Keyword) are already achieving `Recall=1.0` on these tiny pools, leaving no mathematical room for reranking to improve the metrics.

## Limitations & What is NOT Proven

1. **No ML Reranker**: This is purely a deterministic mathematical baseline. It does not use a Cross-Encoder (like BGE-Reranker or Cohere) or an LLM-as-a-judge.
2. **Production Effectiveness is Unproven**: The synthetic dataset is too small to demonstrate empirical lift. To truly tune `α`, `β`, and `γ`, we need a massive domain-specific evaluation dataset with graded relevance.
3. **No Dynamic Scaling**: Min-max normalization depends entirely on the candidate pool. A pool where the highest similarity is `0.30` will map that `0.30` to `1.0`, artificially inflating a poor result. This requires future refinement via global thresholding or absolute logits from an ML model.
