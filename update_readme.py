import sys

with open('parsed_readme.txt', 'r', encoding='utf-8') as f:
    readme = f.read()

intro_old = '''PaperQuery AI (PQAI) is a production-grade, measurable scientific research assistant designed to navigate and query a curated corpus of Physics and Computer Science papers. 

Unlike a simple chatbot that relies solely on its pre-trained memory (which often leads to hallucinations), PQAI is built on a **Retrieval-Augmented Generation (RAG)** architecture. It actively retrieves facts from a local database of scientific metadata and abstracts, using that exact evidence to answer your questions. '''

intro_new = '''PaperQuery AI (PQAI) is a production-grade, measurable AI research assistant. PQAI now supports two related workflows:

1. **Scientific research** over a built-in curated corpus of Physics and Computer Science papers.
2. **User-uploaded personal document collections** for isolated, private querying.

Unlike a simple chatbot that relies solely on its pre-trained memory (which often leads to hallucinations), PQAI is built on a **Retrieval-Augmented Generation (RAG)** architecture. It actively retrieves facts from a local database, using that exact evidence to answer your questions. They share infrastructure where appropriate while maintaining strict personal/scientific data boundaries.'''

readme = readme.replace(intro_old, intro_new)

personal_docs_section = '''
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

'''

parts = readme.split('## 🏛️ Architecture Overview')
if len(parts) == 2:
    readme = parts[0] + personal_docs_section + '## 🏛️ Architecture Overview' + parts[1]
else:
    print("Could not find architecture overview section!")

limitations_old = '''## ⚠️ Known Limitations
- **Corpus Scope:** Limited to 195 production ArXiv metadata/abstract papers in Physics and CS.
- **External LLM Dependency:** RAG, routing (LLM fallback), and NL2SQL rely on OpenRouter API limits and latency (leading to high P99 request durations).
- **LLM Judge Variance:** Evaluation correctness/faithfulness scores are non-deterministic.
- **Security Benchmark Constraint:** Discovered in Phase 19; the LLM reformulates raw malicious inputs before validation, creating a semantic transformation rather than a hard query rejection at the router.'''

limitations_new = '''## ⚠️ Known Limitations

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
- E8 dynamic benchmark evaluation is limited by static/mock evaluation scaffolding.'''

readme = readme.replace(limitations_old, limitations_new)

roadmap_old = '''## 🗺️ Complete Master Plan (Phases 0-19)'''
roadmap_new = '''## 🗺️ Roadmaps

### Original Scientific Pipeline (Phases 0-19)'''
readme = readme.replace(roadmap_old, roadmap_new)

roadmap_append = '''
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
'''

readme = readme + roadmap_append

struct_old = '''## 📁 Project Structure
- `api/` — FastAPI application, routes, and schemas.
- `db/` — Database migrations, models, and connection logic.
- `generation/` — RAG pipelines, LLM interfaces, Router, and NL2SQL service.
- `retrieval/` — Hybrid search, vector/keyword search, and Cross-Encoder reranking.
- `evaluation/` — End-to-end SystemEvaluator and benchmark datasets.
- `tests/` — Comprehensive pytest suite for all components.
- `telemetry/` & `utils/` — Prometheus metrics and OpenTelemetry configurations.
- `ui/` — Streamlit frontend.'''

struct_new = '''## 📁 Project Structure
- `api/` — FastAPI application, routes, and schemas (including personal endpoints).
- `db/` — Database migrations, models, and connection logic (handling multi-tenant structures).
- `ingestion/` — Ingestion pipelines for scientific arXiv data and personal PDF documents.
- `generation/` — RAG pipelines, LLM interfaces, Router, and NL2SQL service.
- `retrieval/` — Hybrid search, vector/keyword search, Cross-Encoder reranking, and collection-scoped retrieval.
- `evaluation/` — End-to-end SystemEvaluator and benchmark datasets.
- `tests/` — Comprehensive pytest suite for all components (scientific and personal).
- `telemetry/` & `utils/` — Prometheus metrics and OpenTelemetry configurations.
- `ui/` — Streamlit frontend (Scientific UI and Personal Documents UI tabs).'''

readme = readme.replace(struct_old, struct_new)

with open('README.md', 'w', encoding='utf-8') as f:
    f.write(readme)
