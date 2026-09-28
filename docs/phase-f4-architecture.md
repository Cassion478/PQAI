# Phase F4 Architecture Audit: Unified Query & Cross-Domain Intelligence

## 1. Current Scientific Query Flow
**Endpoint:** `POST /ask` and `POST /chat`
**Execution Service:** `RAGService` (`generation/rag_service.py`)
**Flow:**
1. User submits a query.
2. Query is rewritten via `QueryRewriter` using conversation memory.
3. Relevant scientific chunks are retrieved via `SiblingExpansionHybridSearchService` (Vector + Keyword + RRF).
4. Results are reranked via `Reranker` (Cross-Encoder).
5. Context is built via `ContextBuilder`.
6. Final answer is generated using `LLMService`.

## 2. Current Personal Query Flow
**Endpoint:** `POST /personal/collections/{collection_id}/ask`
**Execution Service:** `PersonalRAGService` (`generation/personal_rag.py`)
**Flow:**
1. Authenticated user provides `collection_id` and query.
2. Access is authorized against the database.
3. Chunks are retrieved from the collection via `VectorSearchService`. (Only `READY` status chunks are returned).
4. Context is built via `PersonalContextBuilder`.
5. Answer is generated using `LLMService`.
6. Answer is validated via `PersonalAnswerValidator` to ensure claims are grounded in personal evidence.

## 3. Existing Router Behavior
**Endpoint:** `POST /router`
**Execution Service:** `RouterService` / `QueryRouter` (`generation/router.py`)
**Behavior:**
- Takes a natural language query and classifies it into `RouteType.SQL`, `RouteType.RAG`, or `RouteType.UNSUPPORTED`.
- It uses a deterministic approach first (regex/keywords), and if ambiguous, falls back to LLM-based structured classification.
- Evaluates intent strictly based on research domain boundaries.

## 4. Authentication Boundary
**Service:** `api/auth.py`
**Mechanism:** 
- JWT Bearer Token validation.
- Endpoints like `/auth/token` distribute JWTs.
- `get_current_user` dependency in `api/app.py` authenticates requests via the `Authorization` header and fetches the `user_id`.

## 5. Personal Collection Authorization
**Mechanism:**
- Found directly inside endpoint handlers (e.g., `api/app.py`'s `ask_personal_question`).
- Verifies collection ownership via SQL: `SELECT id FROM collections WHERE id = %s AND user_id = %s`.
- The `user_id` strictly comes from the authenticated JWT token, preventing Cross-User authorization bypasses.

## 6. Retrieval Interfaces
- **`VectorSearchService`**: Retrieves chunks using cosine distance via pgvector. Used by both Scientific and Personal systems.
- **`KeywordSearchService`**: FTS retrieval over scientific papers.
- **`HybridSearchService` & `SiblingExpansionHybridSearchService`**: Merges keyword and vector searches using Reciprocal Rank Fusion (RRF), with sibling expansion providing context chunks for reranking.

## 7. RAG Interfaces
- **`RAGService`**: Orchestrates scientific retrieval and generation.
- **`PersonalRAGService`**: Orchestrates personal retrieval and generation.
- **`ContextBuilder` & `PersonalContextBuilder`**: Format raw DB tuples/DTOs into string contexts for the LLM.

## 8. Validation Interfaces
- **`PersonalAnswerValidator`**: Uses the LLM to verify if the generated answer is fully supported by the provided personal context, assigning `SUPPORTED`, `UNSUPPORTED`, or `PARTIALLY_SUPPORTED`.
- Current validation focuses primarily on personal documents (E7 validation rules).

## 9. API Architecture
- `api/app.py` manages all endpoints and injects singleton services initialized in the FastAPI `lifespan`.
- Database connections are checked out per request using `pool.connection()`.
- Endpoints are granular: `/ask`, `/chat`, `/sql`, `/router`, `/personal/...`.

## 10. UI Architecture
- Streamlit application under `ui/`.
- Uses a central navigation router (`ui/components/navigation.py`).
- Different capabilities are isolated in tabs: `search.py`, `chat.py`, `ask.py`, `router.py`, `personal.py`, `sql.py`.
- Connects to the API via `PQAIClient`.

## 11. Recommended F4 Integration Point
To achieve a "Unified Query" layer without rewriting existing pipelines:

- **Router**: Extend `generation/router.py` (or create a new `UnifiedRouter`) to classify queries into `SCIENTIFIC`, `PERSONAL`, or `MIXED`. This can safely sit in parallel or extend the existing `QueryRouter` logic.
- **API Endpoint**: Introduce a new `POST /query/unified` endpoint. It accepts a `query` and an optional `collection_id`. It injects the `JWT` authentication dependency.
- **Unified RAG Execution**: Create a `UnifiedRAGService` that:
  - Executes `SCIENTIFIC` routes by deferring to `RAGService`.
  - Executes `PERSONAL` routes by deferring to `PersonalRAGService` (using the user's authorized collection).
  - Executes `MIXED` routes by running both retrievals, combining the context clearly, querying the LLM, and validating the final response against both evidence sources.
- **UI**: Introduce a new "Unified Ask" tab (e.g., `ui/components/unified.py` or modify `ask.py`) that presents a dropdown to select a specific personal collection or "All Collections", calls the new unified API, and renders the mixed evidence with distinct UI elements.

## 12. Components That Should Remain Unchanged
- **DO NOT CHANGE**: 
  - `VectorSearchService` / `KeywordSearchService` / pgvector schema
  - F1 Authentication implementation (`api/auth.py`)
  - F2 / F3 Ingestion Pipelines (`ingestion/`)
  - Existing isolated endpoints (`/ask`, `/personal/collections/{id}/ask`)
  - The exclusive ARC relationship in the database schema.
  - The deterministic SQL translation logic.
