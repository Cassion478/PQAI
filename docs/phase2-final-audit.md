# Phase 2 — Final Closeout Audit

## 1. Phase 2 Status
**COMPLETE**

## 2. Milestone Status
* M1 — Foundation / Database       ✅
* M2 — Ingestion                   ✅
* M3 — Retrieval                   ✅
* M3B — Evaluation Dataset         ✅
* M4 — Cross-Encoder               ✅
* M4B — Hard Evaluation            ✅
* M5 — First-Stage Retrieval       ✅

## 3. Final Architecture
```text
Query
  ↓
Vector Search + Keyword Search
  ↓
Hybrid RRF
  ↓
Paper-Level Sibling Expansion
  ↓
Candidate Pool
  ↓
Cross-Encoder
  ↓
Final Top-K
```

## 4. Test Results
* Total tests: 19
* Passed: 19
* Failed: 0
* Errors: 0
* Runtime: ~146.15s (Includes full model load in API tests)

## 5. Database Integrity
* Papers: 197
* Chunks: 354
* Embeddings: 354
* Authors: 867
* Categories: 38
* Duplicates: 0
* Orphan Chunks: 0
* Orphan Embeddings: 0
* Papers w/o Chunks: 0
* Chunks w/o Embeddings: 0
* Dimensions: [384]
* Empty Titles: 0
* Empty Abstracts: 0

## 6. Evaluation Status
The final 52-query evaluation completed successfully.
* **M4B Hard Queries**: Demonstrated that Cross-Encoder reranking significantly boosts performance compared to standard vector/keyword retrieval.
* **M5 Sibling Expansion**: Candidate Recall@50 improved from 0.9186 to 0.9884 (recovering 6 out of 7 missing target chunks). 
* Final End-to-End Recall@5 improved from 0.8269 (M4 baseline) to 0.8462 (M5 Sibling Expansion + CE).
* Final End-to-End MRR improved from 0.9096 to 0.9166.

## 7. Known Non-Blocking Issues
* **Hugging Face Authentication Warning**: Local execution raises `Warning: You are sending unauthenticated requests to the HF Hub.` This is harmless because the model weights are cached locally. No hardcoded token was added to avoid leaking secrets.
* **Database Connection Timeout on CPU Evaluation**: Running the Cross-Encoder sequentially over 52 queries takes ~3 minutes on CPU. The main thread blocks, which can cause PostgreSQL to drop the idle connection (`Software caused connection abort`). This was fixed in evaluation scripts using standard reconnects, but should be managed with proper connection pool health checks if run in long-blocking API environments.
* **Multi-worker Concurrency**: The current `CrossEncoderService` loads the model globally. A multi-worker ASGI setup will load it into memory per process. Thread-safety inside a single process is handled by sequential execution for now.

## 8. Phase 3 Boundary
Phase 3 (LLM/RAG/UI generation) has **NOT** been implemented. 
The repository at the end of this task contains a stable retrieval foundation ready for Phase 3.
