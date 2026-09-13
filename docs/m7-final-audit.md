# Phase 5 — M7 Final Audit

## 1. Before/After Architecture
* **Before**: The RAG system treated every API request statelessly. `POST /ask` and `POST /chat` resolved queries exactly as sent, causing pronoun/context failures (e.g., "Who proposed it?") against the vector database.
* **After**: The RAG backend employs a `ConversationMemory` and a `QueryRewriter`. By passing a `session_id`, the API dynamically rewrites ambiguous user follow-ups into standalone semantic search queries ("Who proposed the Transformer architecture?") using the conversation history, then feeds that pristine query into the frozen Phase 2 RAG algorithms.

## 2. Memory Design
* `ConversationMemory` is implemented as a lightweight dict mapping `session_id` to lists of interaction turns.
* Isolated from the Postgres retrieval database completely.

## 3. Query Rewriting Design
* Implemented via `QueryRewriter` calling `LLMService`.
* Given a strict prompt, it isolates contextual pronouns and safely resolves them without hallucinating scientific facts.
* If a query is already standalone, it effectively acts as a pass-through.

## 4. Bounded-History Policy
* Set via `CONVERSATION_MAX_TURNS` (defaulting to 10). Memory silently trims oldest turns, maintaining deterministic prompt sizes and defending against infinite context growth.

## 5. API Changes
* `AskRequest` schema now accepts an optional `session_id` property.

## 6. SSE Compatibility
* Tested and preserved. Multi-turn responses via `POST /chat` resolve via query rewriting, retrieve correctly, and yield the identical `sources -> token -> done` protocol defined in M6.

## 7. Citation Compatibility
* Tested and preserved. Multi-turn responses successfully apply M8's `CitationValidator` token buffer to strip out-of-bounds citations dynamically.

## 8. Tests
* **Total Regression Baseline**: 88
* **New M7 Tests Added**: 12 (Session creation, bounded limits, query resolution, retrieval injection, backward compatibility overrides)
* **Total Final Pass Count**: 100 / 100

## 9. Database Integrity
* Verified untouched. Read-only usage maintained. 197 papers, 354 chunks.

## 10. Security Checks
* API keys are not serialized, stored in `ConversationMemory`, or emitted in SSE.
* `.env` properly ignored.
* Zero trailing whitespaces across all modified files.

## 11. Known Limitations
* Since memory is strictly in-process Python memory, restarting the FastAPI uvicorn worker will flush active sessions. M10 (Production Hardening) may migrate this to Redis or a Postgres table if persistence across restarts is strictly required.
