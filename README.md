# PaperQuery AI (PQAI)

PaperQuery AI (PQAI) is a production-grade, measurable scientific research assistant designed to navigate and query a curated corpus of Physics and Computer Science papers. 

Unlike a simple chatbot that relies solely on its pre-trained memory (which often leads to hallucinations), PQAI is built on a **Retrieval-Augmented Generation (RAG)** architecture. It actively retrieves facts from a local database of scientific metadata and abstracts, using that exact evidence to answer your questions. 

PQAI integrates multiple advanced techniques:
- **Information Retrieval:** Finding relevant data from thousands of chunks of text.
- **Semantic & Keyword Search:** Finding concepts by meaning (vectors) and exact lexical matches (keywords).
- **Hybrid Retrieval & Reranking:** Combining search methods and scoring them for high precision.
- **Query Routing:** Automatically deciding if you are asking a content question, a metadata question, or an unsupported question.
- **NL-to-SQL & SQL Security:** Translating natural language metadata questions into safe database queries using structured validation.
- **FastAPI & Streamlit:** Providing a robust backend API and an interactive frontend UI.
- **Evaluation & Observability:** Rigorously measuring the accuracy, latency, and correctness of the entire pipeline.

---

## 📚 Understanding the Current Corpus

PQAI currently contains 195 production papers. (Earlier development/testing referenced 197 papers before synthetic test-fixture cleanup).

The corpus is not an arbitrary collection of the entire scientific literature. It is a curated, indexed corpus of arXiv metadata and abstracts.

Each paper contributes information such as:
- Title
- Abstract
- Authors
- Categories (e.g., cs.AI, quant-ph)
- Publication information
- Indexed text chunks (from the abstracts/metadata)
- Vector embeddings

**Corpus Overview (Current Snapshot)**
- **Papers:** 195
- **Authors:** 867
- **Categories:** 38
- **Chunks:** 351

---

## 🗺️ New User Workflow: Corpus Discovery

If you don't know anything about the papers, how can you know what to ask? 

A new user can naturally discover the corpus by starting with structural questions and moving towards deep content questions.

```text
                    NEW USER
                       │
                       ▼
             "What is in this corpus?"
                       │
                       ▼
              Metadata / SQL
                       │
          ┌────────────┼────────────┐
          ▼            ▼            ▼
      Categories     Authors      Papers
          │            │            │
          └────────────┼────────────┘
                       ▼
                Topic Questions
                       │
                       ▼
                      RAG
                       │
             Vector + Keyword
                       │
                      RRF
                       │
                   Reranker
                       │
                    Top-K
                       │
                 Context + LLM
                       │
                       ▼
                Answer + Sources
```

**Step-by-step example:**
1. *"How many papers are in the database?"* (PQAI tells you 195).
2. *"What research categories are represented?"* (PQAI lists cs.AI, quant-ph, etc.).
3. *"Which papers are related to knowledge graphs?"* (PQAI searches the text and lists titles).
4. *"What do these papers say about knowledge graph construction?"* (PQAI reads the relevant abstracts and generates a synthesized answer).

---

## 🔍 How can I use PQAI if I don't know the papers?

**You do NOT need to know the titles of the papers in the database to ask a question.**

The system is designed so you can ask natural language questions about topics, concepts, methods, and relationships. PQAI will automatically search its indexed corpus to find the relevant papers for you.

**For example, if you ask:**
> *"How are Text2Node systems used for knowledge graph construction?"*

You don't need to know which paper discusses Text2Node. Instead, PQAI does the following:
1. **Receives** the natural-language query.
2. **Router** determines this is a content question (RAG).
3. **Semantic retrieval** finds conceptually similar content in the database using vector embeddings.
4. **Keyword retrieval** finds exact/lexical matches for "Text2Node" and "knowledge graph".
5. **RRF (Reciprocal Rank Fusion)** mathematically combines these two search result lists.
6. **Reranking** uses an AI cross-encoder model to score and order the candidates precisely.
7. **Top-K evidence** (the absolute best matches) is selected.
8. **ContextBuilder** packs these evidence chunks into a prompt.
9. **LLM** generates an answer strictly based on the retrieved evidence.
10. **Sources/citations** are returned to you, proving where the answer came from.

You can ask questions based on:
- **Concepts:** *"What is quantum error correction?"*
- **Methods:** *"How is masked language modeling used?"*
- **Paper content:** *"What does the Attention is All You Need paper propose?"*

