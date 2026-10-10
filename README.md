# PQAI — Research Intelligence / Scientific Research Assistant with Personal Document Intelligence



## 1. What is PQAI?
PQAI is NOT simply a chatbot. It is a measurable, reproducible, and explainable research intelligence architecture.

It originally started as a system for retrieving and conversing with scientific papers using advanced semantic search. It has now evolved to additionally support Personal Document Intelligence—allowing users to securely upload, process, and query their own private PDF documents alongside the scientific corpus.

## 2. Why PQAI Exists
PQAI exists to demonstrate how to build an end-to-end, multi-domain AI application that relies on factual, grounded evidence rather than pure LLM generation. It serves as an architectural blueprint for hybrid retrieval, Retrieval-Augmented Generation (RAG), Natural Language to SQL (NL-to-SQL), and secure multi-user data isolation.

## 3. Quick Start ⭐
Run the following commands in two separate Windows PowerShell terminals to launch the local development application.

**Terminal 1 (Backend API):**
```powershell
.\.venv\Scripts\Activate.ps1
$env:JWT_SECRET_KEY="your-secure-local-secret"
python -m uvicorn api.app:app --host 127.0.0.1 --port 8000
```

**Terminal 2 (Frontend UI):**
```powershell
.\.venv\Scripts\Activate.ps1
python -m streamlit run ui/app.py
```

