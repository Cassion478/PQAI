# Original PQAI Master Plan — Phase 18: Testing & Observability

## 1. Objective
The objective of Phase 18 is to make the PQAI system measurable, observable, testable, and debuggable without altering the core logic established in Phases 15–17. This phase will establish a robust testing suite that covers the complete pipeline and introduce observability infrastructure (OpenTelemetry, Prometheus, MLflow) to monitor application performance, track experiments, and ensure stability in production-like conditions.

## 2. Current Repository Baseline
*   **Git State**: The repository is currently on the unmerged `feature/phase17-streamlit` branch.
*   **Project Structure**: Well-organized into `api/`, `config/`, `db/`, `evaluation/`, `generation/`, `ingestion/`, `retrieval/`, `tests/`, `ui/`, and `utils/`.
*   **Pipeline Elements**: Query Router, Hybrid Retrieval, Reranking, Context Construction, LLM Generation, Query Rewriting, Conversation Memory, NL-to-SQL, API, and Streamlit UI are fully implemented.
*   **Dependencies**: Core packages include FastAPI, Pydantic, Uvicorn, psycopg, FastEmbed, SentenceTransformers, OpenAI, Streamlit, and pandas. Observability packages are not currently present.

## 3. Existing Testing Infrastructure
*   **Test Count**: Exactly 309 tests exist currently (collected via `pytest --collect-only`).
*   **Coverage Areas**: Existing tests cover the API layer, database migrations, retrieval algorithms (vector, keyword, hybrid), LLM fallback, NL-to-SQL security, context building, citations, and the UI API client.
*   **Testing Tools**: `pytest`, `unittest`, `unittest.mock`.

## 4. Existing Observability Infrastructure
*   **Logging**: Basic standard Python `logging` configured in `config/logger.py` reading from `config.yaml`.
*   **Tracing/Metrics**: None.
*   **Experiment Tracking**: None.
*   **Telemetry**: A basic custom telemetry structure exists in `tests/test_telemetry.py` testing request spans, but no standardized distributed tracing is implemented.

## 5. Architecture Overview
Phase 18 introduces observability side-by-side with the existing PQAI architecture:
*   **OpenTelemetry**: Instruments the pipeline execution path (FastAPI -> Router -> Retrieval -> LLM).
*   **Prometheus**: Exposes a `/metrics` endpoint on the FastAPI application.
*   **MLflow**: Records configuration, hyperparameter choices, and latency metrics for RAG/retrieval experiments (distinct from Phase 19 System Evaluation).

## 6. Testing Strategy
*   **Unit Tests**: Continue testing isolated components (e.g., new OpenTelemetry interceptors).
*   **Integration Tests**: Ensure the full pipeline (Router -> Hybrid Merge -> Reranking -> Context -> LLM) connects properly with mocked LLM providers.
*   **Observability Tests**: Verify that telemetry contexts are created, metrics increment, and MLflow tracks correctly when enabled.
*   **End-to-End Tests**: Ensure the Streamlit UI can still hit the FastAPI endpoints and receive valid responses with observability running transparently in the background.
*   **Mocking**: LLM external calls and MLflow tracking servers must be mocked in automated testing to prevent flaky tests and external dependencies.

## 7. OpenTelemetry Plan
**What should be traced?**
1.  **FastAPI Request (`api/app.py`)**: Incoming HTTP requests.
2.  **Query Router (`generation/router.py`)**: Classification intent and confidence.
3.  **Hybrid Retrieval (`retrieval/hybrid_search.py`)**: Sub-spans for Vector and Keyword search latencies.
4.  **Reranking (`retrieval/reranker.py`)**: Reranking latency.
5.  **Context Construction (`generation/context_builder.py`)**: Number of chunks/papers processed and token counts.
6.  **LLM Generation (`generation/llm_service.py`)**: Provider, model name, and generation latency.

**Implementation**: Use `opentelemetry-api` and `opentelemetry-sdk`. Use standard context managers (`tracer.start_as_current_span()`).

## 8. Prometheus Metrics Plan
**Metrics to expose via a `/metrics` endpoint:**
*   `pqai_requests_total`: Counter (Labels: `endpoint`, `method`, `status_code`)
*   `pqai_request_duration_seconds`: Histogram (Labels: `endpoint`)
*   `pqai_route_decisions_total`: Counter (Labels: `route_type`)
*   `pqai_llm_generation_seconds`: Histogram (Labels: `provider`, `model`)
*   `pqai_retrieval_results_count`: Histogram (Number of chunks retrieved)

**Implementation**: Use `prometheus_client`. Expose the endpoint in `api/app.py`.

## 9. MLflow Plan
**What should be tracked?**
*   **Parameters**: Retrieval `top_k`, Hybrid `rrf_k`, LLM `provider`/`model`, embedding dimensions.
*   **Metrics**: Average retrieval latency, average LLM latency per session.
*   **Use Case**: Used strictly for experiment tracking of configuration variants during development and offline evaluation, NOT for production request logging.

**Implementation**: Integrate `mlflow` conditionally via `config/settings.py`. Do NOT build the Phase 19 `SystemEvaluator` here.

