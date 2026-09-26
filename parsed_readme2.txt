# PaperQuery AI (PQAI)

PaperQuery AI (PQAI) is a production-grade, measurable AI research assistant. PQAI now supports two related workflows:

1. **Scientific research** over a built-in curated corpus of Physics and Computer Science papers.
2. **User-uploaded personal document collections** for isolated, private querying.

Unlike a simple chatbot that relies solely on its pre-trained memory (which often leads to hallucinations), PQAI is built on a **Retrieval-Augmented Generation (RAG)** architecture. It actively retrieves facts from a local database, using that exact evidence to answer your questions. They share infrastructure where appropriate while maintaining strict personal/scientific data boundaries.

PQAI integrates multiple advanced techniques:
- **Information Retrieval:** Finding relevant evidence from indexed chunks of scientific abstracts.
- **Semantic & Keyword Search:** Finding concepts by meaning (vectors) and exact lexical matches (keywords).
- **Hybrid Retrieval & Reranking:** Combining search methods and scoring them for high precision.
- **Query Routing:** Automatically deciding if you are asking a content question, a metadata question, or an unsupported question.
- **NL-to-SQL & SQL Security:** Translating natural language metadata questions into safe database queries using structured validation.
- **FastAPI & Streamlit:** Providing a robust backend API and an interactive frontend UI.
- **Evaluation & Observability:** Rigorously measuring the accuracy, latency, and correctness of the entire pipeline.

---

## 🗺️ How can I discover the corpus?

If you don't know what is inside PQAI, you can naturally discover the corpus by starting with structural questions and moving towards deep content questions. A user can discover what is available without already knowing paper titles.

**Practical Workflow:**
```text
    I don't know what is inside PQAI
              ↓
    Ask metadata/discovery questions
              ↓
    Discover categories/authors/papers
              ↓
    Ask topic/content questions
              ↓
    RAG retrieves relevant evidence
              ↓
    Answer + Sources
```

**Step-by-step example:**
1. *"How many papers are in the database?"* (PQAI tells you 195).
2. *"What research categories are represented?"* (PQAI lists cs.AI, quant-ph, etc.).
3. *"Which papers are related to knowledge graphs?"* (PQAI searches the text and lists titles).
4. *"What do these papers say about knowledge graph construction?"* (PQAI reads the relevant abstracts and generates a synthesized answer).

**Current Corpus Facts:**
The corpus is finite and curated. PQAI can only answer from information represented in its database:
- 195 production papers
- 867 authors
- 38 categories
- 351 chunks

*(Earlier development/testing referenced 197 papers before synthetic test-fixture cleanup).*

---

## 🔍 How can I use PQAI if I don't know the papers?

**You do NOT need to know the titles of the papers in the database to ask a question.**

The system is designed so you can ask natural language questions about topics, concepts, methods, and relationships. PQAI will automatically search its indexed corpus to find the relevant papers for you.

You can ask questions based on:
- **Concepts:** *"What is quantum error correction?"*
- **Methods:** *"How is masked language modeling used?"*
- **Paper content:** *"What does the Attention is All You Need paper propose?"*

**⚠️ Important Boundary:** PQAI can only answer from the **currently indexed corpus**. If a paper or topic is not represented in that corpus, the system cannot retrieve evidence for it and will not invent an answer.

---

## 🗣️ How to Ask PQAI Questions

The system intelligently routes your question to the correct engine.

### Example: One RAG Question from Start to Finish

**Question:** *"What methods are used for knowledge graph construction?"*

**Conceptual Pipeline:**
```text
    USER
      ↓
    STREAMLIT
      ↓
    FASTAPI /ask
      ↓
    QUERY ROUTER
      ↓
    RAG
      ↓
    VECTOR RETRIEVAL + KEYWORD RETRIEVAL
      ↓
    RRF
      ↓
    RERANKER
      ↓
    TOP-K (K = 10)
      ↓
    CONTEXT BUILDER
      ↓
    LLM
      ↓
    ANSWER + SOURCES
```