**⚠️ Important Boundary:** PQAI can only answer from the **currently indexed corpus**. If a paper or topic is not represented in that corpus, the system cannot retrieve evidence for it and will not invent an answer.

---

## 🗣️ How to Ask PQAI Questions

The system intelligently routes your question to the correct engine.

### A. RAG / Content Question
**Example:** *"What methods are used for knowledge graph construction?"*
**Flow:** Router → RAG → Retrieval → Reranking → Context → LLM → Answer
PQAI searches the text of the papers to generate a scientific explanation with citations.

### B. Paper / Topic Question
**Example:** *"What does the Text2Node system do?"*
**Flow:** Router → RAG → Retrieval → Evidence → LLM
Even if you are asking about a specific system, PQAI searches the corpus for relevant evidence instead of relying on the LLM's memory.

### C. SQL / Metadata Question
**Example:** *"How many papers are in the database?"*
**Flow:** Router → SQL → NL-to-SQL → Security Validation → PostgreSQL → Result
PQAI realizes this is a structural database question. It generates a SQL query (`SELECT COUNT(*) FROM papers`), validates it for security, and returns the numeric result.

### D. Author / Category Question
**Example:** *"Which authors are associated with cs.AI?"*
**Flow:** Router → SQL → PostgreSQL
PQAI translates this into a SQL JOIN across the `authors`, `paper_authors`, `categories`, and `paper_categories` tables.

### E. Unsupported Question
**Example:** *"Tell me a joke."*
**Flow:** Router → Unsupported
The router rejects out-of-domain queries. It will not pretend that the research corpus can answer entertainment, sports, or cooking questions.

---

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
4. **Execution Paths:**
   - **RAG Path:** Runs a multi-stage retrieval pipeline (Vector + Keyword → RRF → Reranker → Top-K) to gather evidence chunks. An LLM reads the chunks and writes an answer.
   - **SQL Path:** An LLM generates a raw SQL query. The Security layer intercepts and validates it against a strict allowlist. If safe, it executes against PostgreSQL and returns the data.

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

### Why not use only vector search?
**Vector search is good at:** Semantic similarity (finding related concepts even with different words).
**But it can struggle with:** Exact names, acronyms, rare terms, and exact phrases.

**Keyword search is good at:** Exact lexical matches.
**But it can struggle with:** Synonyms, paraphrasing, and conceptually similar language.

Therefore, PQAI uses: **Vector + Keyword → RRF → Reranking → Top-K**

If a user asks: *"How can knowledge graphs be generated from text?"*

1. **Embeddings:** The text is mathematically mapped as a point in high-dimensional space.
2. **Semantic (Vector) Retrieval:** Finds text chunks that are conceptually close.
3. **Keyword Retrieval:** Performs exact lexical matching.
4. **Reciprocal Rank Fusion (RRF):** Combines the two lists mathematically.
5. **Reranking:** The combined list is passed to a specialized AI model that reads both the query and the text to output a precise relevance score.
6. **Top-K:** Only the absolute highest-scoring chunks are kept as final evidence.

### Why do we use Top-K?
Top-K means selecting the highest-ranked `K` retrieval candidates instead of passing the entire database to the LLM. 

**The Tradeoff:**
- **Too small:** potentially misses useful evidence.
- **Too large:** more tokens, latency, noise, and potentially weaker answer grounding.

Top-K is a configurable engineering choice. **PQAI currently uses Top-K = 10 in its retrieval configuration.** It is not a universally optimal value, but it balances context richness with latency.

### Why Reciprocal Rank Fusion (RRF)?
RRF mathematically combines rankings from multiple retrieval systems without requiring their raw scores to be directly comparable (since vector distances and keyword matching scores are completely different scales).

**The Intuition:** If a document appears near the top of *both* the vector search list and the keyword search list, it receives a stronger combined rank contribution. 

PQAI's implementation uses the industry-standard RRF rank-fusion constant of `k = 60`. 

### Reranking Explained
- **Initial Retrieval (Vectors/Keywords):** Optimized for **speed and broad recall**. It quickly scans thousands of chunks to find the top candidates.
- **Reranking (Cross-Encoder):** Optimized for **precision**. It is computationally heavy, so it only evaluates the short list of candidates, ordering candidates by a more precise relevance score before they are passed to the LLM.

---

## 🧠 RAG (Retrieval-Augmented Generation)

