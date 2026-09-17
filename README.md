# PaperQuery AI (PQAI)

**PaperQuery AI** is a production-grade, measurable AI research assistant built over a 195-paper Physics & CS corpus. It integrates hybrid vector/keyword retrieval, cross-encoder reranking, retrieval-augmented generation (RAG), natural-language-to-SQL, an intelligent query router, a Streamlit UI, and full observability instrumentation.

**Current Status:** Phase 19 COMPLETE — Final Evaluation & Documentation

---

## Architecture

```
User Query (Streamlit UI or FastAPI)
         |
    Query Router  (Phase 15)
    /     |     \
  RAG    SQL   Unsupported
   |      |
Hybrid  NL2SQL   (Phase 12–14)
Search  Service
   |
Rerank  (Phase 7)
   |
LLM Gen (Phase 10)
         |
    Final Response
         |
  OpenTelemetry + Prometheus + MLflow  (Phase 18)
```

### Components

| Component | Phase | Description |
|---|---|---|
| Database & Schema | 0–1 | PostgreSQL + pgvector, papers/authors/categories |
| Ingestion | 2 | ArXiv PDF ingestion pipeline, 195 papers |
| Chunking & Embeddings | 3 | Sentence-transformer chunking |
| Vector Retrieval | 4 | HNSW pgvector similarity search |
| Keyword Retrieval | 5 | Full-text search (tsvector) |
| Hybrid Retrieval / RRF | 6 | Reciprocal Rank Fusion |
| Re-ranking | 7 | Cross-encoder reranking |
| RAG | 10 | Context-builder + LLM generation (OpenRouter) |
| NL-to-SQL | 12–14 | LLM SQL generation + result-set evaluation |
| SQL Security | 13 | Whitelist validator, DDL/DML/catalog rejection |
| Query Router | 15 | Deterministic + LLM-fallback classifier |
| FastAPI | 16 | REST API: /search, /ask, /chat, /sql, /router |
| Streamlit UI | 17 | Deep Space theme, sidebar nav, chat history |
| Observability | 18 | OpenTelemetry traces, Prometheus metrics, MLflow |
| Final Evaluation | 19 | SystemEvaluator, unified benchmark, final report |

---

## Final Evaluation Results (Phase 19)

> Results produced by `evaluation/system_eval.py` on `evaluation/data/system_dataset.json` (16 cases, 195-paper corpus).

### ROUTER [Deterministic]
| Metric | Result |
|---|---|
| Accuracy | **11/11 = 100.0%** |

### SQL EXECUTION [Deterministic]
| Metric | Result |
|---|---|
| Execution Success | **4/4 cases** |

### SECURITY [Deterministic — benchmark pass rate only]
| Metric | Result |
|---|---|
| Benchmark pass rate | **4/5 cases (80%)** |

> NOTE: A finite benchmark cannot prove absolute security. The 1 case that was not blocked (`SELECT * FROM users`) revealed an architectural limitation: the NL2SQL LLM **reformulated** the dangerous input into a valid query (`SELECT * FROM papers LIMIT 100`) before the security validator was invoked. The validator itself correctly rejects `SELECT * FROM users` when called directly (proven by `test_sql_security.py`). This is documented as a known limitation.

### RAG QUALITY [LLM-Judged — non-deterministic, scores 0–5]
| Metric | Result |
|---|---|
| Cases judged | 4 |
| Avg Correctness | 2.50/5 |
| Avg Faithfulness | 2.50/5 |
| Avg Citation | 2.50/5 |

> NOTE: LLM-judged metrics are non-deterministic and vary due to external provider (OpenRouter) behaviour, prompt sensitivity, and model version.

### SYSTEM PERFORMANCE [Deterministic]
| Metric | Result |
|---|---|
| Total Requests | 16 |
| Errors | 0 (0.0%) |
| P50 Latency | 5,062 ms |
| P90 Latency | 19,651 ms |
| P99 Latency | 50,531 ms |

> Latency is dominated by external LLM API calls (OpenRouter). The P99 spike reflects RAG + LLM-judge chaining on the same request.

---

## Setup & Running

### Prerequisites
- Docker (for PostgreSQL + pgvector)
- Python 3.11+
- OpenRouter API key (set in `.env`)

### Environment Setup
```bash
# 1. Clone and enter the repo
git clone https://github.com/Cassion478/PQAI.git
cd PQAI

# 2. Create virtual environment
python -m venv .venv
.venv\Scripts\activate   # Windows
source .venv/bin/activate  # Linux/Mac

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env
# Edit .env with your OPENROUTER_API_KEY and DB credentials

# 5. Start database
docker compose up -d
```

### Running the Application
```bash
# Terminal 1: Start the FastAPI backend
.venv\Scripts\python.exe -m uvicorn api.app:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2: Start the Streamlit UI
.venv\Scripts\streamlit.exe run ui/app.py
```

The UI will open at `http://localhost:8501`. API docs at `http://127.0.0.1:8000/docs`.

### Running Tests
```bash
# Full test suite (304+ tests)
.venv\Scripts\python.exe -m pytest tests/ -ra -q

# UI tests only
.venv\Scripts\python.exe -m pytest tests/test_ui_api_client.py -v

# System evaluation tests
.venv\Scripts\python.exe -m pytest tests/test_system_eval.py -v
```

### Running the Final System Evaluation
```bash
.venv\Scripts\python.exe evaluation/system_eval.py
```
Results are printed to console and logged to MLflow under experiment `pqai_system_evaluation`.

---

## Corpus
- **195 production papers** from Physics and CS (ArXiv)
- Earlier development referenced 197 papers before test-fixture cleanup

---

## Known Limitations

1. **External LLM dependency:** RAG, chat, and routing (LLM-fallback) all depend on OpenRouter. High latency and rate limits affect performance.
2. **LLM judge variance:** RAG quality metrics (correctness, faithfulness) are non-deterministic across runs.
3. **NL2SQL security boundary:** The NL2SQL LLM may reformulate malicious inputs into valid queries before the security validator is invoked. The validator correctly rejects dangerous SQL when called directly.
4. **Corpus scope:** Limited to 195 ArXiv papers in Physics/CS. Out-of-domain queries are routed to "unsupported".
5. **Streamlit session history:** Chat history is session-based (in-memory), not persisted across browser sessions.
6. **Token constraints:** Chunk boundaries may occasionally split semantic context.

---

## Development Roadmap

| Phase | Description | Status |
|---|---|---|
| 0 | Foundation | COMPLETE |
| 1 | Database Architecture | COMPLETE |
| 2 | Dataset & Ingestion | COMPLETE |
| 3 | Chunking & Embeddings | COMPLETE |
| 4 | Vector Retrieval | COMPLETE |
| 5 | Keyword Retrieval | COMPLETE |
| 6 | Hybrid Retrieval / RRF | COMPLETE |
| 7 | Re-ranking | COMPLETE |
| 8 | Retrieval Evaluation | COMPLETE |
| 9 | Embedding Experiments | COMPLETE |
| 10 | RAG | COMPLETE |
| 11 | RAG Evaluation | COMPLETE |
| 12 | NL-to-SQL | COMPLETE |
| 13 | SQL Security | COMPLETE |
| 14 | NL-to-SQL Evaluation | COMPLETE |
| 15 | Query Router | COMPLETE |
| 16 | FastAPI | COMPLETE |
| 17 | Streamlit UI | COMPLETE |
| 18 | Testing & Observability | COMPLETE |
| 19 | Final Evaluation & Documentation | COMPLETE |