**Stage-by-Stage Explanation:**
- **User:** Asks a natural-language scientific question.
- **Streamlit:** Provides the user-facing interface.
- **FastAPI:** Receives the request through the backend API.
- **Router:** Determines that this is a content/research question requiring RAG.
- **Vector retrieval:** Finds conceptually similar chunks.
- **Keyword retrieval:** Finds chunks containing important exact terms.
- **RRF:** Combines the rankings.
- **Reranker:** Improves the ordering of the retrieved candidates.
- **Top-K:** Keeps the highest-ranked evidence candidates. PQAI currently uses Top-K = 10 in its retrieval configuration (this is a configurable engineering choice and is not universally optimal).
- **Context Builder:** Constructs the evidence context supplied to the LLM.
- **LLM:** Generates an answer using the retrieved evidence. (We do not claim the LLM has access to the entire database, nor does RAG mathematically eliminate hallucinations).
- **Sources:** Shows where the supporting evidence came from.

### Example: One SQL Question from Start to Finish

**Question:** *"How many papers are in the database?"*

**Conceptual Pipeline:**
```text
    USER
      ↓
    STREAMLIT
      ↓
    FASTAPI
      ↓
    QUERY ROUTER
      ↓
    SQL
      ↓
    NL-to-SQL
      ↓
    GENERATED SQL
      ↓
    SQL SECURITY VALIDATOR
      ↓
    PostgreSQL
      ↓
    RESULT
```

**Stage-by-Stage Explanation:**
- **RAG** is designed for questions about indexed paper content (e.g., *"What methods are discussed for knowledge graphs?"*).
- **SQL** is designed for structured metadata/database questions (e.g., *"How many papers are in the database?"*).
- When a structural question is asked, the Router delegates it to the NL-to-SQL engine. An LLM writes the SQL query, which is strictly validated by the Security Validator, executed safely against PostgreSQL, and the numeric result is returned to the user.

### Unsupported Questions
**Example:** *"Tell me a joke."*
**Flow:** Router → Unsupported
The router rejects out-of-domain queries. It will not pretend that the research corpus can answer entertainment, sports, or cooking questions.

---


## 📄 Personal Document Intelligence

The Personal Document Extension (E1–E10) changes PQAI from a system focused only on a predefined scientific corpus into a system that can also process user-provided document collections while reusing the existing retrieval/RAG infrastructure.

### Personal Document Architecture

```text
User
 ↓
Streamlit Personal Documents UI
 ↓
FastAPI
 ↓
Collection
 ↓
PDF Ingestion
 ↓
Page-aware Chunking
 ↓
Embeddings
 ↓
Collection-scoped Vector Retrieval
 ↓
Personal RAG
 ↓
Answer Validation
 ↓
Answer + Sources + Pages + Validation
```

### Features

* **Collections:** Users can create and select collections. Personal documents are uploaded into these collections, enabling collection-scoped access in the current application architecture.
* **PDF Ingestion:** Supports PDF validation, text extraction with PyMuPDF, page-aware extraction, SHA-256 content hashing, and duplicate detection within a collection. Handles encrypted, corrupt, and unsupported PDFs, including image-only/no-extractable-text behavior.
* **Chunking:** Uses deterministic word-based chunking (default target size 300 words, 50-word overlap). It preserves page metadata and maintains document/chunk relationships.
* **Embeddings:** Uses the same `BAAI/bge-small-en-v1.5` model (384 dimensions) and pgvector storage as the scientific pipeline, with batching and idempotency behavior.
* **Retrieval:** Uses personal vector retrieval with strict `collection_id` scoping (and `document_id` filtering where supported). *Note: Personal retrieval currently does NOT use the scientific hybrid/RRF/reranking pipeline.*
* **Personal RAG:** Retrieved chunks become context, preserving source metadata (filename/page information). The LLM generates the answer from retrieved evidence, gracefully handling insufficient evidence.
* **Answer Validation (E7 states):** Validates whether the generated answer is supported by retrieved evidence: `SUPPORTED`, `UNSUPPORTED`, `INSUFFICIENT_EVIDENCE`, `VALIDATION_UNAVAILABLE`. *Validation evaluates grounding within the provided context; it does not prove universal truth or eliminate hallucinations entirely.*
* **Streamlit UI:** Features a Personal Documents navigation tab, collection creation/selection, PDF upload, document listing, upload statistics, personal chat, source display with filename/page information, validation status, and collection-specific UI state/history.
* **API Endpoints:** Implemented endpoints include `/collections` (POST, GET), `/documents` (POST, GET), and personal question answering (via `POST /ask`).
* **Evaluation:** Phase E8 added evaluation coverage for retrieval, collection/document isolation, RAG behavior, citation behavior, validation, and performance/privacy checks. *(Note: The E8 evaluator contains static/mock scaffolding; these figures should not be interpreted as live dynamic benchmark measurements.)*