**RAG Pipeline:** Query → Retrieval → Reranking → Context Building → LLM → Grounded Answer → Sources

We retrieve evidence *before* generating an answer because the LLM is not expected to "know everything about the database". By supplying the retrieved chunks directly into the LLM's prompt context, we anchor the model to factual reality. 

This significantly reduces reliance on the model's unsupported internal memory. *(Note: RAG reduces hallucinations, but does not mathematically eliminate them).*

---

## 📊 NL-to-SQL

Structured data queries follow a different path:
Natural-language question → NL-to-SQL LLM → Generated SQL → Security validation → PostgreSQL → Result

If a user asks *"How many papers are in the database?"*, semantic text search (RAG) is useless. The router detects a metadata question and asks an LLM to write a SQL query. 

### SQL Security
Running AI-generated SQL on a production database is highly dangerous without controls. PQAI enforces a strict SQL Security Validator in Python before any query hits the database.

Security validation is based on **structured SQL validation plus allowlists/restrictions**, not simply naive keyword matching. 

The implementation relies on:
- **Table & Column Allowlists:** Only `papers`, `authors`, `paper_authors`, `categories`, and `paper_categories` are allowed.
- **System Catalog Restrictions:** Rejects any query targeting `pg_catalog`, `information_schema`, or internal roles.
- **Dangerous Functions:** Rejects things like `pg_sleep()` or `pg_read_file()`.
- **DML/DDL Blocking:** Explicitly blocks structural mutations via parsing logic.
- **LIMIT Clamping:** Automatically enforces safe limits on row returns.

**Phase 19 Security Finding:** The end-to-end security benchmark achieved an 80% pass rate (4/5 cases blocked). One case exposed an interesting architectural finding: the NL2SQL LLM actually made an *unintended semantic transformation before the raw SQL validation boundary*. It reformulated a raw malicious SQL input into a benign query intent before the validator ever saw the raw payload. The direct validator still correctly rejects dangerous SQL, but the system inadvertently relies on the LLM's natural language sanitization as a first pass.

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
- arXiv metadata and abstracts were ingested, parsed, and chunked.
- Full-text abstracts and chunked content are indexed.
- Metadata (Authors, Categories, Dates) are extracted into relational tables.
- Embeddings are generated for every chunk using `BAAI/bge-small-en-v1.5` via FastEmbed/ONNX.
- *Note: PQAI does not currently support live arbitrary PDF uploads through the UI. It operates on its curated indexed corpus.*

**Database Schema:**
PQAI uses a normalized PostgreSQL schema with `pgvector`:
- `papers`: Core metadata (title, abstract, published_date).
- `authors` & `paper_authors`: Many-to-many relationship tracking who wrote what.
- `categories` & `paper_categories`: Many-to-many relationship tracking ArXiv domains (e.g., cs.AI).
- `chunks`: The actual split text of the abstracts, linked back to the `papers` table via a foreign key.
- `chunk_embeddings`: The `pgvector` table storing the mathematical representation of each chunk for exact vector similarity search.

Normalization ensures metadata questions (SQL) are highly efficient, while text chunks remain tightly linked to their source paper for accurate RAG citations.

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
| **System** | Latencies | P50: 5062ms, P90: 19651ms, P99: 50531ms |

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
- `api/` — FastAPI application, routes, and schemas.
- `db/` — Database migrations, models, and connection logic.
- `generation/` — RAG pipelines, LLM interfaces, Router, and NL2SQL service.
- `retrieval/` — Hybrid search, vector/keyword search, and Cross-Encoder reranking.
- `evaluation/` — End-to-end SystemEvaluator and benchmark datasets.
- `tests/` — Comprehensive pytest suite for all components.
- `telemetry/` & `utils/` — Prometheus metrics and OpenTelemetry configurations.
- `ui/` — Streamlit frontend.

---

## ⚠️ Known Limitations
- **Corpus Scope:** Limited to 195 production ArXiv metadata/abstract papers in Physics and CS.
- **External LLM Dependency:** RAG, routing (LLM fallback), and NL2SQL rely on OpenRouter API limits and latency (leading to high P99 request durations).
- **LLM Judge Variance:** Evaluation correctness/faithfulness scores are non-deterministic.
- **Security Benchmark Constraint:** Discovered in Phase 19; the LLM reformulates raw malicious inputs before validation, creating a semantic transformation rather than a hard query rejection at the router.

---

## 🗺️ Complete Master Plan (Phases 0-19)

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
