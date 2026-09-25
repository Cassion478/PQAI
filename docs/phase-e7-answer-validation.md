# Phase E7: Personal Document Answer Validation

## Objective
Phase E7 adds an authoritative answer validation layer directly downstream from E6 Personal Document RAG. Its primary goal is to determine if the generated answer is adequately supported by the provided context. E7 preserves the robust deterministic structure of E6 and only operates on the retrieved evidence block. It identifies statuses: `SUPPORTED`, `INSUFFICIENT_EVIDENCE`, `UNSUPPORTED`, `INVALID_CITATION`, and `VALIDATION_UNAVAILABLE`.

**E7 does NOT guarantee hallucination-free answers.** It probabilistically evaluates support *relative only to the supplied personal-document evidence*.

## Architecture & Request Flow
The architecture executes linearly. The validation block is completely downstream of answer generation. E7 introduces `PersonalAnswerValidator`, injecting the shared `LLMService` as the semantic engine.

```text
User Question -> PersonalRAGService.answer()
    ↓
E5 Personal Vector Retrieval 
    ↓
E6 Context Builder 
    ↓
LLM Generation 
    ↓
E7 Validation (PersonalAnswerValidator.validate)
    ├─ Deterministic Empty Evidence Rule -> INSUFFICIENT_EVIDENCE
    ├─ Deterministic Citation Rule -> INVALID_CITATION (verifies [N] mapping)
    └─ Semantic LLM Judge -> SUPPORTED / UNSUPPORTED / INSUFFICIENT_EVIDENCE
    ↓
PersonalAskResponse (Includes `.validation` payload)
```

## Evidence Boundary & Collection Isolation
Validation receives **only evidence retrieved by E5/E6**. 
- No additional filesystem reading occurs.
- No new unrestricted vector search occurs. 
- Validation respects the existing E5 `collection_id` boundaries seamlessly because it purely consumes E6 outputs.

## Citation & Source Validation
E7 reinforces E6's deterministic source IDs.
- The validator extracts citations like `[1]` and `[2]` from the generated answer text.
- If the model invents a citation ID (e.g., `[999]`) that doesn't correspond directly to the authoritative database-retrieved chunks represented in `sources`, E7 immediately triggers an `INVALID_CITATION` fallback and returns detailed reasoning.

## Validation States
- **SUPPORTED**: Generated claims can be reasonably verified using the provided context chunks.
- **UNSUPPORTED**: Generated answer makes explicit claims not found in context (hallucinations relative to the source).
- **INSUFFICIENT_EVIDENCE**: No chunks were provided, the context token budget bypassed them, or the semantic validator accurately recognized the context wasn't enough.
- **INVALID_CITATION**: The model hallucinates metadata or creates fake source integers.
- **VALIDATION_UNAVAILABLE**: The semantic model failed to return an expected keyword or threw a network error. (Validation failure never silently converts to SUPPORTED).

## Limitations
- E7 uses an LLM to evaluate semantics. It is probabilistic and may make mistakes.
- It does not verify absolute factual truth against the entire internet, nor does it run a second overarching search. 
- It does not score answers on a scale (no confidence intervals).

## Testing
Unit tests in `tests/test_e7_validation.py` explicitly mock the validator LLM. 
Test coverage ensures deterministic citations correctly reject fake sources, empty evidence immediately produces `INSUFFICIENT_EVIDENCE`, and the `UNSUPPORTED` state parsing works properly without substring errors. All existing E6 isolation tests and scientific RAG behaviors remain 100% backward compatible.