### Data Isolation

Personal collections are structurally isolated in the current application architecture:
* Collections belong to users in the database model.
* Personal documents are associated with collections.
* Personal chunks use `document_id`, while scientific chunks use `paper_id`.
* The shared `chunks` table uses the Exclusive Arc constraint so a chunk belongs to a paper OR a personal document, but not both.
* Personal retrieval is strictly collection-scoped.

**Important:** This structural isolation is *not* the same as full production authentication/authorization. The current API still uses a `default_api_user` development identity shim, and real authentication/authorization remains future hardening work.

### Comparison with Scientific Pipeline

| Capability | Scientific Corpus | Personal Documents |
|---|---|---|
| Data source | Scientific corpus | User-uploaded PDFs |
| Chunk ownership | `paper_id` | `document_id` |
| Retrieval | Vector + Keyword + RRF + reranking | Collection-scoped vector retrieval |
| RAG | Yes | Yes |
| Validation | Existing validation/evaluation | E7 personal validation |
| NL-to-SQL | Yes | Not currently |
| UI | Scientific research UI | Personal Documents UI |
| Collection isolation | N/A (global corpus) | Yes |

## 🏛️ Architecture Overview

The system architecture is cleanly separated into user-facing interfaces and backend API routes.

### Normal UI Flow
```text
      USER
       ↓
   STREAMLIT UI
       ↓
    FASTAPI
       ↓
  /ask or /chat
       ↓
     ROUTER
       ↓
RAG / SQL / UNSUPPORTED
```

### Developer / API Access
```text
     CLIENT
       ↓
    FASTAPI
 ┌─────┼─────┬─────────┬────────┐
 ↓     ↓     ↓         ↓        ↓
/ask /chat /search  /router   /sql
```

1. **User / UI:** The user interacts with a clean Streamlit interface.
2. **FastAPI Backend:** The UI sends requests to the `/ask` or `/chat` REST endpoints.
3. **Query Router:** Analyzes the prompt primarily using deterministic classification (with an LLM fallback where configured) and decides if it needs semantic text (RAG), database metadata (SQL), or if it's off-topic (Unsupported).
4. **Execution Paths:** RAG handles text chunk retrieval, and SQL handles structured metadata translation.

---

## ⚙️ Technology Stack: Why these technologies work together

| Technology | Why PQAI uses it | Problem solved |
|---|---|---|
| **Python 3** | Application + ML logic | Excellent ML, API, and data ecosystem. |
| **PostgreSQL** | Structured metadata + chunks | ACID-compliant storage for metadata and text chunks. |
| **pgvector** | Vector similarity search | Enables native exact vector similarity search inside the database. |
| **FastAPI** | Backend / API boundary | High performance async request handling and routing. |
| **Streamlit** | Human-facing interface | Rapidly building interactive chat interfaces safely separated from the DB. |
| **BAAI/bge-small-en-v1.5** | Embedding model | Converts text into mathematical vectors (384 dimensions) capturing semantic meaning. Runs via FastEmbed/ONNX. |
| **Cross-Encoder** | Precise relevance scoring | Orders candidate chunks precisely before they go to the LLM. |
| **OpenRouter / LLM** | Generation, NL2SQL, & routing | Provides access to massive LLMs for text generation and SQL translation. |
| **Prometheus** | Operational metrics | Tracks API latencies, error rates, and router decisions. |
| **OpenTelemetry** | Request tracing | Traces a request as it flows through the router, retrieval, and LLM stages. |
| **MLflow** | Experiment tracking | Logs benchmark scores, latency percentiles, and LLM-judge metrics across experiments. |
| **pytest** | Automated verification | Ensures all components and the final SystemEvaluator run correctly and deterministically. |

