# PQAI Database Architecture Design

**Phase:** 1 (Design Only)  
**Status:** PROPOSED REVISION 2

## 1. Purpose
This document outlines the normalized PostgreSQL database architecture for PaperQuery AI. It supports relational metadata mapping, text chunking, `pgvector`-based embeddings, PostgreSQL full-text search, and a robust experiment tracking system.

## 2. Entity Overview
*   **`papers`**: Stores canonical scientific paper metadata (arXiv ID, title, abstract, dates).
*   **`authors`**: Distinct researchers.
*   **`paper_authors`**: Junction table establishing the N:N relationship between papers and authors, preserving authorship order.
*   **`categories`**: Scientific domains (e.g., cs.AI, cs.DB).
*   **`paper_categories`**: Junction table establishing the N:N relationship between papers and categories (including primary/secondary flags).
*   **`chunks`**: Text fragments generated from paper abstracts/bodies. Also holds the `tsvector` column for keyword retrieval.
*   **`chunk_embeddings`**: Holds mathematical representations of chunks. Explicitly tracks the embedding model and version to prevent experiment contamination.
*   **`datasets`**: High-level representations of paper collections for reproducible evaluation.
*   **`dataset_papers`**: Junction table explicitly defining the scope of papers belonging to a given dataset.
*   **`experiments`**: Defines a retrieval, RAG, or configuration run attached to a dataset.
*   **`query_logs`**: Operational observability table tracking system/user queries, routing, and latencies. 
*   *(Note: Evaluation result tables for storing MRR, Recall@K, etc., are conceptually separate and will be modeled in later evaluation phases).*

## 3. Relationship Diagram

```text
datasets ─── 1 ───┐
  │               │
  │ 1             │ 1
  │               │
  │ N             │ N
experiments     dataset_papers
  │               │
  │ 1             │ N
  │               │
  │ 0..N          │ 1
query_logs      papers ───────── N ───────── paper_authors ──────── N ──────── authors
 (nullable        │ 1
  experiment)     │
                  ├───────────── N ───────── paper_categories ───── N ──────── categories
                  │
                  │ 1
                  │
                  │ N
                chunks (contains tsvector)
                  │ 1
                  │
                  │ N
                chunk_embeddings (contains pgvector)
```

## 4. Tables, Keys, and Constraints

### `papers`
*   **PK:** `id` (UUID)
*   **Fields:** `arxiv_id` (VARCHAR), `title` (TEXT), `abstract` (TEXT), `published_date` (DATE).
*   **Constraints:** `UNIQUE(arxiv_id)`, `NOT NULL` on title/abstract.

### `authors` / `categories`
*   **PK:** `id`
*   **Fields:** Name/Description.
*   **Constraints:** `UNIQUE` identifiers to prevent duplication.

### `paper_authors` / `paper_categories`
*   **PK:** Composite `(paper_id, related_id)`
*   **FKs:** `paper_id` -> `papers(id) ON DELETE CASCADE`, related entity -> `ON DELETE RESTRICT`.

### `chunks`
*   **PK:** `id` (UUID)
*   **Fields:** `paper_id` (UUID), `chunk_index` (INTEGER), `content` (TEXT), `token_count` (INTEGER), `chunking_strategy` (VARCHAR), `content_tsvector` (TSVECTOR).
*   **Constraints:** `UNIQUE(paper_id, chunk_index, chunking_strategy)`.
*   **FKs:** `paper_id` -> `papers(id) ON DELETE CASCADE`.

### `chunk_embeddings`
*   **PK:** `id` (UUID)
*   **Fields:** `chunk_id` (UUID), `embedding_model` (VARCHAR), `model_version` (VARCHAR), `dimensions` (INTEGER), `embedding` (VECTOR).
*   **Constraints:** `UNIQUE(chunk_id, embedding_model, model_version)` to unambiguously associate embeddings with their exact generation configuration.
*   **FKs:** `chunk_id` -> `chunks(id) ON DELETE CASCADE`.

