# PQAI — Research Intelligence / Scientific Research Assistant with Personal Document Intelligence

## 1. What is PQAI?
PQAI is NOT simply a chatbot. It is a measurable, reproducible, and explainable research intelligence architecture.

It originally started as a system for retrieving and conversing with scientific papers using advanced semantic search. It has now evolved to additionally support Personal Document Intelligence—allowing users to securely upload, process, and query their own private PDF documents alongside the scientific corpus.

## 2. Why PQAI Exists
PQAI exists to demonstrate how to build an end-to-end, multi-domain AI application that relies on factual, grounded evidence rather than pure LLM generation. It serves as an architectural blueprint for hybrid retrieval, Retrieval-Augmented Generation (RAG), Natural Language to SQL (NL-to-SQL), and secure multi-user data isolation.

## 3. Core Capabilities
1. **Scientific Research** over a built-in scientific corpus.
2. **Personal Document Intelligence** over user-uploaded PDFs.
3. **Authentication and Per-User Authorization**.
4. **Reliable and Asynchronous Personal Document Ingestion**.
5. **Unified Querying** across scientific and personal knowledge.
6. **NL-to-SQL** for structured scientific metadata.
7. **Evaluation, Validation, Observability, and Security Controls**.

## 4. High-Level Architecture

```mermaid
flowchart TD
    UI[Streamlit UI]
    API[FastAPI / API]

    UI --> API

    API --> SCI[Scientific Pipeline]
    API --> PERS[Personal Pipeline]
    API --> UNI[Unified Router]

    UNI -->|SCIENTIFIC| SCI
    UNI -->|PERSONAL| PERS
    UNI -->|MIXED| MIX[Scientific + Personal]
    MIX --> SCI
    MIX --> PERS

    SCI --> S_RET[Hybrid/RRF/Rerank Retrieval]
    S_RET --> S_RAG[Scientific RAG]

    PERS --> P_RET[Collection-Scoped Vector Retrieval]
    P_RET --> P_RAG[Personal RAG]
    P_RAG --> P_VAL[Validation]

    S_RAG --> DB[(PostgreSQL + pgvector)]
    P_VAL --> DB
```

Authentication and authorization natively surround the Personal Pipeline to ensure strict multi-tenant isolation.

## 5. Two Knowledge Domains

### Scientific Knowledge
A pre-indexed, global, read-only corpus of scientific papers. It uses advanced hybrid retrieval (Vector + Keyword search combined via Reciprocal Rank Fusion) and Cross-Encoder reranking to find the most relevant abstract chunks.

### Personal Knowledge
A dynamic, user-specific, private corpus consisting of uploaded PDFs. It organizes documents into isolated collections and uses strict collection-scoped vector retrieval.

## 6. Scientific Research Pipeline
The scientific pipeline focuses on maximum recall and precision across a broad corpus.
It ingests metadata and abstract chunks. Queries are processed through Vector and Keyword searches, merged via RRF, reranked for precision, and passed to an LLM to generate a grounded answer with explicit citations to the original paper and chunk.

## 7. Personal Document Pipeline
The personal pipeline focuses on secure, private document ingestion.
Users upload PDFs which are asynchronously processed (text extraction, page-aware chunking, vector embedding). Queries are strictly scoped to the user's active collection via explicit PostgreSQL `WHERE collection_id = %s` clauses. The LLM's answer is additionally passed through an explicit Validation step to flag unsupported claims.

## 8. Unified Query Architecture
F4 introduced the Unified Query Router to bridge the gap between scientific and personal knowledge. When a user asks a question via the Unified UI, an LLM router strictly categorizes the intent into `SCIENTIFIC`, `PERSONAL`, or `MIXED`. The system then dynamically fetches evidence from the relevant domains, merges it into a single context, and generates a unified answer with domain-separated source citations.

## 9. UI Pages and What Each One Does

| UI Page | Purpose | Main Backend |
|---------|---------|--------------|
| **Scientific Search** | Find relevant papers/chunks | Vector/Keyword/Hybrid Retrieval |
| **Scientific Chat** | Conversational scientific research | Scientific retrieval + conversational context |
| **Scientific RAG** | Evidence-grounded scientific answers | Scientific RAG |
| **Personal Documents** | Upload/manage/query personal PDFs | Personal API + ingestion + personal RAG |
| **Ask PQAI (Unified)** | Cross-domain querying | F4 Unified Router/RAG |
| **SQL Explorer** | Natural-language structured metadata queries | NL-to-SQL + SQL security |
| **Route Explorer** | Inspect original query routing | Query Router |

