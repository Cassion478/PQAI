# Phase E3: Document Chunking

## 1. Objective
Phase E3 implements a deterministic, page-aware text chunker tailored for personal documents. It serves as the bridge between E2's file ingestion/extraction layer and E4's embedding generation layer.

## 2. Relationship to E2
E3 natively integrates with the `DocumentIngestionService` introduced in E2. Once E2 successfully validates, extracts (`DocumentPage`), hashes, and persists the raw document metadata, E3 immediately chunks those pages and persists the chunks inside the same transaction.

## 3. Input & Output
- **Input:** A `document_id` and a list of `DocumentPage` objects (page number + text).
- **Output:** A list of `DocumentChunk` objects persisted to the `chunks` table.

## 4. Chunking Algorithm
E3 implements a straightforward **deterministic word-split chunker**:
- The PDF text is normalized by splitting on arbitrary whitespace.
- Words are aggregated while maintaining an internal map linking each word back to its source page.
- Slices of `target_words` are extracted, moving forward by `target - overlap` words per iteration.

## 5. Configuration Defaults
- **Chunk Size:** 250 words.
- **Overlap:** 30 words.
*(Note: These are engineering defaults designed to produce reasonable LLM context windows, not scientifically proven optimal values. Adjustments are expected in future phases if needed.)*
**Validation:** The chunker rigorously validates configuration. It rejects invalid setups (e.g., `target_words <= 0` or `overlap_words >= target_words`) with an explicit `ValueError` rather than silently allowing pathological chunking.

## 6. Page Metadata Handling
E3 never flattens a PDF into a single blind string. Each chunk natively records a `page_numbers` array. 
- If a chunk resides entirely on page 4, its metadata is `[4]`.
- If a chunk crosses a boundary, its metadata is `[4, 5]`.
This array is persisted to PostgreSQL and will be heavily utilized in later phases to map generated LLM answers back to accurate citations.

## 7. Whitespace Normalization
Because PDFs often contain arbitrary artifacts (e.g., hardline breaks mid-sentence, multiple spaces, tab characters), E3 automatically normalizes these during the split. No semantic altering, LLM summarization, or paraphrasing occurs.

## 8. Determinism Guarantees
For any identical set of pages and configuration parameters, E3 guarantees identical chunks, identical indexing orders, and identical page metadata across repeated runs.

## 9. Empty-Page Behavior
Empty pages or whitespace-only pages are silently bypassed during the word extraction phase. They do not produce "ghost chunks." 

## 10. Persistence Behavior
Chunks are written directly to the existing `chunks` table using the Exclusive Arc (XOR) logic established in E1:
- `document_id` = UUID (Personal Document ID)
- `paper_id` = NULL
- Database constraint: `UNIQUE (document_id, chunk_index, chunking_strategy)`

## 11. What E3 Does NOT Implement
E3 strictly prepares the dataset. It explicitly **does not** implement:
- Embedding generation
- Vector index insertion (HNSW / `pgvector`)
- Keyword or hybrid search logic
- Retrieval-Augmented Generation (RAG)
- Streamlit UI integrations
- Multi-user authentication/RLS

## 12. Preparing for Phase E4 (Embeddings)
With E3 complete, the database now contains structured, clean textual chunks uniquely mapped to specific pages of a personal document. Phase E4 can now seamlessly select `WHERE document_id = X AND embedding IS NULL` and batch-process the embeddings.