## 10. Configuration Plan
*   **Environment Variables**: `OBSERVABILITY_ENABLED=true/false`, `MLFLOW_TRACKING_URI`.
*   **Settings Updates**: Add observability configurations to `config/settings.py` (e.g., sampler rates, active providers).
*   **Behavior**: When `OBSERVABILITY_ENABLED=false`, all OpenTelemetry and MLflow logic must no-op instantly without performance penalty.

## 11. Security & Privacy
*   **No Secret Leaks**: OpenTelemetry span attributes and MLflow params MUST NOT log `API_KEY`s (OpenAI, Gemini), database passwords, or JWT tokens.
*   **SQL Security**: NL-to-SQL telemetry must log the execution time but must NOT bypass the existing SQL security validator.
*   **PII**: User conversation history should be scrubbed or excluded from global telemetry exports if applicable.

## 12. Performance Considerations
*   **Lightweight Instrumentation**: OpenTelemetry must use asynchronous, non-blocking exporters.
*   **Sampling**: Tracing should support probabilistic sampling (e.g., 10%) if deployed to high-throughput environments.
*   **Fail-Safe**: If the telemetry collector or MLflow server is down, the FastAPI application must gracefully catch the error and continue serving RAG answers.

## 13. File/Module Changes
*   `config/settings.py`: Add telemetry/MLflow configuration flags.
*   `utils/telemetry.py` (NEW): Centralize OpenTelemetry setup and tracer initialization.
*   `utils/metrics.py` (NEW): Define Prometheus Counters and Histograms.
*   `api/app.py`: Mount Prometheus `/metrics` endpoint; initialize tracing in lifespan.
*   `generation/router.py`, `retrieval/hybrid_search.py`, `generation/llm_service.py`: Add `@tracer.start_as_current_span` decorators or context managers.
*   `evaluation/experiment_tracker.py` (NEW): Wrapper around MLflow to prevent hard-coupling.
*   `tests/test_observability.py` (NEW): Verify tracing and metrics behavior.

## 14. Dependency Changes
Additions to `requirements.txt`:
*   `opentelemetry-api` (Tracing API)
*   `opentelemetry-sdk` (Tracing SDK)
*   `opentelemetry-instrumentation-fastapi` (Auto-instrumentation for API)
*   `prometheus-client` (Metrics exposition)
*   `mlflow` (Experiment tracking)

*No installations will be performed during this planning phase.*

## 15. Implementation Sequence
1.  **Step 1: Configuration & Dependencies**: Update `config/settings.py` and `requirements.txt` (local only).
2.  **Step 2: Prometheus Metrics Foundation**: Create `utils/metrics.py`, define core metrics, mount `/metrics` in FastAPI.
3.  **Step 3: OpenTelemetry Foundation**: Create `utils/telemetry.py` and instrument `api/app.py`.
4.  **Step 4: Pipeline Instrumentation**: Decorate key pipeline functions (Router, Retrieval, Context, LLM).
5.  **Step 5: MLflow Integration**: Build the lightweight `experiment_tracker.py` wrapper.
6.  **Step 6: Testing**: Write `test_observability.py` and ensure the 309 existing tests still pass.
7.  **Step 7: Verification**: Manual verification of metrics and traces.

## 16. Testing & Verification Plan
*   **Run existing tests**: Ensure `pytest tests/` returns 309 passing tests.
*   **Run new tests**: Verify new observability tests pass.
*   **Linting**: Ensure `git diff --check` is clean.
*   **Dependency Check**: Ensure `pip check` is clean.

## 17. Acceptance Criteria
*   The system exposes a `/metrics` endpoint with valid Prometheus data.
*   OpenTelemetry spans correctly capture latency across the RAG pipeline.
*   MLflow tracking can be enabled/disabled via configuration.
*   No secrets are leaked in traces, metrics, or logs.
*   The application continues to function normally if observability backends are unavailable.
*   All 309+ existing tests pass.

## 18. Phase Boundary / Out-of-Scope
*   **NOT Phase 18**: Streamlit UI redesign, RAG/Retrieval algorithmic changes, Database schema changes, Phase 19 SystemEvaluator (RAGAS/TruLens integration), Final project documentation.

## 19. Git Branch & PR Strategy
*   **Current State**: We are on `feature/phase17-streamlit` which is unmerged.
*   **Strategy**: To keep Phase 18 isolated, a new branch `feature/phase18-observability` should be created from `main`.
*   **PR Management**: The Phase 18 PR will strictly contain observability and testing infrastructure changes, avoiding entanglement with unmerged Phase 17 UI code.

## 20. Risks & Mitigations
*   **Risk**: Telemetry latency degrades user experience. **Mitigation**: Use asynchronous exporters and sampling.
*   **Risk**: MLflow server dependency causes test failures. **Mitigation**: Thoroughly mock MLflow in all automated tests.

## 21. Expected Final State
PQAI will possess a professional-grade observability stack that exposes vital health, performance, and usage metrics, fully preparing the repository for the rigorous evaluation methodologies required in Phase 19.
