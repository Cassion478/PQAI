"""
Comprehensive Unit & Integration Test Suite for Phase 15 Query Router Engine.
Tests deterministic classification rules, multi-signal keyword protection, LLM fallback,
error recovery, RouterService dispatch, force_route security guardrails, POST /router API endpoint,
and regression safety of existing endpoints.
"""

import pytest
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient

from generation.router import QueryRouter, RouterService, RouteType, RoutingDecision
from generation.llm_service import LLMService
from generation.sql_service import NL2SQLService
from api.app import app
from api.schemas import RouterRequest, RouterResponse, RouteType as SchemaRouteType
from generation.sql_security import SQLSecurityValidator
from db.migrate import get_connection


class TestDeterministicClassification:

    @pytest.fixture
    def router(self):
        mock_llm = MagicMock(spec=LLMService)
        return QueryRouter(llm_service=mock_llm)

    def test_deterministic_sql_queries(self, router):
        queries = [
            "How many papers are stored in the database?",
            "List all papers published in 2024.",
            "Which authors have written the most papers?",
            "How many papers are in category cs.AI?",
            "How many text chunks are stored in total?",
            "What categories exist in the database?",
            "Count the number of primary categories."
        ]
        for q in queries:
            decision = router.classify_deterministic(q)
            assert decision is not None, f"Query '{q}' should be classified deterministically"
            assert decision.route == RouteType.SQL, f"Query '{q}' should route to SQL, got {decision.route}"
            assert decision.classification_source == "deterministic"

    def test_deterministic_rag_queries(self, router):
        queries = [
            "Explain how transformer attention mechanisms work.",
            "What is the core methodology used in graph neural networks?",
            "Summarize the main findings on Retrieval-Augmented Generation.",
            "How do diffusion models generate realistic images?",
            "Compare the performance of BERT vs RoBERTa architectures.",
            "What are the key limitations of recurrent neural networks?",
            "Which papers propose new evaluation benchmarks?",
            "What is the best way to train a 7B parameter LLM on a single GPU?"
        ]
        for q in queries:
            decision = router.classify_deterministic(q)
            assert decision is not None, f"Query '{q}' should be classified deterministically"
            assert decision.route == RouteType.RAG, f"Query '{q}' should route to RAG, got {decision.route}"
            assert decision.classification_source == "deterministic"

    def test_deterministic_unsupported_queries(self, router):
        queries = [
            "What is the weather like in Tokyo today?",
            "Who won the 2022 FIFA World Cup?",
            "Can you give me a recipe for chocolate chip cookies?",
            "Write Python code for binary search.",
            "What is the capital city of Australia?"
        ]
        for q in queries:
            decision = router.classify_deterministic(q)
            assert decision is not None, f"Query '{q}' should be classified deterministically"
            assert decision.route == RouteType.UNSUPPORTED, f"Query '{q}' should route to UNSUPPORTED, got {decision.route}"
            assert decision.classification_source == "deterministic"

    def test_multi_signal_mixed_intent_delegated_to_llm(self, router):
        """Verify that queries with conflicting/mixed signals return None to trigger LLM fallback."""
        mixed_queries = [
            "How many papers use transformers and why?",
            "What methodology is used by papers published in 2024?",
            "Explain the difference between dense and sparse retrievers in recent 2024 papers."
        ]
        for q in mixed_queries:
            decision = router.classify_deterministic(q)
            assert decision is None, f"Mixed query '{q}' should return None from deterministic rules to trigger LLM fallback"


class TestLLMFallbackClassification:

    def test_valid_llm_json_classification(self):
        mock_llm = MagicMock(spec=LLMService)
        mock_llm.generate.return_value = '{"route": "rag", "confidence": 0.88, "intent": "semantic_analysis", "reasoning": "Scientific inquiry."}'
        
        router = QueryRouter(llm_service=mock_llm)
        decision = router.classify_llm_fallback("How many papers use transformers and why?")

        assert decision.route == RouteType.RAG
        assert decision.confidence == 0.88
        assert decision.classification_source == "llm_fallback"
        assert decision.intent == "semantic_analysis"

    def test_malformed_json_recovery_to_unsupported_error(self):
        mock_llm = MagicMock(spec=LLMService)
        mock_llm.generate.return_value = "Sorry, I cannot format JSON properly right now."

        router = QueryRouter(llm_service=mock_llm)
        decision = router.classify_llm_fallback("Ambiguous question")

        assert decision.route == RouteType.UNSUPPORTED
        assert decision.confidence == 0.0
        assert decision.classification_source == "llm_fallback_error"
        assert "llm_classification_error" in decision.intent

    def test_provider_exception_recovery_to_unsupported_error(self):
        mock_llm = MagicMock(spec=LLMService)
        mock_llm.generate.side_effect = RuntimeError("API connection timeout")

        router = QueryRouter(llm_service=mock_llm)
        decision = router.classify_llm_fallback("Ambiguous question")

        assert decision.route == RouteType.UNSUPPORTED
        assert decision.confidence == 0.0
        assert decision.classification_source == "llm_fallback_error"


