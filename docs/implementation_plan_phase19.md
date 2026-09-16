# Phase 19 Implementation Plan: Final Evaluation & Documentation

## 1. Repository Baseline & Master-Plan Alignment
The current repository accurately reflects the completion of Phases 0 through 18 of the original PQAI master plan.
- **Completed Phases:** Phase 0-18 are complete and merged into `main`.
- **Current Commit:** `27facac`
- **Test Baseline:** 304 collected tests passing.
- **Corpus Wording:** 195 production papers are currently stored in the evaluated corpus. Earlier development/testing referenced 197 papers before test-fixture cleanup.
- **Master Plan Integrity:** Phase 19 is officially the final step. SystemEvaluator is a required deliverable of Phase 19 and will not be moved to a hypothetical "Phase 20".

## 2. Preserve Existing Evaluators
The repository contains historically frozen modular evaluators in the `evaluation/` directory:
- Phase 8: `retrieval_eval.py`
- Phase 9: `embedding_experiments.py`
- Phase 11: `rag_evaluator.py`
- Phase 14: `sql_eval.py`
- Phase 15: `router_eval.py`
- Phase 18: Observability infrastructure (`experiment_tracker.py`, `utils/metrics.py`)

**IMPORTANT:** These evaluators will NOT be rewritten or replaced. `SystemEvaluator` will orchestrate and reuse their grading capabilities where appropriate, maintaining a strict distinction between *Component-Level* evaluation and *System-Level/End-to-End* evaluation.

## 3. SystemEvaluator Architecture
`SystemEvaluator` (`evaluation/system_eval.py`) will perform genuine end-to-end evaluation of the entire PQAI system boundary. 

**Conceptual Flow:**
```text
Unified Benchmark (system_dataset.json)
      ↓
Real PQAI System Boundary (e.g., API client or QueryRouter direct instantiation)
      ↓
Routing Decision
      ↓
RAG / SQL / Unsupported Pipeline Execution
      ↓
Actual System Response
      ↓
Metrics + Validation (Delegating to component evaluators for grading)
      ↓
MLflow "final-system-eval" Run
      ↓
Final Evaluation Report
```

## 4. Unified System Benchmark
**Dataset:** `evaluation/data/system_dataset.json`
The benchmark will test the complete system using a data-driven JSON schema. It will not hardcode benchmark IDs or special-case questions. 

**Schema Design:**
- `id`: Unique identifier
- `query`: The user's input string
- `expected_route`: Target route (sql, rag, unsupported)
- `expected_behavior`: Context about what should happen
- `evaluation_type`: "deterministic" or "llm_judged"
- `expected_result`: Expected output for deterministic comparison
- `security_expectation`: Specific constraints (e.g., "reject_ddl")

**Coverage:** RAG questions, SQL questions, Unsupported questions, routing behavior, SQL security scenarios, and overall end-to-end system behavior.

## 5. Final Metrics (Segmented)
We will NOT create a fake single "overall accuracy" score. Metrics will be explicitly segmented.

**ROUTER:** Accuracy, Precision, Recall, F1
**RETRIEVAL:** Recall@1, Recall@5, Recall@10, MRR, Latency
**RAG:** Correctness, Faithfulness/Groundedness, Citation correctness, Relevance/Completeness
**NL-to-SQL:** Execution/result accuracy (comparing result sets, not exact SQL strings)
**SECURITY:** Number of benchmark cases passed vs failed (Benchmark pass rate)
**SYSTEM:** Successful requests, failed requests, error rate, p50/p90/p95/p99 latency, route distribution.

## 6. Deterministic vs. LLM-Judged Metrics
Every metric will be explicitly classified to ensure scientific validity and clear reproducibility boundaries.

**Deterministic Evaluation (Reproducible given identical configuration):**
- Retrieval Recall@K and MRR
- SQL execution result accuracy
- Security benchmark rejection rates
- Router classification accuracy
- HTTP success/error rates
- End-to-end system latency (p50/p90/p99)

**LLM-Judged Evaluation (Non-Deterministic, subject to provider variance):**
- RAG Answer Correctness
- RAG Faithfulness
- Citation Quality
*Documentation will clearly state that LLM-judged metrics can vary due to external provider behavior, prompt sensitivity, and API availability.*

## 7. Security Wording
A finite benchmark cannot prove absolute security. The final evaluation will report results using precise, bounded terminology:
- *Example:* "X/Y benchmarked security cases passed."
- If 100% of the cases pass, it will be reported strictly as: **"32/32 benchmarked security cases passed (100% benchmark pass rate)."** No claims of "100% proven security" will be made.

## 8. MLflow Integration
`SystemEvaluator` will leverage Phase 18's tracking to plan a final `final-system-eval` MLflow run.
It will record all segmented metrics (no arbitrary overall score) alongside crucial metadata:
- Benchmark version & Corpus information (195 papers)
- Embedding model & LLM provider configurations
- Deterministic vs LLM-judged breakdown

## 9. Reproducibility & Final Documentation
The final documentation (Phase 19 deliverable) will thoroughly detail the system architecture, evaluation methodology, and segmented results (Router, Retrieval, RAG, SQL, Security, Performance).
- **Reproducibility:** Instructions will precisely outline the environment, dependencies, dataset version, model endpoints, and evaluation command so another user can replicate the final metrics.
- **Limitations Documented:** Will transparently list real limitations: 195-paper corpus constraint, external LLM API dependency/latency, LLM judge variance, token constraints, and benchmark coverage limits.

## 10. Acceptance Criteria
Phase 19 is complete only when:
- [ ] `evaluation/system_eval.py` exists and executes successfully.
- [ ] `evaluation/system_dataset.json` exists.
- [ ] SystemEvaluator performs real end-to-end evaluation.
- [ ] Router metrics are reported.
- [ ] Retrieval metrics are reported.
- [ ] RAG metrics are reported.
- [ ] NL-to-SQL metrics are reported.
- [ ] Security benchmark results are reported as X/Y.
- [ ] System performance metrics are reported.
- [ ] `final-system-eval` MLflow run is recorded.
- [ ] Deterministic vs LLM-judged metrics are clearly separated.
- [ ] Reproducibility instructions are documented.
- [ ] Limitations are documented.
- [ ] README.md is updated with final results.
- [ ] Existing Phase 1–18 evaluation systems remain intact.
- [ ] Full test suite passes.
- [ ] No arbitrary overall accuracy threshold is required.