Then open your browser to: [http://localhost:8501](http://localhost:8501)

## 4. Core Capabilities
1. **Scientific Research** over a built-in scientific corpus.
2. **Personal Document Intelligence** over user-uploaded PDFs.
3. **Authentication and Per-User Authorization**.
4. **Reliable and Asynchronous Personal Document Ingestion**.
5. **Unified Querying** across scientific and personal knowledge.
6. **NL-to-SQL** for structured scientific metadata.
7. **Evaluation, Validation, Observability, and Security Controls**.

## 5. High-Level Architecture
The following diagram demonstrates the core request lifecycle:

```mermaid
flowchart TD
    USER[USER]
    UI[Streamlit UI]
    API[FastAPI / API]

    USER --> UI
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

    DB --> EV[Retrieved Evidence]
    EV --> LLM[LLM Context Generation]
    LLM --> VAL[Final Validation]
    VAL --> ANS[Final Answer + Domain Sources]
```

## 6. Three Knowledge Modes

| Feature | Scientific | Personal | Unified |
| --- | --- | --- | --- |
| **Data** | Public scientific corpus | User PDFs | Both |
| **Authentication** | Not required for public corpus | Required | Required for personal data |
| **Vector search** | ✅ | ✅ | ✅ |
| **Keyword search** | ✅ | ❌ | Scientific side |
| **RRF** | ✅ | ❌ | Scientific side |
| **Cross-encoder** | ✅ | ❌ | Scientific side |
| **Collection isolation** | N/A | ✅ | ✅ |
| **RAG** | ✅ | ✅ | ✅ |
| **Validation** | Scientific RAG | Personal validation | Unified validation |
| **SQL** | ✅ | ❌ | Scientific metadata |
| **Sources** | Scientific papers | PDF/page sources | Both |

## 7. Scientific Pipeline
The scientific pipeline focuses on maximum recall and precision across a broad corpus.
It ingests metadata and abstract chunks. Queries are processed through Vector and Keyword searches, merged via RRF, reranked to improve retrieval precision, and passed to an LLM to generate a grounded answer with explicit citations to the original paper and chunk.

## 8. Personal Pipeline
The personal pipeline focuses on secure, private document ingestion.
Users upload PDFs which are asynchronously processed. Queries are strictly collection-scoped retrieval through the document's collection (`WHERE d.collection_id = %s`), with optional document-level filtering. The LLM's answer is additionally passed through an explicit Validation step to flag unsupported claims.

### Personal PDF Lifecycle
```mermaid
flowchart TD
    UPLOAD[PDF Upload]
    ACCEPT[HTTP 202 Accepted]
    PROC[PROCESSING]

    subgraph ProcessingSteps [Async Background Worker]
        VAL[PDF Validation]
        EXTR[Text Extraction]
        CHUNK[Page-aware Chunking]
        EMB[Embedding Generation]
        IDX[Database Indexing]

        VAL --> EXTR --> CHUNK --> EMB --> IDX
    end

    READY[READY]
    FAIL[FAILED]
    REC[Retry / Recovery]

    RET[Collection-scoped Retrieval]
    RAG[Personal RAG]
    VALID[Validation]
    ANS[Answer + Sources]

    UPLOAD --> ACCEPT
    ACCEPT --> PROC
    PROC --> ProcessingSteps

    ProcessingSteps -->|success| READY
    ProcessingSteps -->|failure| FAIL

    FAIL --> REC
    REC --> PROC

    READY --> RET
    RET --> RAG
    RAG --> VALID
    VALID --> ANS
```

## 9. Unified Pipeline
F4 introduced the Unified Query Router to bridge the gap between scientific and personal knowledge. When a user asks a question via the Unified UI, an LLM router strictly categorizes the intent into `SCIENTIFIC`, `PERSONAL`, or `MIXED`. The system then dynamically fetches evidence from the relevant domains, merges it into a single context, and generates a unified answer with domain-separated source citations.

## 10. UI Pages
| UI Page | Purpose | Main Backend |
|---------|---------|--------------|
| **Scientific Search** | Find relevant papers/chunks | Vector/Keyword/Hybrid Retrieval |
| **Scientific Chat** | Conversational scientific research | Scientific retrieval + conversational context |
| **Scientific RAG** | Evidence-grounded scientific answers | Scientific RAG |
| **Personal Documents** | Upload/manage/query personal PDFs | Personal API + ingestion + personal RAG |
| **Ask PQAI (Unified)** | Cross-domain querying | F4 Unified Router/RAG |
| **SQL Explorer** | Natural-language structured metadata queries | NL-to-SQL + SQL security |
| **Route Explorer** | Inspect original query routing | Query Router |

## 11. Which Feature Should I Use? ⭐

| I want to... | Use |
|---|---|
| Find relevant scientific papers | **Scientific Search** |
| Ask a single scientific question | **Scientific RAG** |
| Have a multi-turn research conversation | **Scientific Chat** |
| Upload and question my own PDFs | **Personal Documents** |
| Ask questions across my PDFs and scientific papers | **Ask PQAI (Unified)** |
| Count/filter/group scientific metadata | **SQL Explorer** |
| Understand how the original scientific router classified a query | **Route Explorer** |

**Crucial Distinction:** Route Explorer strictly inspects the *original scientific* router (Research Answer vs Database Metadata Query) and does NOT handle personal routing. Ask PQAI Unified is the F4 cross-domain router (SCIENTIFIC / PERSONAL / MIXED).

## 12. Phase 0–19 — Original Scientific System
The original foundation of PQAI.
- **Phase 0 (Foundation) / Phase 1 (Database) / Phase 2 (Ingestion):** Core Python, PostgreSQL schema, ArXiv dataset.
- **Phase 3 (Chunking) / Phase 4 (Vector):** Semantic chunks and `pgvector` similarity search.
- **Phase 5 (Keyword) / Phase 6 (Hybrid/RRF) / Phase 7 (Re-ranking):** Full-text search, RRF fusion, Cross-Encoder reranking.
- **Phase 8 (Retrieval Eval) / Phase 9 (Experiments):** Quantitative metrics (Recall, MRR).
- **Phase 10 (RAG) / Phase 11 (RAG Eval):** LLM-as-a-judge correctness.
- **Phase 12 (NL-to-SQL) / Phase 13 (SQL Security) / Phase 14 (NL-to-SQL Eval):** Natural language metadata querying.
- **Phase 15 (Query Router):** Intelligently routed scientific queries to RAG vs NL-to-SQL.
- **Phase 16 (FastAPI) / Phase 17 (Streamlit):** REST API and frontend UI.
- **Phase 18 (Observability) / Phase 19 (Final Evaluation):** Prometheus, OpenTelemetry, rigorous system evaluation.

## 13. Extension E1–E10 — Personal Document Intelligence
The first major evolution adding private data capability.
- **WHY:** Users needed to query their own private documents securely.
- **WHAT:** A parallel pipeline for PDF ingestion, multi-tenant databases, and scoped retrieval.
- **HOW:** Multi-Tenant DB (E1), PDF Ingestion & Page-Aware Chunking (E2/E3), Personal Embeddings & Collection-Scoped Retrieval (E4/E5), Personal RAG & Answer Validation (E6/E7), Evaluation, API, and UI (E8/E9/E10).
- **IMPORTANT DETAILS:** Personal retrieval intentionally differs from scientific, relying purely on Collection-scoped Vector Retrieval (`WHERE d.collection_id = %s`) + Personal RAG + Validation. A chunk belongs exclusively to a `paper_id` OR a `document_id`.

## 14. F1–F4 — Security, Reliability, Async Processing and Unified Query ⭐

### F1 — Authentication & Authorization
**Problem:** Personal documents existed, but there was no real user identity.
**Implemented:**
- User registration and Password hashing with bcrypt
- JWT authentication
- Authenticated API requests
- Collection ownership checks
- Cross-user isolation
- Logout/session clearing

### F2 — Ingestion Reliability
**Problem:** PDF processing could fail after the document was created, leaving orphaned data.
**Implemented:**
- `PROCESSING` / `READY` / `FAILED` state machine
- Processing owner token and Concurrency/Duplicate detection (409 Conflict)
- Stale processing recovery and Safe retry behavior
- Streaming uploads
- `READY` completeness verification

### F3 — Asynchronous Ingestion
**Problem:** PDF parsing and ONNX embedding blocked the HTTP upload request, degrading UI performance.
**Implemented:**
- `HTTP 202 Accepted` immediately returned
- FastAPI `BackgroundTasks` in-process execution
- Temporary-file processing and background cleanup
- UI polling and frontend processing status display

### F4 — Unified Query
**Problem:** Scientific and personal intelligence existed as completely siloed workflows.
**Implemented:**
- `SCIENTIFIC` routing
- `PERSONAL` routing
- `MIXED` routing
- Cross-domain context construction
- Domain-separated sources
- Unified validation

## 15. Database Architecture
PostgreSQL with `pgvector`.
- **Scientific:** `papers`, `authors`, `paper_authors`, `categories`.
- **Personal:** `users`, `collections`, `documents`.
- **Shared:** `chunks`, `chunk_embeddings`.

**Exclusive Arc Relationship:** A chunk represents text. It must belong to exactly one domain. In the `chunks` table, `paper_id XOR document_id` is enforced.

## 16. Retrieval Architecture
- **Scientific retrieval:** Query → Embedding → Vector Search AND Keyword Search → Reciprocal Rank Fusion (RRF) → Cross-Encoder Reranking → Top Evidence.
- **Personal retrieval:** Query → Embedding → strictly collection-scoped retrieval through the document's collection (`WHERE d.collection_id = %s`), with optional document-level filtering → Top Evidence.

## 17. RAG Architecture
- **Scientific RAG:** Question → Scientific Retrieval → Context Builder → LLM → Answer + Sources.
- **Personal RAG:** Question → Collection-scoped Retrieval → Personal Context Builder → LLM → Answer → **Personal Validation** → Sources.
- **Unified RAG:** Question → Unified Router → Scientific/Personal/Mixed retrieval → Context → LLM → Unified Validation → Answer + Domain-separated sources.

## 18. NL-to-SQL and SQL Security
For structured metadata questions (e.g. "How many physics papers are there?"), the NL-to-SQL engine generates SQL statements.
**Security:**
- Strictly `SELECT`-only.
- Binds to an explicitly allowlisted set of tables (`papers`, `authors`, etc.).
- Enforces an absolute `LIMIT` and hard timeout.
- Executes within a heavily restricted, read-only PostgreSQL role.

## 19. Authentication and Authorization
- **Authentication:** "Who are you?" (JWT, bcrypt).
- **Authorization:** "What are you allowed to access?" (Every personal API endpoint checks `user_id` against the JWT).

## 20. Ingestion Reliability
PDF processing is prone to failure.

**F2** introduced reliable ingestion state management through `PROCESSING`, `READY`, and `FAILED` states, an `owner_token`, duplicate detection, stale-process recovery, streaming uploads, and completeness verification.

**F3** then decoupled ingestion from the HTTP request cycle using FastAPI `BackgroundTasks`, returning `202 Accepted` while the UI polls for processing completion.

## 21. Validation
Personal RAG answers undergo an explicit Validation step (`SUPPORTED`, `UNSUPPORTED`, `INSUFFICIENT_EVIDENCE`). It checks whether the answer is grounded in the text. It does **NOT** prove universal truth or guarantee zero hallucinations.

## 22. Evaluation and Testing
- Retrieval Recall@1/@5/@10, MRR, Latency tracking.
- RAG correctness and faithfulness (LLM-as-a-judge).
- **Limitation:** The E8 Personal Evaluation was constructed with static/mock evaluator scaffolding. Its reported static benchmark metrics should not be presented as dynamic, production-verified benchmark results. Do not fabricate an overall "PQAI accuracy" number.

## 23. Observability
- **Prometheus metrics:** Exposes operational health (`pqai_requests_total`).
- **OpenTelemetry:** Distributed tracing to visualize bottlenecks.
- **MLflow:** Tracks evaluation scores.
*Note: Personal document chunk content is deliberately obfuscated/excluded from telemetry to protect user privacy.*

## 24. Security Model
```mermaid
flowchart TD
    JWT[JWT]
    USER[Current User]
    COL[Collection Ownership Check]
    DOC[Documents]
    REJ[Reject Unauthorized]
    CHK[Chunks]
    RET[Vector Retrieval]
    ANS[Personal Answer]

    JWT --> USER
    USER --> COL
    COL --> DOC
    COL --> REJ
    DOC --> CHK
    CHK --> RET
    RET --> ANS
```
**Core Concept:** `collection_id` alone ≠ authorization. The database strictly evaluates `WHERE id = collection_id AND user_id = current_user`.

## 25. API Endpoints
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

## 26. Project Structure
- `api/` — FastAPI routes and schemas.
- `db/` — Database migrations and schema definitions.
- `ingestion/` — arXiv and personal PDF parsing pipelines.
- `generation/` — RAG pipelines, LLM interfaces, Routers.
- `retrieval/` — Search mechanisms (Vector, Keyword, Hybrid, Cross-Encoder).
- `evaluation/` — Metrics and benchmarking.
- `tests/` — Comprehensive pytest suite.
- `telemetry/` — Prometheus and OpenTelemetry config.
- `ui/` — Streamlit frontend application.

## 27. Installation
**Prerequisites:** Windows PowerShell, Python 3.11+, Docker, OpenRouter API Key.
```powershell
git clone https://github.com/Cassion478/PQAI.git
cd PQAI
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env
# Edit .env to set OPENROUTER_API_KEY and JWT_SECRET_KEY
docker compose up -d
```

## 28. Running PQAI
**Terminal 1 (Backend):**
```powershell
.\.venv\Scripts\Activate.ps1
$env:JWT_SECRET_KEY="your-secure-local-secret"
python -m uvicorn api.app:app --host 127.0.0.1 --port 8000
```
**Terminal 2 (Frontend):**
```powershell
.\.venv\Scripts\Activate.ps1
python -m streamlit run ui/app.py
```

## 29. Demo Workflow (5-Minute PQAI Demo)
1. **Login/Register:** Proves JWT authentication works.
2. **Scientific Search:** Proves Hybrid+Reranking vector search over the public corpus.
3. **Scientific RAG:** Proves context-grounded scientific answering.
4. **Scientific Chat:** Proves multi-turn memory.
5. **Create Personal Collection & Upload PDF:** Proves collection isolation and asynchronous ingestion (HTTP 202).
6. **Wait for READY:** Proves the background worker extracts, chunks, and embeds the PDF reliably.
7. **Ask Personal RAG question:** Proves collection-scoped retrieval and validation mechanisms.
8. **Open Ask PQAI Unified:** Proves F4 Cross-Domain Intelligence (Scientific/Personal/Mixed).
9. **SQL Explorer:** Proves secure NL-to-SQL conversion against metadata.
10. **Logout:** Proves session clearance.

## 30. System Verification Status ⭐
PQAI 2.0 has completed its local end-to-end verification.

### Automated Verification
| Area | Result |
|---|---|
| Full pytest suite | **432 passed** |
| Skipped | **1** |
| Warnings | **11** |
| Authentication tests | Passed |
| Personal API tests | Passed |
| F2 ingestion reliability | Passed |
| F3 async ingestion | Passed |
| Personal UI tests | Passed |
| F4 unified query tests | Passed |

*(The complete regression suite was executed after the final F1–F4/UI fixes. No benchmark numbers are fabricated).*

### Manual UI Verification
The following workflows were manually tested:
- Login / registration
- Logout
- Scientific Search
- Scientific Chat
- Scientific RAG
- Personal document upload
- Personal RAG
- Collection isolation
- Unified Scientific queries
- Unified Personal queries
- Unified Mixed queries
- SQL Explorer
- Route Explorer

## 31. Troubleshooting ⭐
**Streamlit launcher error:** If `streamlit run ui/app.py` points to an old Python installation:
```powershell
.\.venv\Scripts\Activate.ps1
python -m streamlit run ui/app.py
```
This ensures Streamlit runs from the active virtual environment.

**JWT_SECRET_KEY missing:** Set it before starting FastAPI:
```powershell
$env:JWT_SECRET_KEY="your-secure-local-secret"
python -m uvicorn api.app:app --host 127.0.0.1 --port 8000
```

**Backend and frontend:** Both must be running simultaneously!
- FastAPI → http://127.0.0.1:8000
- Streamlit → http://localhost:8501

## 32. Architecture Decisions
- **Why PostgreSQL + pgvector?** Provides relational metadata, transactional guarantees, and vector similarity search in one database.
- **Why personal retrieval is not hybrid?** The personal MVP prioritizes strict collection isolation and predictable retrieval. Scientific retrieval requires broader corpus discovery, so it uses vector + keyword + RRF + reranking.
- **Why BackgroundTasks instead of Celery?** PQAI 2.0 intentionally avoids introducing distributed infrastructure during the local MVP. F2 stale recovery provides recovery semantics for interrupted processing. (It is an in-process background execution mechanism, not a durable queue).
- **Why application-level authorization instead of RLS?** The project currently has authenticated application-level ownership checks. PostgreSQL RLS is explicitly deferred.
- **Why NL-to-SQL instead of using RAG for counts?** Questions such as "How many papers are in the database?" are structured database questions. SQL provides deterministic aggregation instead of asking an LLM to infer counts from retrieved semantic text.

## 33. Known Limitations
- No OCR (Optical Character Recognition) for image-heavy PDFs.
- No persistent personal chat history.
- No PostgreSQL RLS (authorization is application-level).
- Personal retrieval is vector-only.
- FastAPI `BackgroundTasks` is not a durable job queue.
- No production-scale multi-user load testing has been performed.
- The E8 personal evaluation framework possesses static/mock evaluator limitations.

## 34. Production Deployment Readiness ⭐
PQAI 2.0 has a verified AWS ECS Fargate on-demand deployment for evaluations.

### AWS ECS Fargate On-Demand Demo
To demonstrate the full API securely while avoiding 24/7 Fargate costs:
1. Ensure the Streamlit frontend is running.
2. In ssm-policy.json, replace ACCOUNT_ID with your AWS Account ID, and apply the IAM roles.
3. The AWS ECS task uses an `ngrok` sidecar container to tunnel `localhost:8000` to a static ngrok domain, which Streamlit connects to.
4. Start the backend: Run `.\run-task.ps1` to spin up a single Fargate task (Charges apply for 2-vCPU/4GB Fargate compute and public IPv4 allocation while running).
5. The ngrok URL will become active within ~60 seconds.
6. When the evaluation is finished, **STOP THE TASK** to prevent budget drain:
   `aws ecs stop-task --cluster pqai-cluster --task <task_arn>`

**Limitations of this deployment:**
- The ngrok tunnel is temporary. When the task is stopped, the Streamlit frontend will fail to connect.
- No permanent Application Load Balancer is provisioned (to avoid fixed hourly infrastructure costs).

Before production deployment, the following work remains:
- Production PostgreSQL/pgvector hosting
- Production secret management
- HTTPS and Production CORS configuration
- Persistent file/object storage
- Durable background processing (Celery/Redis)
- Production authentication/session strategy
- Database backups
- Monitoring and alerting
- Load testing and Rate limiting
- Deployment-specific environment configuration

## 35. Complete Roadmap
PQAI 2.0 Status:
- **Phase 0–19:** COMPLETE
- **E1–E10:** COMPLETE
- **F1–F4:** COMPLETE
- **Local automated regression:** 432 passed, 1 skipped
- **Manual local UI verification:** COMPLETE
- **Production deployment:** NOT STARTED

*F4 marks the final feature-development phase of PQAI 2.0. Production deployment and infrastructure hardening are separate next steps.*


## 36. License
This project is licensed under the [MIT License](LICENSE).