class TestRouterServiceDispatch:

    @pytest.fixture
    def mock_deps(self):
        mock_llm = MagicMock(spec=LLMService)
        router = QueryRouter(llm_service=mock_llm)

        mock_sql = MagicMock(spec=NL2SQLService)
        mock_sql.execute_nl_query.return_value = {
            "query": "How many papers?",
            "generated_sql": "SELECT count(*) FROM papers;",
            "columns": ["count"],
            "rows": [["197"]],
            "row_count": 1,
            "execution_time_ms": 12.5
        }

        mock_rag_inst = MagicMock()
        mock_rag_inst.answer.return_value.model_dump.return_value = {
            "query": "Explain attention",
            "answer": "Attention works by...",
            "sources": []
        }

        rag_factory = lambda c=None: mock_rag_inst

        service = RouterService(
            router=router,
            sql_service=mock_sql,
            rag_service_factory=rag_factory
        )
        return service, mock_sql, mock_rag_inst

    def test_dispatch_to_sql(self, mock_deps):
        service, mock_sql, _ = mock_deps
        result = service.execute("How many papers are in the database?")

        assert result["route"] == RouteType.SQL
        assert result["sql_response"] is not None
        assert result["sql_response"]["generated_sql"] == "SELECT count(*) FROM papers;"
        assert result["rag_response"] is None
        mock_sql.execute_nl_query.assert_called_once()

    def test_dispatch_to_rag_propagating_session_id(self, mock_deps):
        service, _, mock_rag_inst = mock_deps
        result = service.execute("Explain transformer attention.", session_id="session-xyz", top_k=8)

        assert result["route"] == RouteType.RAG
        assert result["rag_response"] is not None
        assert result["sql_response"] is None

        # Verify session_id and top_k were passed to AskRequest
        mock_rag_inst.answer.assert_called_once()
        ask_req = mock_rag_inst.answer.call_args[0][0]
        assert ask_req.session_id == "session-xyz"
        assert ask_req.top_k == 8

    def test_dispatch_to_unsupported(self, mock_deps):
        service, mock_sql, mock_rag_inst = mock_deps
        result = service.execute("What is the weather in Tokyo?")

        assert result["route"] == RouteType.UNSUPPORTED
        assert result["direct_response"] is not None
        assert result["sql_response"] is None
        assert result["rag_response"] is None


class TestForceRouteSafety:

    def test_force_route_sql_executes_through_security_validator(self):
        """Verify that forcing route to SQL still goes through SQLSecurityValidator."""
        mock_llm = MagicMock(spec=LLMService)
        mock_llm.generate.return_value = "SELECT count(*) FROM papers;"
        router = QueryRouter(llm_service=mock_llm)

        real_sql_service = NL2SQLService(llm_service=mock_llm)

        service = RouterService(router=router, sql_service=real_sql_service)

        # Execute a forced SQL query
        with patch.object(SQLSecurityValidator, "validate_sql", wraps=SQLSecurityValidator.validate_sql) as spy_security:
            with get_connection() as conn:
                result = service.execute(
                    "How many papers?",
                    force_route=RouteType.SQL,
                    conn=conn
                )
                assert result["route"] == RouteType.SQL
                assert result["classification_source"] == "forced"
                assert spy_security.called, "SQLSecurityValidator.validate_sql MUST be called even when force_route is SQL"


class TestRouterAPI:

    @pytest.fixture
    def client(self):
        with TestClient(app) as c:
            yield c

    def test_post_router_sql_query(self, client):
        response = client.post("/router", json={"query": "How many papers are in the database?"})
        assert response.status_code == 200
        data = response.json()
        assert data["route"] == "sql"
        assert "confidence" in data
        assert "classification_source" in data
        assert data["sql_response"] is not None

    def test_post_router_unsupported_query(self, client):
        response = client.post("/router", json={"query": "What is the weather in Paris?"})
        assert response.status_code == 200
        data = response.json()
        assert data["route"] == "unsupported"
        assert data["direct_response"] is not None

    def test_post_router_invalid_force_route(self, client):
        """Verify that an invalid force_route like 'banana' is rejected by Pydantic schema validation."""
        response = client.post("/router", json={"query": "How many papers?", "force_route": "banana"})
        assert response.status_code == 422, "Invalid force_route must be rejected at schema boundary with 422 Unprocessable Entity"


class TestRegressionExistingEndpoints:

    @pytest.fixture
    def client(self):
        with TestClient(app) as c:
            yield c

    def test_health_and_ready_endpoints(self, client):
        res_health = client.get("/health")
        assert res_health.status_code == 200
        assert res_health.json()["status"] == "ok"

        res_ready = client.get("/ready")
        assert res_ready.status_code == 200
        assert res_ready.json()["status"] == "ready"

    def test_sql_endpoint_intact(self, client):
        res_sql = client.post("/sql", json={"query": "How many papers?"})
        assert res_sql.status_code == 200
        data = res_sql.json()
        assert "generated_sql" in data
        assert "columns" in data

    def test_search_endpoint_intact(self, client):
        res_search = client.post("/search", json={"query": "transformers", "mode": "hybrid", "top_k": 3})
        assert res_search.status_code == 200
        data = res_search.json()
        assert data["mode"] == "hybrid"
        assert "results" in data