**Key Distinctions:**
- **Scientific Search ≠ Scientific RAG:** Search returns chunks; RAG generates a natural language answer.
- **Scientific RAG ≠ Scientific Chat:** Chat retains multi-turn memory.
- **SQL Explorer ≠ RAG:** SQL translates questions into database queries to count or aggregate metadata (e.g., "How many papers...").
- **Personal RAG ≠ Scientific RAG:** Personal RAG uses collection-scoped retrieval and requires user authentication.
- **Route Explorer ≠ Ask PQAI Unified:** Route Explorer strictly inspects the *original scientific* router (Research Answer vs Database Metadata Query) and does NOT handle personal routing. Ask PQAI Unified is the F4 cross-domain router (SCIENTIFIC / PERSONAL / MIXED).

## 10. Phase 0–19 — Original Scientific System
The original foundation of PQAI.
- **Phase 0 (Foundation) / Phase 1 (Database Architecture) / Phase 2 (Dataset & Ingestion):** Established the core Python structure, PostgreSQL schema, and ingested the ArXiv dataset.
- **Phase 3 (Chunking & Embeddings) / Phase 4 (Vector Retrieval):** Split text into semantic chunks and implemented `pgvector` similarity search.
- **Phase 5 (Keyword Retrieval) / Phase 6 (Hybrid/RRF) / Phase 7 (Re-ranking):** Added full-text search, fused vector and keyword scores via RRF, and introduced Cross-Encoder reranking for supreme accuracy.
- **Phase 8 (Retrieval Evaluation) / Phase 9 (Embedding Experiments):** Established quantitative metrics (Recall, MRR).
- **Phase 10 (RAG) / Phase 11 (RAG Evaluation):** Built the ContextBuilder and measured LLM-as-a-judge correctness.
- **Phase 12 (NL-to-SQL) / Phase 13 (SQL Security) / Phase 14 (NL-to-SQL Evaluation):** Allowed natural language querying of the structured metadata tables under strict read-only execution security.
- **Phase 15 (Query Router):** Intelligently routed scientific queries to RAG vs NL-to-SQL.
- **Phase 16 (FastAPI) / Phase 17 (Streamlit UI):** Exposed the system through a modern REST API and frontend UI.
- **Phase 18 (Testing & Observability) / Phase 19 (Final Evaluation & Documentation):** Added Prometheus, OpenTelemetry, and rigorous system evaluation.

## 11. Extension E1–E10 — Personal Document Intelligence
The first major evolution adding private data capability.
- **WHY:** Scientific knowledge is static; users needed to query their own private documents securely.
- **WHAT:** A parallel pipeline for PDF ingestion, multi-tenant databases, and scoped retrieval.
- **HOW:**
  - **E1 (Multi-Tenant DB):** Added `users`, `collections`, and `documents` tables.
  - **E2 (PDF Ingestion) / E3 (Page-Aware Chunking):** Handled parsing arbitrary PDFs and chunking them while retaining page numbers.
  - **E4 (Personal Embeddings) / E5 (Personal Vector Retrieval):** Generated embeddings and strictly scoped retrieval queries (`WHERE document_id IN (...)`).
  - **E6 (Personal RAG) / E7 (Answer Validation):** Generated answers and explicitly validated them against the context to prevent hallucinations.
  - **E8 (Personal Eval) / E9 (API) / E10 (UI):** Evaluated the pipeline, exposed it via FastAPI, and built the personal document management Streamlit tab.
- **GAIN:** Allowed users to securely upload and chat with their own PDFs.
- **IMPORTANT DETAILS:** Scientific retrieval uses Vector + Keyword + RRF + Reranking. Personal retrieval intentionally differs, relying purely on Collection-scoped Vector Retrieval + Personal RAG + Validation. A chunk belongs exclusively to a `paper_id` OR a `document_id`.

## 12. F1–F4 — Security, Reliability, Async Processing and Unified Query
The final phases to productionize the architecture.

| Phase | Problem | Solution | Result |
|------|---------|----------|--------|
| **F1** | No real user identity | JWT authentication + authorization | Secure personal access |
| **F2** | Fragile ingestion state | Processing state + owner/recovery | Reliable ingestion |
| **F3** | Upload request blocking | Background processing + polling | Responsive upload |
| **F4** | Scientific/personal systems separated | Unified router + mixed retrieval | Cross-domain intelligence |

These phases systematically transform PQAI from a local script into a robust multi-user web application.

## 13. Database Architecture
PostgreSQL with `pgvector`.
- **Scientific:** `papers`, `authors`, `paper_authors`, `categories`.
- **Personal:** `users`, `collections`, `documents`.
- **Shared:** `chunks`, `chunk_embeddings`.

**Exclusive Arc Relationship:** A chunk represents text. It must belong to exactly one domain. Therefore, in the `chunks` table, `paper_id XOR document_id` is enforced.
- Scientific chunks have `paper_id != NULL` and `document_id = NULL`.
- Personal chunks have `document_id != NULL` and `paper_id = NULL`.

