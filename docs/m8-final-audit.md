# Phase 5 — M8 Final Audit

## 1. Before/After Architecture
* **Before**: Context boundaries were naively calculated using `len(text) / 4`. Citations were nonexistent; LLM just dumped text, and the backend blindly appended all retrieved sources to the API response.
* **After**: Context is explicitly mapped to the `cl100k_base` tokenizer via `tiktoken`. `[N]` references are deterministically injected into the LLM context. The LLM is strictly prompted to use `[N]` inline, and the backend verifies these citations on the fly, safely stripping hallucinations.

## 2. Tokenization Approach
* Integrated `tiktoken` (cl100k_base).
* Token counts are precisely computed per-chunk before string concatenation.

## 3. Token Budget Calculation
* Standard budget is enforced explicitly.
* An `effective_budget` safely subtracts 500 tokens from the top-line limit to guarantee ample room for system prompts, question text, and generation limits.

## 4. Context Truncation Strategy
* Deterministic top-down inclusion. Once a chunk's exact token length would push the cumulative sum over `effective_budget`, that chunk and all lower-ranked chunks are deterministically excluded.

## 5. Citation Numbering Design
* Sources are dynamically assigned 1-based indices (e.g., `[1]`, `[2]`). 
* The prompt is explicitly crafted to forbid multiple formats and strictly require `[N]`.

## 6. Citation Validation Design
* `CitationValidator` uses a regex regex `r'\[(\d+)\]'` to intercept references.
* Citations where `N < 1` or `N > max_source_id` are completely stripped from the final text before being served to the user.

## 7. SSE Compatibility
* Validation is cleanly integrated into `RAGService.stream_answer`.
* For streaming, a short-lived character buffer holds pending `[` sequences. This allows real-time validation without breaking chunk streams or causing UI tearing when a hallucinated `[999]` tries to arrive.

## 8. Test Results
* Added explicit token budget tests, edge-case citation stripping tests, and streaming buffer tests.
* The complete suite passed with 88 / 88 tests.

## 9. Phase 4 Regression Verification
* The Phase 2 search algorithms remain fundamentally untouched.
* Legacy `/ask` operations remain compatible and fully pass backward-compatibility mocks.

## 10. Database Integrity
* Verified untouched. The system operates fully statelessly with respect to Postgres.

## 11. Security Verification
* No API keys, stack traces, or internal DB schemas are logged or returned to the user in the SSE failure paths.
* `.env` remains untracked.

## 12. Known Limitations
* Weaker models (e.g., 7B parameter open-source variants) may occasionally fail to format citations as `[N]` despite strict prompting, relying instead on `(Author, Year)`. Such anomalies are currently ignored rather than re-written.
