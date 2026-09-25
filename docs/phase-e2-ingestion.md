# Phase E2: Document Ingestion Foundation

## 1. Scope
Phase E2 establishes the file ingestion pipeline for PQAI 2.0 Personal Document Intelligence. It safely accepts a file, validates it, computes its SHA-256 hash, extracts page-aware text, and persists a metadata record in the database.

## 2. Supported Format (PDF-Only MVP)
The E2 MVP exclusively supports `.pdf` files. Other formats (.txt, .md, .docx) are intentionally deferred to future extension phases.

## 3. Parser Choice (PyMuPDF)
PyMuPDF (`fitz`) is used for parsing. It is extremely fast, avoids the heavy dependencies of OCR or unstructured data frameworks, and allows precise page-boundary preservation and error handling.

## 4. Validation Process
Before extraction begins, the pipeline validates:
1. File exists locally.
2. File is a regular file (not a directory).
3. Extension strictly ends in `.pdf`.
4. File is not empty (size > 0).
5. File size is within a configured maximum (default: 50MB).
6. File can actually be parsed by PyMuPDF (i.e., not a disguised ZIP file or corrupt data).
7. PDF is not encrypted/password-protected.

## 5. Hashing Behavior
A SHA-256 hash is deterministically generated from the **actual file bytes** (not the filename or path). This ensures that if the exact same file is renamed, it still produces the same hash.

## 6. Duplicate Policy
Duplicate identity is enforced using: `collection_id + content_hash`.
- **Same collection + same content:** Rejected as duplicate.
- **Different collection + same content:** Allowed.
- **Same filename + different content:** Allowed.
- **Different filename + same content in same collection:** Rejected as duplicate.

## 7. Page-Aware Extraction
Text is extracted while preserving `page_number`. The PDF is not flattened into a single massive string. This allows future phases to trace generated chunks back to their exact source page for precise deterministic citations.

## 8. Database Transaction & Failure Behavior
The pipeline ensures that no "half-created" state exists. The database insertion into the `documents` table occurs entirely within a strict transaction block. 
- If extraction fails (e.g., zero pages, corrupt file, no text), no document record is created.
- The pipeline does not write actual file binaries into the database; `filepath` acts strictly as metadata.

## 9. Privacy and Path Boundary
E2 does not implement an arbitrary remote upload API. It acts as an internal ingestion service. Full document texts and sensitive absolute paths are explicitly excluded from application logs to preserve privacy.

## 10. Authentication Limitation
E1 and E2 do not implement real multi-user authentication. The ingestion pipeline accepts a target `collection_id` and verifies the collection actually exists in the database. It does **not** claim to perform a full JWT/identity authorization check, which is deferred to a future security phase.

## 11. Scanned PDF Limitation
OCR is explicitly not implemented in E2. If a PDF opens successfully but yields zero extracted text (e.g., an image-only scan), the pipeline rejects it with an error indicating no extractable text.

## 12. What E2 Does NOT Implement
E2 cleanly separates file ingestion from retrieval indexing. Therefore, E2 explicitly **does not** implement:
- Document chunking
- Embedding generation
- `pgvector` or keyword vector insertion
- Modifying the Router or `/ask` APIs
- Personal document RAG

## 13. How E3 Will Consume E2 Output
E2 returns a structured `DocumentIngestionResult` containing the `document_id` and a list of `DocumentPage` objects. Phase E3 will consume these page objects, apply a chunking strategy (respecting or crossing page boundaries as configured), and persist the resulting records into the `chunks` table linked to the new `document_id`.