## 14. Retrieval Architecture
- **Scientific retrieval:**
  Query → Embedding → Vector Search AND Keyword Search → Reciprocal Rank Fusion (RRF) → Cross-Encoder Reranking → Top Evidence.
- **Personal retrieval:**
  Query → Embedding → Collection-scoped Vector Search (`WHERE d.collection_id = %s`) → Top Evidence.

The scientific pipeline is optimized for maximum discovery across a vast corpus. The personal pipeline prioritizes strict security isolation and speed.

## 15. RAG Architecture
- **Scientific RAG:** Question → Scientific Retrieval → Context Builder → LLM → Answer + Sources.
- **Personal RAG:** Question → Collection-scoped Retrieval → Personal Context Builder → LLM → Answer → **Personal Validation** → Sources.
- **Unified RAG:** Question → Unified Router → Scientific/Personal/Mixed retrieval → Context → LLM → Unified Validation → Answer + Domain-separated sources.

## 16. NL-to-SQL and SQL Security
For structured metadata questions (e.g. "How many physics papers are there?"), the NL-to-SQL engine generates SQL statements.
**Security:**
- Strictly `SELECT`-only.
- Binds to an explicitly allowlisted set of tables (`papers`, `authors`, etc.).
- Enforces an absolute `LIMIT`.
- Executes within a heavily restricted, read-only PostgreSQL role.
- Includes a hard timeout to prevent query-based DOS attacks.
It is NOT a replacement for semantic chunk retrieval; it is strictly for structured metadata.

## 17. Authentication and Authorization (F1)
- **Authentication:** "Who are you?" (JWT, bcrypt password hashing, login token generation).
- **Authorization:** "What are you allowed to access?" (Every personal API endpoint strictly checks `user_id` against the JWT to verify collection ownership).
- Having a `collection_id` is insufficient to bypass authorization. The database strictly evaluates `WHERE id = collection_id AND user_id = current_user`.
- **Note:** This is Application-Level authorization, not PostgreSQL Row-Level Security (RLS).

## 18. Document Ingestion and Reliability (F2 & F3)
PDF processing (embedding generation) is heavy and prone to failure.
- **F2 (Reliability):** Introduced a strict State Machine (`PROCESSING`, `READY`, `FAILED`), an `owner_token` to handle concurrency, duplicate upload detection (409 Conflict), streaming file uploads to prevent RAM exhaustion, and stale process recovery.
- **F3 (Asynchronous):** De-coupled ingestion from the HTTP request cycle using FastAPI `BackgroundTasks`. The API returns `202 Accepted` immediately, and processing completes in the background while the UI polls for `READY`.
*Note: FastAPI BackgroundTasks is a lightweight local queue, not a durable distributed queue (like Celery).*

## 19. Validation and Groundedness (E7)
Personal RAG answers undergo an explicit Validation step to check if the generated answer is supported by the retrieved evidence.
States: `SUPPORTED`, `UNSUPPORTED`, `INSUFFICIENT_EVIDENCE`, `VALIDATION_UNAVAILABLE`.
- It checks whether the answer is grounded in the text.
- It does **NOT** prove universal truth or guarantee zero hallucinations.
- An `UNSUPPORTED` flag is a useful user-facing warning, not a system crash.

## 20. Evaluation and Testing
PQAI relies on mathematical evaluation rather than vibes.
- Retrieval Recall@1/@5/@10, MRR, Latency tracking.
- RAG correctness and faithfulness (LLM-as-a-judge).
- **Limitation:** The E8 Personal Evaluation was constructed with static/mock evaluator scaffolding. Its reported static benchmark metrics should not be presented as dynamic, production-verified benchmark results. Do not fabricate an overall "PQAI accuracy" number.

## 21. Observability
- **Prometheus metrics:** Exposes operational health (`pqai_requests_total`, `pqai_request_duration_seconds`).
- **OpenTelemetry:** Distributed tracing to visualize exact latency bottlenecks.
- **MLflow:** Tracks evaluation scores mathematically across different experiment runs.
*Note: Personal document chunk content is deliberately obfuscated/excluded from telemetry to protect user privacy.*

## 22. UI / User Workflows
See Section 9 for a breakdown of the Streamlit pages.

## 23. API Endpoints
The backend exposes robust FastAPI routes:
- `POST /auth/register` & `POST /auth/token`
- `POST /personal/collections` & `GET /personal/collections`
- `POST /personal/collections/{id}/documents` (Upload - returns 202)
- `GET /personal/collections/{id}/documents`
- `POST /personal/collections/{id}/ask` (Personal RAG)
- `POST /search` (Scientific Retrieval)
- `POST /rag/ask` (Scientific RAG)
- `POST /query/unified` (F4 Cross-Domain Unified RAG)
- `POST /query/nl2sql`
- `GET /health` & `/metrics`