---

## 🔎 Retrieval In Depth

PQAI does NOT simply perform one vector search. It uses a **Multi-Stage Retrieval Pipeline**.

### Why does PQAI use hybrid retrieval?

**Vector search:**
- Good for semantic similarity.
- Useful when different words express similar concepts (synonyms).
- Can struggle with exact names, acronyms, rare terms, and exact phrases.

**Keyword search:**
- Good for exact lexical matches.
- Useful for names, acronyms, terminology, and phrases.
- Can struggle with paraphrasing and semantic similarity.

Therefore, PQAI combines both:
```text
    Vector + Keyword
          ↓
         RRF
          ↓
      Reranking
          ↓
        Top-K
```
*(Note: Hybrid retrieval does not guarantee better results for every possible query, but broadly improves recall).*

### Why Reciprocal Rank Fusion (RRF)?
RRF combines rankings from vector and keyword retrieval without requiring their raw scores to be on the same scale. PQAI's implementation uses `k = 60` as its RRF rank-fusion constant.

### Reranking Explained
- **Initial Retrieval (Vectors/Keywords):** Optimized for broad candidate recall. 
- **Reranking (Cross-Encoder):** Improves relevance ordering. It is computationally expensive, so it only evaluates the short list of candidates, ordering candidates by a more precise relevance score.

*(Note: Reranking improves precision but does not guarantee perfect results).*

---

## 📊 NL-to-SQL & SQL Security

Running AI-generated SQL on a production database is highly dangerous without controls. PQAI enforces a strict SQL Security Validator in Python before any query hits the database.

The security layer uses structured SQL validation together with:
- Table allowlists (`papers`, `authors`, `paper_authors`, `categories`, `paper_categories`)
- Column allowlists
- Restricted/system catalog access restrictions (rejecting `pg_catalog`, `information_schema`)
- Dangerous-function restrictions (e.g., `pg_sleep`)
- DML/DDL restrictions (explicit structural blocks on `DROP`, `DELETE`, etc.)
- LIMIT enforcement

*(Note: PQAI does not rely on naive string matching alone, nor do we claim absolute security).*

**Phase 19 Security Finding:** The end-to-end security benchmark achieved a pass rate of 4/5 cases (80%). This is a benchmark result, not proof of complete security. One case exposed an architectural finding: the NL2SQL LLM can transform a malicious SQL-like input into a benign semantic query intent *before* the raw SQL validator sees the original payload.

---

## 🔌 API Endpoints

FastAPI exposes the following REST routes:

| Method | Endpoint | Purpose | Input | Output |
|---|---|---|---|---|
| GET | `/health` | Basic liveness check. | None | `{ "status": "ok" }` |
| GET | `/ready` | Deep readiness check (tests DB connections). | None | `{ "status": "ready", ... }` |
| GET | `/metrics` | Prometheus metrics endpoint. | None | Plain text metrics stream. |
| POST | `/search` | Direct access to the retrieval pipeline. | `{ "query": "..." }` | Top-K evidence chunks with metadata. |
| POST | `/router` | Direct access to the query classifier. | `{ "query": "..." }` | `{ "route": "rag" | "sql" | "unsupported" }` |
| POST | `/sql` | Executes NL-to-SQL queries safely. | `{ "query": "..." }` | SQL result rows + the executed query. |
| POST | `/ask` | Synchronous RAG endpoint. | `{ "query": "..." }` | Complete markdown answer + sources. |
| POST | `/chat` | Streaming interactive chat endpoint. | Chat History Array | Server-Sent Events (streamed tokens). |

---

## 🖥️ Streamlit UI

The user interface (Streamlit) is a completely separate application from the backend (FastAPI). 
**The UI does NOT directly access PostgreSQL.** 

