# Phase E6: Personal Document RAG

## Objective
E6 provides grounded generation over retrieved personal-document evidence. It bridges the gap between semantic vector retrieval (Phase E5) and actual question answering over personal documents, ensuring robust citations, collection-scoped execution, and graceful degradation on empty evidence. 

E6 does NOT prove factual correctness or eliminate hallucinations. Those concerns belong to later evaluation/validation work.

## Architecture & Request Flow
The Personal RAG flow builds upon E5's vector retrieval capabilities. The flow acts strictly in a one-way progression without loopbacks or internal LLM-driven filtering.

```text
User Question -> PersonalRAGService.answer()
    ↓
E5 Personal Vector Retrieval (VectorSearchService.search_personal)
    ↓
Top-K Personal Chunks (PersonalRetrievalResult)
    ↓
Context Builder (PersonalContextBuilder.build)
    ↓
LLM Generation (LLMService.generate with prompt_type='personal')
    ↓
PersonalAskResponse (Grounded Answer + Document/Page Sources)
```

## Security Boundaries & Collection Isolation
- **Collection Isolation**: RAG operates entirely downstream of the E5 vector search. Because E5 inherently isolates data by `collection_id` in SQL (`AND d.collection_id = %s`), the RAG context cannot possibly contain data outside the specified collection.
- **Scientific Corpus Isolation**: E5 explicitly enforces `paper_id IS NULL`, preventing scientific corpus chunks from entering the Personal RAG context.
- **Document Filtering**: If a `document_id` is supplied to restrict search, it remains subordinate to `collection_id` isolation.

## Source Construction & Page Citation Handling
Sources are built deterministically from the metadata returned by E5 PostgreSQL queries (which preserved page-boundaries in E3). 
- Citations in the final response refer to these concrete source IDs (e.g. `[1]`, `[2]`). 
- Page numbers are formatted directly into the context given to the LLM.
- We do **not** ask the LLM to invent its own source IDs, filenames, or page numbers. The authoritative source metadata is maintained entirely in the Python application and database layer.

## Empty Evidence Behavior
If E5 returns zero chunks for a query, the `PersonalContextBuilder` immediately short-circuits. The LLM generation is skipped entirely, and the service returns a safe default string: *"I could not find any relevant information in your personal documents to answer this question."*

## What E6 Deliberately Does NOT Implement
- Advanced answer validation (LLM-as-judge evaluation, hallucination classifiers)
- Factual correctness scoring
- UI integration (FastAPI, Streamlit, routing modifications)
- Auth changes (RLS, full authorization systems)
- Duplicate RAG infrastructure for the scientific corpus

## Tests
A focused suite of unit tests (`tests/test_e6_rag.py`) asserts the strict requirements:
- Relevant context produces proper LLM answers
- Citations map 1:1 to database metadata
- Queries against Collection A cannot access Collection B
- Empty retrievals safely default without crashing or hallucinating
- Database state remains unchanged (idempotent RAG calls)

## Limitations
- Grounding depends entirely on the accuracy and capability of the underlying LLM; the system does not dynamically verify whether the LLM hallucinated beyond the provided context in this phase.
- Only simple top-k semantic search from E5 is used (no reranking or hybrid search was added in this phase).