## 24. Project Structure
- `api/` — FastAPI routes and schemas.
- `db/` — Database migrations and schema definitions.
- `ingestion/` — arXiv and personal PDF parsing pipelines.
- `generation/` — RAG pipelines, LLM interfaces, Routers.
- `retrieval/` — Search mechanisms (Vector, Keyword, Hybrid, Cross-Encoder).
- `evaluation/` — Metrics and benchmarking.
- `tests/` — Comprehensive pytest suite.
- `telemetry/` — Prometheus and OpenTelemetry config.
- `ui/` — Streamlit frontend application.

## 25. Installation / Local Development
**Prerequisites:** Windows PowerShell, Python 3.11+, Docker, OpenRouter API Key.
```powershell
# 1. Clone repository
git clone https://github.com/Cassion478/PQAI.git
cd PQAI

# 2. Create and activate venv
python -m venv .venv
.venv\Scripts\Activate.ps1

# 3. Install requirements
pip install -r requirements.txt

# 4. Configure .env
cp .env.example .env
# IMPORTANT: Edit .env to set your OPENROUTER_API_KEY and a secure JWT_SECRET_KEY.

# 5. Start PostgreSQL/pgvector dependency
docker compose up -d

# 6. Run database migrations (if required via ingestion scripts)
```

## 26. How to Run PQAI
You must run both the backend and frontend simultaneously.
**Terminal 1 (Backend):**
```powershell
.venv\Scripts\Activate.ps1
$env:JWT_SECRET_KEY="your-jwt-secret-here"
python -m uvicorn api.app:app --host 127.0.0.1 --port 8000
```
**Terminal 2 (Frontend):**
```powershell
.venv\Scripts\Activate.ps1
python -m streamlit run ui/app.py
```

## 27. Demo Workflow (5-Minute PQAI Demo)
1. **Login/Register:** Proves JWT authentication works.
2. **Scientific Search:** Proves Hybrid+Reranking vector search over the public corpus.
3. **Scientific RAG:** Proves context-grounded scientific answering.
4. **Scientific Chat:** Proves multi-turn memory.
5. **Create Personal Collection & Upload PDF:** Proves collection isolation and asynchronous ingestion (HTTP 202).
6. **Wait for READY:** Proves the background worker extracts, chunks, and embeds the PDF reliably.
7. **Ask Personal RAG question:** Proves collection-scoped retrieval and validation mechanisms.
8. **Open Ask PQAI Unified:** Proves F4 Cross-Domain Intelligence.
   - Scientific query → Routes to SCIENTIFIC.
   - Personal query → Routes to PERSONAL.
   - Combined query → Routes to MIXED (fuses both domains into one answer).
9. **SQL Explorer:** Proves secure NL-to-SQL conversion against metadata.
10. **Logout:** Proves session clearance.

## 28. Known Limitations
- Local deployment currently requires manual PostgreSQL/environment setup.
- Streamlit uses `session_state` authentication rather than persistent browser cookies.
- FastAPI `BackgroundTasks` is not a durable distributed queue (like Celery/Redis).
- Personal ingestion chunking/embedding is synchronous within the background worker itself.
- Personal retrieval currently relies purely on vector search, rather than the scientific hybrid/RRF/reranked approach.
- No OCR (Optical Character Recognition) for image-heavy PDFs.
- No persistent personal chat history.
- PostgreSQL Row-Level Security (RLS) is not implemented (authorization is application-level).
- The E8 personal evaluation framework possesses static/mock evaluator limitations.
- LLM-dependent behavior remains probabilistic and subject to external provider latency/limits.
- Current scientific corpus size is limited to a demonstration subset.
- No production-scale multi-user load testing has been performed.

## 29. Security Limitations
- **Implemented:** JWT Authentication, Application-level Collection Authorization, Password Hashing, Cross-user isolation, Document Trust Boundaries, SQL Read-Only Execution.
- **Deferred/Future:** PostgreSQL RLS, durable job queues, persistent authenticated chat history, robust prompt-injection sanitizers.

## 30. Performance Limitations
- Cross-Encoder reranking introduces noticeable latency.
- Generating embeddings dynamically within the backend can stall on CPU-only hardware.
- LLM generation speed is bound to the OpenRouter/API provider.

## 31. Future Work
- Hardened distributed ingestion queues.
- OCR support.
- Persistent session cookie management.
- Hybrid/RRF personal retrieval.

## 32. Complete Development Roadmap
**Original System:**
Phase 0 → 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9 → 10 → 11 → 12 → 13 → 14 → 15 → 16 → 17 → 18 → 19 [COMPLETED]

**Personal Extension:**
E1 → E2 → E3 → E4 → E5 → E6 → E7 → E8 → E9 → E10 [COMPLETED]

**Security, Reliability & Unification:**
F1 → F2 → F3 → F4 [COMPLETED]

*F4 marks the final development phase of PQAI 2.0.*