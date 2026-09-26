import sys

with open('parsed_readme2.txt', 'r', encoding='utf-8') as f:
    readme = f.read()

before = readme.split('## 📄 Personal Document Intelligence')[0]
after = '## 🏛️ Architecture Overview' + readme.split('## 🏛️ Architecture Overview')[1]

personal_docs_expanded = """## 📄 Personal Document Intelligence

BEFORE E1–E10:
PQAI primarily operated over a predefined scientific corpus. The user could ask questions about that corpus, but the system did not provide a structured way to bring their own documents into PQAI, organize them into collections, retrieve evidence from them, and receive validated answers.

The Personal Document Extension was created to extend the existing research infrastructure so PQAI could also operate over user-provided document collections.

The purpose was NOT simply to "add a PDF chatbot." The purpose was to build a second knowledge source that could reuse PQAI's existing database infrastructure, embeddings, vector retrieval, RAG abstractions, validation concepts, FastAPI architecture, evaluation/testing practices, and Streamlit UI, while maintaining clear boundaries between scientific and personal data.

### What E1–E10 Adds to PQAI

The extension enables the following conceptual flow:

```text
User
 ↓
Collection
 ↓
PDF
 ↓
Page-aware extraction
 ↓
Chunks
 ↓
Embeddings
 ↓
Collection-scoped retrieval
 ↓
RAG
 ↓
Answer validation
 ↓
Sources/pages
 ↓
API/UI
```

Architecturally, this extension gives PQAI:
1. User-defined knowledge sources
2. Collection-level organization
3. Document identity and deduplication
4. Page-aware evidence
5. Scoped semantic retrieval
6. Evidence-grounded personal RAG
7. Answer validation
8. API access
9. User-facing UI
10. Isolation between scientific and personal data

*(Note: This is not production multi-tenancy yet, because real authentication and authorization are not currently implemented).*

### E1–E10 Evolution

| Phase | Problem | What was built | What it enabled |
|---|---|---|---|
| E1 | We needed database structures for users, collections, documents, and personal chunks without mixing them with scientific paper chunks. | users, collections, documents, shared chunks with Exclusive Arc. | A foundation for personal document isolation. |
| E2 | The system needed to accept user PDFs safely. | PDF validation, extraction, hashing, duplicate detection. | Reliable document ingestion. |
| E3 | Whole PDF text is too large/coarse for semantic retrieval. | deterministic chunks with page metadata. | retrievable evidence with page references. |
| E4 | Chunks need semantic representations for vector search. | embedding generation and pgvector storage. | semantic retrieval. |
| E5 | Relevant chunks must be retrieved from the correct personal collection. | collection/document-scoped vector search. | personal evidence retrieval without mixing collections. |
| E6 | Retrieved chunks need to become a useful answer. | context construction + LLM answer generation + deterministic sources. | evidence-grounded personal answers. |
| E7 | An LLM answer should not automatically be treated as supported. | deterministic checks + semantic validation states. | explicit grounding/validation status. |
| E8 | The new system needed measurable tests. | retrieval/isolation/RAG/citation/validation/regression evaluation. | system-level verification. *(Note: E8 dynamic metrics are limited by static/mock evaluation scaffolding).* |
| E9 | Personal functionality should not be coupled directly to Streamlit. | personal REST endpoints. | client-independent access to the personal backend. |
| E10 | Backend capabilities need an actual user workflow. | collections, upload, documents, chat, sources, validation display. | complete end-to-end Personal Documents workflow. |

### Why This Is More Than a Basic PDF RAG System

A basic PDF chatbot often looks like:
`PDF` → `split text` → `embeddings` → `vector DB` → `LLM` → `answer`

PQAI's personal pipeline is significantly more structured:
`Collection` → `validated ingestion` → `content hashing/deduplication` → `page-aware chunking` → `versioned/idempotent embeddings` → `collection-scoped retrieval` → `evidence context` → `RAG` → `source metadata` → `answer validation` → `API` → `UI`

Furthermore, the personal pipeline is integrated into a larger system that also contains scientific vector retrieval, keyword retrieval, hybrid RRF, reranking, scientific RAG, NL-to-SQL, SQL security, evaluation, and observability. *(Note: Personal retrieval intentionally uses a distinct, simpler vector-only path rather than the full scientific hybrid pipeline).*

### Why We Reused the Existing PQAI Infrastructure

Rather than building a completely disconnected second application, PQAI reused its existing components:
- PostgreSQL & pgvector
- Embedding service (BAAI/bge-small-en-v1.5)
- LLM abstraction (OpenRouter)
- FastAPI architecture
- Streamlit application framework
- Testing and observability infrastructure

By reusing these, the extension becomes another native knowledge path inside PQAI.

### Features & Implementation Details

* **Collections:** Users can create and select collections. Personal documents are uploaded into these collections, enabling collection-scoped access in the current application architecture.
* **PDF Ingestion:** Supports PDF validation, text extraction with PyMuPDF, page-aware extraction, SHA-256 content hashing, and duplicate detection within a collection.
* **Chunking:** Uses deterministic word-based chunking (default target size 250 words, 30-word overlap). It preserves page metadata and maintains document/chunk relationships.
* **Embeddings:** Uses the same `BAAI/bge-small-en-v1.5` model (384 dimensions) and pgvector storage as the scientific pipeline, with batching and idempotency behavior.
* **Retrieval:** Uses personal vector retrieval with strict `collection_id` scoping (and `document_id` filtering where supported). *Note: Personal retrieval currently does NOT use the scientific hybrid/RRF/reranking pipeline.*
* **Personal RAG:** Retrieved chunks become context, preserving source metadata (filename/page information). The LLM generates the answer from retrieved evidence, gracefully handling insufficient evidence.
* **Answer Validation (E7 states):** Validates whether the generated answer is supported by retrieved evidence: `SUPPORTED`, `UNSUPPORTED`, `INSUFFICIENT_EVIDENCE`, `VALIDATION_UNAVAILABLE`.
* **API Endpoints:** Implemented endpoints include:
  * `POST /personal/collections`
  * `GET /personal/collections`
  * `POST /personal/collections/{collection_id}/documents`
  * `GET /personal/collections/{collection_id}/documents`
  * `POST /personal/collections/{collection_id}/ask`

### Data Isolation

Data isolation is conceptualized as follows:

**Scientific:**
`paper` → `scientific chunk` → `embedding`

**Personal:**
`collection` → `document` → `personal chunk` → `embedding`

The shared `chunks` table uses the **Exclusive Arc constraint**: exactly one of `paper_id` or `document_id` must be populated. This matters because a personal chunk should not accidentally become a scientific chunk, and vice versa. 

*Important:* This structural application isolation is not real authentication/authorization. Real authentication remains a future phase.

### Why Personal Retrieval is Currently Simpler

**Scientific:** Vector + Keyword → RRF → Reranking
**Personal:** Vector → Collection filtering

The scientific corpus is large/domain-dense and benefits from multiple retrieval signals. Personal collections are currently smaller, so the MVP uses direct vector retrieval plus collection/document filtering. This is an intentional scope/design decision, not a claim of universal superiority.

### What the Extension Does NOT Do

Currently NOT implemented:
- **Real authentication/authorization:** Uses `default_api_user` shim.
- **OCR:** Only text-extractable PDFs are supported.
- **Asynchronous processing:** Ingestion happens synchronously, buffering in memory.
- **Personal hybrid/RRF/reranking:** Personal retrieval is vector-only.
- **Personal NL-to-SQL:** Ordinary PDF text is unstructured and better handled by RAG. SQL would require additional architecture to handle metadata or extracted structured tables.
- **Table extraction into structured SQL data.**

### Future Direction

Future architecture options include:
- Authentication / Authorization
- Ingestion hardening / background processing
- Personal metadata NL-to-SQL
- Unified query routing

```text
                    PQAI
                      │
          ┌───────────┴───────────┐
          │                       │
   Scientific Knowledge     Personal Knowledge
          │                       │
   Scientific RAG             Personal RAG
          │                       │
   Scientific SQL            Personal Metadata SQL
          │                       │
          └───────────┬───────────┘
                      │
                Future Router
```
*(Note: This unified future router does not exist today).*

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

"""

new_readme = before + personal_docs_expanded + after

with open('README.md', 'w', encoding='utf-8') as f:
    f.write(new_readme)
