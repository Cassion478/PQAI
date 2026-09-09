# Retrieval API

This document describes the Phase 1 — Day 8 Retrieval API, which exposes the existing Vector, Keyword, and Hybrid retrieval infrastructure through a clean HTTP interface using FastAPI.

## Architecture

The API operates over the existing `VectorSearchService`, `KeywordSearchService`, `HybridSearchService`, and `Reranker`.

**Connection Pooling (Phase 2):**
The API utilizes `psycopg_pool.ConnectionPool` within its `lifespan` context. This replaces the Phase 1 serialized connection, enabling:
- True concurrent request handling.
- Automatic reconnection and fault tolerance (if a connection drops, the pool detects it via `check_connection` and transparently recovers).
- Dynamic per-request service instantiation where connections are safely checked out and released back to the pool immediately after retrieval.

```
Client HTTP Request
      ↓
FastAPI (api/app.py)
      ↓
Pydantic Validation (api/schemas.py)
      ↓
┌─────────────────────────────────────────┐
│  VectorSearchService  KeywordSearchService│
│  ↕                    ↕                  │
│  EmbeddingService     GIN/tsvector       │
│  (BGE + ONNX)         (PostgreSQL FTS)   │
│  ↕                    ↕                  │
│  chunk_embeddings     chunks             │
│  (pgvector HNSW)      (content_tsvector) │
└─────────────────────────────────────────┘
              ↓ (hybrid)
       HybridSearchService
              ↓
         RRF Fusion
```

The API is a thin interface layer. It does not re-implement any retrieval logic — it delegates directly to the Day 4–6 services.

## Running the API

```powershell
.\.venv\Scripts\python.exe -m uvicorn api.app:app --host 127.0.0.1 --port 8000
```

**Note:** Ensure Docker / PostgreSQL is running and `.env` is configured before starting.

## Endpoints

### `GET /health`

Returns 200 OK when the API process is alive and the database connection is healthy.

```json
{"status": "ok"}
```

Returns 503 if the database is unavailable.

### `POST /search`

Executes a retrieval query using the specified mode.

**Request:**

```json
{
  "query": "How does HNSW improve vector search?",
  "mode": "hybrid",
  "top_k": 10,
  "rerank": true
}
```

| Field    | Type   | Required | Validation                         |
|----------|--------|----------|------------------------------------|
| `query`  | string | ✅       | Non-empty (min_length=1)           |
| `mode`   | enum   | ✅       | `vector`, `keyword`, or `hybrid`   |
| `top_k`  | int    | ❌       | Default: 10, Range: 1–100          |
| `rerank` | bool   | ❌       | Default: false. Only valid with `hybrid` mode |

**Response:**

```json
{
  "query": "How does HNSW improve vector search?",
  "mode": "hybrid",
  "result_count": 3,
  "results": [
    {
      "chunk_id": "...",
      "paper_id": "...",
      "content": "...",
      "rrf_score": 0.032,
      "vector_rank": 1,
      "keyword_rank": 2,
      "similarity": 0.88,
      "fts_rank": 0.45,
      "rerank_score": 0.85
    }
  ]
}
```

Fields present in results depend on the retrieval mode and flags:
- **vector**: `distance`, `similarity`
- **keyword**: `fts_rank`
- **hybrid**: all of the above + `rrf_score`, `vector_rank`, `keyword_rank`
- **hybrid + rerank**: `similarity`, `fts_rank`, `rrf_score`, `vector_rank`, `keyword_rank`, `rerank_score` (Note: `distance` is dropped)

## Validation Behavior

- Empty query → `422 Unprocessable Entity`
- Whitespace-only query → `400 Bad Request`
- Unknown mode (e.g. `"magic"`) → `422 Unprocessable Entity`
- `top_k` < 1 or > 100 → `422 Unprocessable Entity`
- `rerank=true` with `mode` other than `hybrid` → `400 Bad Request`
- Malformed JSON → `422 Unprocessable Entity`

## Error Handling

| Condition                  | HTTP Status | Response Body            |
|---------------------------|-------------|--------------------------|
| Database unavailable       | 503         | `{"detail": "Database unavailable"}` |
| Internal database error    | 500         | `{"detail": "Internal database error"}` |
| Unexpected server error    | 500         | `{"detail": "Internal server error"}` |
| Request validation failure | 422         | FastAPI/Pydantic standard error body |

No stack traces, credentials, or connection strings are returned to the client.

## Security Considerations

- **No CORS headers** are configured. Do not add permissive CORS (`*`) without a concrete same-origin requirement.
- **`top_k` is bounded** at 100 via Pydantic validation — unrestricted list generation is not possible.
- **SQL injection** is not possible — the API delegates to the retrieval services which use parameterized queries.
- **Secrets**: The API reads from `.env` internally via `python-dotenv`. No credentials appear in responses.
- **Error messages** are generic at the HTTP boundary — internal exceptions are logged server-side only.

## Explicitly Deferred Production Concerns (Limitations)

- **Authentication/Rate Limiting**: The API does not implement authentication, authorization, rate limiting, or streaming.
- **Model Loading**: The embedding model (BGE-small, ONNX) is initialized once during startup via the FastAPI `lifespan` context. Warm embedding latency is ~10-50ms; cold start (first request) may be ~500ms.