### `datasets`
*   **PK:** `id` (UUID)
*   **Fields:** `name` (VARCHAR), `description` (TEXT), `created_at` (TIMESTAMPTZ).
*   **Constraints:** `UNIQUE(name)`.

### `dataset_papers` (NEW)
*   **PK:** Composite `(dataset_id, paper_id)`
*   **FKs:** `dataset_id` -> `datasets(id) ON DELETE CASCADE`, `paper_id` -> `papers(id) ON DELETE CASCADE`.
*   **Purpose:** Explicitly defines the reproducible scope of an experiment. A dataset is not just a tag; it is a locked, exact subset of papers.

### `experiments`
*   **PK:** `id` (UUID)
*   **Fields:** `dataset_id` (UUID), `name` (VARCHAR), `configuration` (JSONB).
*   **FKs:** `dataset_id` -> `datasets(id) ON DELETE RESTRICT`.

### `query_logs`
*   **PK:** `id` (UUID)
*   **Fields:** `experiment_id` (UUID, NULLABLE), `query_text` (TEXT), `timestamp` (TIMESTAMPTZ), `route` (VARCHAR), `latency_ms` (INTEGER), `status` (VARCHAR), `execution_metadata` (JSONB).
*   **FKs:** `experiment_id` -> `experiments(id) ON DELETE CASCADE`.
*   **Purpose:** Operational logging. A normal user query has `experiment_id = NULL`. A system evaluation query links to an `experiment_id`.

## 5. Embedding Architecture (Vector Management)
**Challenge:** 
Different models and versions yield different embedding sizes (e.g., Model A v1 is 768d, Model B v1 is 1536d). Furthermore, Model A v1 and Model A v2 might both be 768d but represent incompatible vector spaces.
**Solution:**
The `chunk_embeddings` table explicitly enforces identity via `embedding_model`, `model_version`, and `dimensions`. A `UNIQUE(chunk_id, embedding_model, model_version)` constraint guarantees we never mix or accidentally overwrite incompatible vectors. A generic `VECTOR` type paired with `CHECK (vector_dims(embedding) = dimensions)` enforces row-level mathematical integrity. 

## 6. Retrieval & Index Architecture
**Vector Retrieval:** Handled by `chunk_embeddings`. While using a generic `VECTOR` column simplifies the relational schema, HNSW indexes strictly require consistent dimensionality. **We hypothesize** that creating partial indexes (e.g., `CREATE INDEX ... WHERE dimensions = 1536 AND embedding_model = 'X'`) will allow high-performance HNSW without table fragmentation. *The exact pgvector planner/index behavior will be validated during Phase 3 implementation.*
**Keyword Retrieval:** Handled via `content_tsvector` utilizing a `GIN` index on the `chunks` table.

## 7. Security Architecture (Defense in Depth)
We will employ a multi-layered security model to protect against destructive NL-to-SQL generation. We **do not** rely solely on the LLM, nor do we assume PostgreSQL stops bad SQL before parsing it.
1. **SQL Parsing/Validation:** Application-layer checks to block structurally invalid or destructive syntax.
2. **SELECT-only Policy:** Application-layer enforcement that only `SELECT` queries may pass to the database executor.
3. **Read-Only Database Role:** Execution via a highly restricted `pqai_readonly` Postgres role.
4. **Restricted Privileges:** The read-only role is explicitly granted `SELECT` and strictly lacks `INSERT`, `UPDATE`, `DELETE`, `DROP`, or `TRUNCATE` privileges at the database engine level.

## 8. Evaluation Architecture
**Crucial Distinction:** Operational query logging is not evaluation.
*   **`query_logs`**: "What happened?" (Latency, routing, text, timestamps).
*   **`evaluation_results`** (Future): "How well did it perform?" (Recall@K, MRR, nDCG, RAG faithfulness).
By isolating the operational pipeline (`query_logs`) from the offline analytical pipeline, we avoid creating a "junk drawer" table. Evaluation phases will implement dedicated schemas referencing the `experiments` tables to hold formal quantitative results.
