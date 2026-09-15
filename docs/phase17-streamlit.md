# Original PQAI Master Plan — Phase 17: Streamlit UI

## Overview

Phase 17 introduces a modular, interactive Streamlit frontend (`ui/`) for the PQAI application. The UI allows domain users and researchers to interact with the 197-paper Physics & Computer Science corpus without requiring technical knowledge of the underlying backend retrieval pipelines, vector embeddings, or SQL security validators.

---

## Architecture & Decoupling

The Streamlit UI acts **exclusively as a client layer** consuming the FastAPI endpoints via a centralized, synchronous HTTP client (`PQAIClient`).

```
Streamlit UI  (ui/app.py & components)
     │
     ▼
PQAIClient  (ui/api_client.py)
     │
     ▼  HTTP REST / SSE Streaming
FastAPI Application  (http://localhost:8000)
     │
     ▼
Backend Services (VectorSearch, RAG, SQLSecurityValidator, Router)
     │
     ▼
PostgreSQL / Local ONNX Embeddings / LLM
```

- **Zero Direct Database Access**: `ui/` contains zero database connections or SQL query builders.
- **Zero Backend Logic Duplication**: All retrieval, reranking, RAG prompt assembly, and router classification remain inside FastAPI services.
- **Configurable Endpoint**: Configured via `PQAI_API_URL` environment variable (defaults to `http://localhost:8000`).

---

## Features & Workflows

1. **Unified Query Router (`ui/components/router.py`)**:
   - Automatically classifies research queries to `sql`, `rag`, or `unsupported`.
   - Supports explicit `force_route` overrides (`Auto`, `sql`, `rag`, `unsupported`).
   - Displays clean human-readable primary badges (`Route: Research Answer`, `Route: Database Metadata Query`).
   - Placed technical metrics (confidence, source, latency) inside an optional `Advanced details` expander.

2. **Paper Search & Retrieval (`ui/components/search.py`)**:
   - Supports `vector`, `keyword` (FTS), and `hybrid` (RRF) retrieval modes.
   - Configurable `top_k` slider (1 to 100) and Cross-Encoder reranking toggle.

3. **Question Answering / RAG (`ui/components/ask.py`)**:
   - Synchronous RAG answer synthesis with expandable paper citation cards (`arXiv ID`, paper title, chunk index).

4. **Streaming Conversational Chat (`ui/components/chat.py`)**:
   - Multi-turn conversation interface bound to active `session_id`.
   - Real-time token streaming using Server-Sent Events (`POST /chat`).

5. **Database Metadata / NL-to-SQL (`ui/components/sql.py`)**:
   - Translates natural language questions into read-only SQL queries.
   - Displays generated SQL in a read-only code block (`Generated SQL (read-only)`).
   - Renders formatted interactive pandas dataframes (`st.dataframe`).

6. **System Status Sidebar (`ui/components/sidebar.py`)**:
   - Checks `/health` and `/ready` status on load/rerun.
   - Includes a manual `Refresh Status` button.
   - Generates and manages multi-turn `session_id` tokens.

---

## Launch Instructions

### 1. Start FastAPI Backend
```bash
.venv\Scripts\python.exe -m uvicorn api.app:app --host 127.0.0.1 --port 8000
```

### 2. Launch Streamlit UI
```bash
.venv\Scripts\python.exe -m streamlit run ui/app.py
```

---

## Verification & Test Results

- **API Client Unit Tests**: `10/10` passed in `tests/test_ui_api_client.py`.
- **Full Project Regression Test**: `309/309` passed in `tests/`.
- **Live End-to-End Smoke Test**: `6/6` workflows verified operational against running server.
- **Hygiene Checks**: `git diff --check` clean, `pip check` clean.
