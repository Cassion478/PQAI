# Retrieval Evaluation Infrastructure

This document outlines the Phase 1 — Day 7 implementation of the Retrieval Evaluation framework.

## Evaluation Objective
We evaluate retrieval mechanisms (Vector, Keyword, Hybrid) to objectively measure search quality across edge cases. Measuring these strategies on a known ground-truth dataset ensures we can quantify how algorithmic changes or new models improve (or harm) semantic and exact-terminology matching before deploying to production.

## Dataset
The dataset (`SYNTHETIC_CORPUS` in `evaluation/dataset.py`) is deliberately synthetic and deterministic. It consists of edge-case documents designed to split retrieval behavior:
*   **Semantic Matches:** Contain correct concepts but avoid query keywords.
*   **Exact Terminology:** Contain exact keywords but have unrelated semantics.
*   **Mixed Matches:** Contain both exact keywords and matching semantics.
*   **Distractors:** Completely irrelevant documents.

This guarantees tests can specifically assert whether a search strategy succeeds via vectors, via GIN indexing, or both.

## Metrics
The following standard Information Retrieval (IR) metrics are implemented:
*   **Recall@K**: The fraction of relevant documents successfully retrieved in the top K results. 
    *   *Formula: `hits_at_k / total_relevant`*
*   **Precision@K**: The fraction of the top K results that are actually relevant. 
    *   *Formula: `hits_at_k / min(K, total_retrieved)`*
*   **Reciprocal Rank (RR)**: The multiplicative inverse of the rank of the *first* relevant document.
    *   *Formula: `1 / rank` (or 0 if not found).*
*   **Mean Reciprocal Rank (MRR)**: The average RR across all queries.

## Results
Running the evaluation runner yields the following synthetic baseline:

```text
Vector:
  Recall@5: 1.0000
  Recall@10: 1.0000
  Precision@5: 0.2667
  Precision@10: 0.2222
  MRR: 1.0000

Keyword:
  Recall@5: 0.8333
  Recall@10: 0.8333
  Precision@5: 0.8333
  Precision@10: 0.8333
  MRR: 0.8333

Hybrid:
  Recall@5: 1.0000
  Recall@10: 1.0000
  Precision@5: 0.2667
  Precision@10: 0.2222
  MRR: 1.0000
```

## Interpretation
The synthetic evaluation indicates that **Vector** and **Hybrid** retrieval perfectly capture the necessary relevant chunks across our test queries (Recall = 1.0). **Keyword** retrieval suffers in Recall (0.8333) because it completely fails to find the purely semantic matching document. Conversely, Keyword retrieval has a much higher Precision score on this dataset because it strictly ignores tangentially related distractors.

**Important Limitations:**
*   This is a synthetic dataset. It is extraordinarily small (6 documents, 3 queries).
*   It is specifically designed to functionally exercise the metrics logic and prove retrieval bounds, not to evaluate LLM or scientific paper quality.
*   Results should **not** be generalized to claim "Hybrid is strictly better than Keyword in production".
*   Real scientific evaluation requires a massive human-curated relevance set (such as BEIR).
