# arXiv Ingestion Pipeline

This document details the real scientific data ingestion pipeline for PQAI, as implemented in Phase 2 Milestone 2.

## Architecture

The ingestion process runs deterministically to safely fetch, normalize, chunk, and embed arXiv papers:

```
arXiv API
    ↓ (XML/Atom feed)
ArxivFetcher (Downloads and parses XML into ArxivPaper dataclass)
    ↓ (Title & Abstract)
TextNormalizer (Removes redundant newlines and spacing)
    ↓
Chunker (Splits content into fixed-size chunks)
    ↓
EmbeddingService (Generates 384-dimensional dense vectors)
    ↓
IngestionRepository (Transactional PostgreSQL persistence)
```

## Running the Ingestion

Ingestion is executed via a CLI script designed to fetch bounded batches.

```bash
python scripts/ingest_arxiv.py --query "cat:cs.AI" --max-results 5
```

## Idempotency Policy

Idempotency is strictly enforced at the database layer. The pipeline uses the arXiv ID (e.g., `2105.12345v1`) as a natural key. 

If a paper is ingested multiple times:
1. `IngestionRepository` checks if `arxiv_id` exists in the `papers` table.
2. If it exists, the paper is skipped entirely.
3. No duplicate papers or chunks are created.
4. The pipeline safely logs it as `skipped`.

## Chunking & Embedding

- **Content Source**: For this milestone, the text chunked is `Title + \n\n + Abstract`.
- **Chunking Strategy**: Deterministic character-based sliding window.
- **Chunk Size**: `1000` characters.
- **Overlap**: `100` characters.
- **Embedding Model**: `BAAI/bge-small-en-v1.5` (384 dimensions), matching the Phase 1 vector schema.

## Transactions & Safety

- **Atomic Commits**: Each paper's ingestion (Paper, Authors, Categories, Chunks, Embeddings) occurs within a single PostgreSQL transaction (`with conn.transaction():`).
- **Rollback**: If any failure occurs (e.g. embedding failure, network drop, SQL constraint violation), the transaction is rolled back automatically. No partial records are left behind.
- **Network Safety**: `httpx` is configured with a 30-second timeout and handles redirects automatically. 

## Known Limitations (Phase 2 M2 Baseline)

- Full PDF parsing is currently omitted. The retrieval corpus consists of titles and abstracts.
- Does not implement advanced retry loops or Celery queues; it's a synchronous Python pipeline designed for deterministic baseline testing.
