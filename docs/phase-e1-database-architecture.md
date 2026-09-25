# Phase E1: Personal Document Intelligence Database Architecture

## 1. Why PQAI Needs Collections
To evolve PQAI into a multi-tenant Personal Document Intelligence system (PQAI 2.0), the system must explicitly track ownership and collection boundaries. Blindly throwing personal documents into the existing global `papers` schema would destroy the integrity of the scientific corpus and leak private documents across users.

## 2. Why Personal Documents Share the Chunks/Embedding Infrastructure
PQAI already possesses a highly optimized Hybrid Retrieval pipeline (Vector search via `pgvector` + Keyword search via `to_tsvector` -> RRF -> Cross-Encoder). Re-implementing this entire pipeline for a separate `personal_chunks` table would violate DRY principles (Rule 8: Do not duplicate retrieval logic). Instead, personal documents and scientific papers must share the `chunks` and `chunk_embeddings` tables, enabling the existing retrieval logic to serve both corpora transparently.

## 3. XOR Source Architecture
To safely share the `chunks` table without breaking strict referential integrity, we implemented an Exclusive Arc (XOR) architecture:
- Scientific chunks contain `paper_id = UUID` and `document_id = NULL`.
- Personal chunks contain `paper_id = NULL` and `document_id = UUID`.

This is enforced at the database level by dropping the `NOT NULL` constraint on `paper_id` and adding:
```sql
CHECK (num_nonnulls(paper_id, document_id) = 1)
```

## 4. `users` → `collections` → `documents` Relationships
The schema introduces the "tenant discriminator" pattern:
- **`users` (id, username, created_at)**
- **`collections` (id, user_id, name, created_at)** - Owned by a user.
- **`documents` (id, collection_id, filepath, filename, content_hash, created_at, modified_at)** - Owned by a collection.

Foreign keys with `ON DELETE CASCADE` ensure that deleting a user or collection safely purges all associated documents and their corresponding chunks/embeddings.

## 5. Scientific Corpus Treatment
The existing 195-paper scientific corpus remains untouched in the `papers` table. Their chunks retain their `paper_id` references. Global retrieval queries against the scientific corpus will implicitly (or explicitly) filter for `paper_id IS NOT NULL`.

## 6. Authorization Model
The LLM and Router **must not grant authorization**. The planned architecture flow (to be implemented in E5/E6/E8) is:
1. Client requests a search within `collection_ids = [A, B]`.
2. The FastAPI layer (or a centralized authorization service) verifies that the current user owns collections A and B.
3. Only the authorized collection IDs are passed down to the Vector and Keyword search repositories, filtering the candidate generation step (`WHERE document_id IN (...)`).

**IMPORTANT CLARIFICATION:**
E1 establishes the database-level structural separation for this isolation. **E1 does NOT yet provide** complete API authorization enforcement, collection-aware retrieval, or cross-user security enforcement. Do not assume `WHERE collection_id = ...` is already protecting users, as the retrieval logic modifications belong to later phases.

## 7. Why RLS is Deferred
PostgreSQL Row-Level Security (RLS) is **DEFERRED**.

PQAI currently lacks an established authenticated session identity and transaction-local tenant context. Application-level authorization is therefore the current planned approach for this extension stage. RLS can be evaluated later when the authentication/session model exists.

## 8. Current Lack of Production Authentication
The current PQAI API does **not** have real authentication (no JWTs, sessions, etc.). We do not pretend the system has production authentication at this stage.

## 9. Future Authentication Boundary
For E1, we establish a local/development ownership model. The API must eventually accept a secure token to identify `current_user`. Arbitrary client-supplied `user_id=some_other_user` payloads will not be trusted. The client will only supply `collection_ids`, and the server will enforce ownership.

## 10. Migration Strategy
`db/migrations/003_personal_collections.sql` executes the creation of the new tables, the addition of `document_id` to `chunks`, the dropping of `NOT NULL` on `paper_id`, and the addition of the XOR CHECK constraint within a safe transaction.

## 11. Data Preservation Verification
Before the migration, the database contained:
- 195 papers
- 867 authors
- 38 categories
- 351 chunks
- 1053 chunk_embeddings

After the migration, these counts were manually verified to be completely preserved. The schema change gracefully allowed existing chunks with `paper_id != NULL` and `document_id = NULL` to coexist with the new rules.

## 12. Security Limitations
- `filepath` in the `documents` table is metadata only at E1. Absolute filesystem paths are not exposed through arbitrary API responses.
- `content_hash` is intended to be the SHA-256 of the actual file bytes to detect duplicates.

## 13. What E1 does NOT implement
**IMPLEMENTED IN E1:**
- Multi-tenant Database Schema
- Exclusive Arc constraint on `chunks`
- Preservation of the 195-paper scientific corpus

**PLANNED FOR E2+ (NOT IN E1):**
- Document ingestion and file uploading
- PDF extraction
- Chunking logic for personal documents
- Embedding generation for personal documents
- Context formatting for personal chunks in the LLM prompt
