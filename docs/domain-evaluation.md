# Domain-Specific Evaluation

This document outlines the architecture and baseline dataset for domain-specific retrieval evaluation.

## Purpose

The Phase 1 evaluation suite used a purely synthetic, generated dataset to verify the mechanics of the retrieval algorithms. The Domain-Specific Evaluation dataset (Phase 2, Milestone 3) introduces an evaluation framework based on actual scientific literature ingested from arXiv. 

This dataset serves as the benchmark to measure:
* Vector Semantic Retrieval
* Full-Text Keyword Retrieval (BM25/FTS)
* Hybrid Retrieval with RRF
* Mathematical Baseline Reranking

## Dataset Location and Format

The initial dataset is stored in `evaluation/data/domain_queries.json`. 

Each query conforms to the following schema:
```json
{
    "query_id": "string",
    "query_text": "string",
    "relevant_chunk_ids": ["string (UUID)"],
    "category": "string (optional)",
    "difficulty": "string (optional)"
}
```

## Ground-Truth Methodology

Because the current ingestion corpus is small (early Phase 2), the initial benchmark was **manually curated**:
1. Actual text chunks were inspected from the database.
2. Queries were authored specifically to capture the semantic meaning of the chunks without exactly repeating the title or abstract (avoiding trivial string-matching).
3. The exact PostgreSQL `chunk_id` UUIDs were explicitly mapped to each query.

This avoids circular evaluation (where the system generates its own ground truth) and prevents evaluation leakage.

## Dataset Loader and Validation

The dataset is parsed using `evaluation.domain_dataset.DomainDatasetLoader`. It ensures reproducibility by enforcing:
* No empty or malformed datasets
* Unique `query_id` across all records
* No empty queries or missing target lists
* No duplicate relevant chunk targets per query

The loader runs separately from the evaluation harness. The validation phase (`validate_against_db`) actively queries the database to guarantee that all referenced `chunk_id` targets exist, preventing silent failures.

## Evaluation Usage

Run the domain evaluation with:
```bash
python evaluation/domain_eval.py
```

This will output `Recall@5`, `Recall@10`, `Precision@5`, `Precision@10`, and `MRR` for each retrieval strategy. 

## Known Limitations (PRELIMINARY BASELINE)

* **Dataset Size**: The current dataset contains only 4 queries mapped against a database of 4 papers and 5 chunks. This is **not** a production-scale evaluation. 
* **Statistical Significance**: Because of the extremely small corpus size, metrics like Recall@K are preliminary and should not be used to definitively rank algorithmic superiority until ingestion scale increases.
* **Content Limits**: The ground truth relies on Title and Abstract data; full PDFs are not yet ingested.
* **Relevance**: Relevance is currently binary (a chunk is either in `relevant_chunk_ids` or not). Graded relevance (e.g., for NDCG metrics) is not yet supported.