Instead, the UI uses an HTTP client to communicate with the FastAPI endpoints. This frontend/backend separation ensures:
- **Security:** The frontend cannot arbitrarily query the database.
- **Maintainability:** The API can be reused by other clients (e.g., mobile apps).
- **Clean State:** The UI manages session-based chat history in-memory independently of the stateless backend.

---

## 📚 Data Ingestion & Database Architecture

**Ingestion Pipeline:**
- arXiv metadata and abstracts are ingested and indexed.
- Abstract text is divided into chunks for retrieval.
- Metadata such as authors, categories, dates, and paper information is stored relationally.
- Embeddings are generated for the indexed chunks.
- *Note: PQAI does not currently provide arbitrary live PDF upload through the UI. The current documented corpus scope is 195 production papers containing indexed arXiv metadata and abstracts.*

**Database Schema:**
PQAI uses a normalized PostgreSQL schema with `pgvector`:
- `papers`: Core metadata (title, abstract, published_date).
- `authors` & `paper_authors`: Many-to-many relationship tracking who wrote what.
- `categories` & `paper_categories`: Many-to-many relationship tracking ArXiv domains (e.g., cs.AI).
- `chunks`: The actual split text of the abstracts, linked back to the `papers` table via a foreign key.
- `chunk_embeddings`: The `pgvector` table storing the mathematical representation of each chunk for exact vector similarity search.

---

## 📏 Evaluation & Observability

PQAI doesn't just say "it works." It measures it. The project evolved through rigorous evaluation phases:
- **Phase 8:** Retrieval evaluation (Recall/MRR metrics).
- **Phase 9:** Embedding experiments.
- **Phase 11:** RAG evaluation (LLM-as-a-judge for correctness).
- **Phase 14:** NL-to-SQL evaluation.
- **Phase 15:** Router evaluation.
- **Phase 19:** Final `SystemEvaluator` measuring the true end-to-end FastAPI boundary.

### Final Phase 19 Measured Results
| Component | Metric | Result |
|---|---|---|
| **Router** | Accuracy *(Deterministic)* | 11/11 (100.0%) |
| **SQL** | Execution Success *(Deterministic)* | 4/4 cases |
| **Security** | Benchmark Pass Rate *(Deterministic)* | 4/5 cases (80%) |
| **RAG** | Correctness *(LLM-Judged)* | 2.50 / 5.0 |
| **RAG** | Faithfulness *(LLM-Judged)* | 2.50 / 5.0 |
| **System** | Errors | 0 |
| **System** | Latencies | P50 = 5062 ms, P90 = 19651 ms, P99 = 50531 ms |

### Observability
Phase 18 introduced enterprise observability:
- **Prometheus:** Operational metrics (e.g., `pqai_requests_total`, `pqai_request_duration_seconds`, `pqai_route_decisions_total`, `pqai_llm_generation_seconds`, `pqai_retrieval_results_count`).
- **OpenTelemetry:** Distributed tracing to visualize exact latency bottlenecks between retrieval and the LLM.
- **MLflow:** Tracks evaluation scores mathematically across different experiment runs.

---

## 🛠️ Setup Instructions

**Prerequisites:** Python 3.11+, Docker, and an OpenRouter API key.

1. **Clone and enter the repo:**
   ```bash
   git clone https://github.com/Cassion478/PQAI.git
   cd PQAI
   ```
2. **Create a virtual environment & install dependencies:**
   ```bash
   python -m venv .venv
   .venv\Scripts\activate      # Windows
   pip install -r requirements.txt
   ```
3. **Configure Environment:**
   ```bash
   cp .env.example .env
   # Edit .env with your OPENROUTER_API_KEY and DB credentials
   ```
4. **Start PostgreSQL + pgvector:**
   ```bash
   docker compose up -d
   ```
5. **Run the Application:**
   Terminal 1 (Backend API):
   ```bash
   .venv\Scripts\python.exe -m uvicorn api.app:app --host 127.0.0.1 --port 8000 --reload
   ```
   Terminal 2 (Frontend UI):
   ```bash
   .venv\Scripts\streamlit.exe run ui/app.py
   ```
6. **Run Tests & Evaluations:**
   ```bash
   .venv\Scripts\python.exe -m pytest tests/ -ra -q
   .venv\Scripts\python.exe evaluation/system_eval.py
   ```

---

## 📁 Project Structure
- `api/` — FastAPI application, routes, and schemas (including personal endpoints).
- `db/` — Database migrations, models, and connection logic (handling multi-tenant structures).
- `ingestion/` — Ingestion pipelines for scientific arXiv data and personal PDF documents.
- `generation/` — RAG pipelines, LLM interfaces, Router, and NL2SQL service.
- `retrieval/` — Hybrid search, vector/keyword search, Cross-Encoder reranking, and collection-scoped retrieval.
- `evaluation/` — End-to-end SystemEvaluator and benchmark datasets.
- `tests/` — Comprehensive pytest suite for all components (scientific and personal).
- `telemetry/` & `utils/` — Prometheus metrics and OpenTelemetry configurations.
- `ui/` — Streamlit frontend (Scientific UI and Personal Documents UI tabs).

---

## ⚠️ Known Limitations

### Scientific Pipeline
- **Corpus Scope:** Limited to 195 production ArXiv metadata/abstract papers in Physics and CS.
- **External LLM Dependency:** RAG, routing (LLM fallback), and NL2SQL rely on OpenRouter API limits and latency (leading to high P99 request durations).
- **LLM Judge Variance:** Evaluation correctness/faithfulness scores are non-deterministic.
- **Security Benchmark Constraint:** Discovered in Phase 19; the LLM reformulates raw malicious inputs before validation, creating a semantic transformation rather than a hard query rejection at the router.

### Personal Document Intelligence
- Real authentication/authorization is not yet implemented; `default_api_user` is currently used by the API.
- Uploads currently buffer file content in memory.
- Ingestion and embedding are not one atomic transaction.
- Personal retrieval currently uses vector retrieval rather than the scientific hybrid/RRF/reranking pipeline.
- OCR is not implemented.
- Personal NL-to-SQL is not implemented.
- Asynchronous document processing is not implemented.
- E8 dynamic benchmark evaluation is limited by static/mock evaluation scaffolding.

---

## 🗺️ Roadmaps

### Original Scientific Pipeline (Phases 0-19)

- [x] Phase 0 — Foundation
- [x] Phase 1 — Database Architecture
- [x] Phase 2 — Dataset & Ingestion
- [x] Phase 3 — Chunking & Embeddings
- [x] Phase 4 — Vector Retrieval
- [x] Phase 5 — Keyword Retrieval
- [x] Phase 6 — Hybrid Retrieval / RRF
- [x] Phase 7 — Re-ranking
- [x] Phase 8 — Retrieval Evaluation
- [x] Phase 9 — Embedding Experiments
- [x] Phase 10 — RAG
- [x] Phase 11 — RAG Evaluation
- [x] Phase 12 — NL-to-SQL
- [x] Phase 13 — SQL Security
- [x] Phase 14 — NL-to-SQL Evaluation
- [x] Phase 15 — Query Router
- [x] Phase 16 — FastAPI
- [x] Phase 17 — Streamlit UI
- [x] Phase 18 — Testing & Observability
- [x] Phase 19 — Final Evaluation & Documentation

*(Master Plan is Complete. No Phase 20 exists.)*

### Personal Document Extension (E1-E10)
- [x] Phase E1 — Multi-Tenant Database Schema
- [x] Phase E2 — Personal PDF Ingestion
- [x] Phase E3 — Page-Aware Text Chunking
- [x] Phase E4 — Personal Document Embeddings
- [x] Phase E5 — Collection-Scoped Vector Retrieval
- [x] Phase E6 — Personal RAG
- [x] Phase E7 — Answer Validation
- [x] Phase E8 — Personal System Evaluation
- [x] Phase E9 — Personal Document FastAPI Integration
- [x] Phase E10 — Personal Document Streamlit UI

*(The Personal Document Extension E1-E10 is COMPLETE).*

### Future Architecture Options
- Authentication / Authorization
- Ingestion hardening / Background processing
- Personal metadata NL-to-SQL
- Unified query routing
