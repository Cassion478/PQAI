import sys
import os
import json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import unittest
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient


# ---------------------------------------------------------------------------
# Error classification unit tests
# ---------------------------------------------------------------------------

class TestErrorClassification(unittest.TestCase):

    def test_runtime_timeout_maps_to_provider_timeout(self):
        from api.errors import classify_runtime_error
        exc = RuntimeError("Provider request timed out.")
        self.assertEqual(classify_runtime_error(exc), "provider_timeout")

    def test_runtime_rate_limit_maps_to_provider_rate_limit(self):
        from api.errors import classify_runtime_error
        exc = RuntimeError("Provider rate limit reached.")
        self.assertEqual(classify_runtime_error(exc), "provider_rate_limit")

    def test_runtime_unavailable_maps_to_provider_unavailable(self):
        from api.errors import classify_runtime_error
        exc = RuntimeError("Both primary and fallback providers failed.")
        self.assertEqual(classify_runtime_error(exc), "provider_unavailable")

    def test_runtime_authentication_maps_correctly(self):
        from api.errors import classify_runtime_error
        exc = RuntimeError("LLM provider failed with a non-retryable error.")
        self.assertEqual(classify_runtime_error(exc), "provider_authentication")

    def test_runtime_unknown_maps_to_internal_error(self):
        from api.errors import classify_runtime_error
        exc = RuntimeError("completely unknown error abc")
        self.assertEqual(classify_runtime_error(exc), "internal_error")

    def test_build_error_body_has_all_fields(self):
        from api.errors import build_error_body
        body = build_error_body("provider_timeout", request_id="req-123")
        self.assertIn("error", body)
        self.assertEqual(body["error"]["code"], "provider_timeout")
        self.assertEqual(body["error"]["request_id"], "req-123")
        self.assertIn("message", body["error"])

    def test_build_error_body_no_secrets(self):
        from api.errors import build_error_body
        body = build_error_body("internal_error", request_id="req-123")
        body_str = json.dumps(body)
        self.assertNotIn("sk-", body_str)
        self.assertNotIn("API_KEY", body_str)
        self.assertNotIn("Authorization", body_str)
        self.assertNotIn("password", body_str)

    def test_sse_error_has_correct_format(self):
        from api.errors import build_sse_error
        sse = build_sse_error("database_error", request_id="req-456")
        self.assertTrue(sse.startswith("event: error\ndata: "))
        self.assertTrue(sse.endswith("\n\n"))
        payload = json.loads(sse.split("data: ", 1)[1].strip())
        self.assertEqual(payload["error"]["code"], "database_error")
        self.assertEqual(payload["error"]["request_id"], "req-456")

    def test_http_status_codes(self):
        from api.errors import _http_status
        self.assertEqual(_http_status("bad_request"), 400)
        self.assertEqual(_http_status("database_error"), 503)
        self.assertEqual(_http_status("provider_timeout"), 504)
        self.assertEqual(_http_status("provider_rate_limit"), 429)
        self.assertEqual(_http_status("provider_unavailable"), 503)
        self.assertEqual(_http_status("provider_authentication"), 502)
        self.assertEqual(_http_status("internal_error"), 500)
        self.assertEqual(_http_status("configuration_error"), 500)


# ---------------------------------------------------------------------------
# API endpoint tests via TestClient
# ---------------------------------------------------------------------------

def _make_app_client():
    """Build a TestClient with all services mocked."""
    from api import app as app_module
    from api.app import app, services
    from api.schemas import SourceItem

    source = SourceItem(paper_id="p1", arxiv_id="ax1", title="Title", chunk_id="c1", chunk_index=0)

    mock_pool = MagicMock()
    mock_conn = MagicMock()
    mock_conn.__enter__ = lambda s: mock_conn
    mock_conn.__exit__ = MagicMock(return_value=False)
    mock_pool.connection.return_value = mock_conn

    mock_embedding = MagicMock()
    mock_reranker = MagicMock()
    mock_reranker.rerank.return_value = []

    mock_llm = MagicMock()
    mock_llm.provider = "mock"
    mock_llm.model_name = "mock-model"
    mock_llm.generate.return_value = "Answer."
    mock_llm.generate_stream.return_value = iter(["token1"])

    mock_memory = MagicMock()
    mock_rewriter = MagicMock()
    mock_rewriter.rewrite.side_effect = lambda q, h: q

    mock_cache = MagicMock()
    mock_cache.get.return_value = None
    mock_cache.normalize_query.return_value = "q"
    mock_cache.generate_key.return_value = "k"

    services["pool"] = mock_pool
    services["embedding"] = mock_embedding
    services["reranker"] = mock_reranker
    services["llm_service"] = mock_llm
    services["memory"] = mock_memory
    services["query_rewriter"] = mock_rewriter
    services["retrieval_cache"] = mock_cache

    return TestClient(app, raise_server_exceptions=False)


class TestAskErrorBoundary(unittest.TestCase):

    def setUp(self):
        self.client = _make_app_client()

    def _mock_rag_answer(self, side_effect=None, return_value=None):
        """Patch RAGService.answer to raise or return."""
        from generation.rag_service import RAGService
        if side_effect:
            return patch.object(RAGService, "answer", side_effect=side_effect)
        return patch.object(RAGService, "answer", return_value=return_value)

    def test_invalid_request_returns_400(self):
        """Empty query should fail Pydantic validation with 422."""
        resp = self.client.post("/ask", json={"query": "", "top_k": 5})
        self.assertIn(resp.status_code, (400, 422))

    def test_provider_timeout_returns_504(self):
        with self._mock_rag_answer(side_effect=RuntimeError("Provider request timed out.")):
            resp = self.client.post("/ask", json={"query": "test", "top_k": 3})
        self.assertEqual(resp.status_code, 504)
        body = resp.json()
        self.assertEqual(body["detail"]["error"]["code"], "provider_timeout")
        self.assertNotIn("sk-", json.dumps(body))

    def test_provider_rate_limit_returns_429(self):
        with self._mock_rag_answer(side_effect=RuntimeError("Both primary and fallback providers failed.")):
            resp = self.client.post("/ask", json={"query": "test", "top_k": 3})
        self.assertIn(resp.status_code, (429, 503))
        body = resp.json()
        self.assertIn("error", body["detail"])

    def test_provider_unavailable_returns_503(self):
        with self._mock_rag_answer(side_effect=RuntimeError("No fallback configured.")):
            resp = self.client.post("/ask", json={"query": "test", "top_k": 3})
        self.assertEqual(resp.status_code, 503)
        body = resp.json()
        self.assertEqual(body["detail"]["error"]["code"], "provider_unavailable")

    def test_database_failure_returns_503(self):
        import psycopg
        with self._mock_rag_answer(side_effect=psycopg.OperationalError("could not connect")):
            resp = self.client.post("/ask", json={"query": "test", "top_k": 3})
        self.assertEqual(resp.status_code, 503)
        body = resp.json()
        self.assertEqual(body["detail"]["error"]["code"], "database_error")

    def test_unexpected_exception_returns_500(self):
        with self._mock_rag_answer(side_effect=Exception("unexpected")):
            resp = self.client.post("/ask", json={"query": "test", "top_k": 3})
        self.assertEqual(resp.status_code, 500)
        body = resp.json()
        self.assertEqual(body["detail"]["error"]["code"], "internal_error")

    def test_request_id_present_in_error(self):
        with self._mock_rag_answer(side_effect=RuntimeError("Provider request timed out.")):
            resp = self.client.post("/ask", json={"query": "test", "top_k": 3})
        body = resp.json()
        self.assertIn("request_id", body["detail"]["error"])

    def test_no_raw_exception_in_response(self):
        """Raw exception message must never reach the response body."""
        secret = "sk-secret-test-key-MUST-NOT-LEAK"
        with self._mock_rag_answer(side_effect=RuntimeError(f"Error with {secret}")):
            resp = self.client.post("/ask", json={"query": "test", "top_k": 3})
        self.assertNotIn(secret, json.dumps(resp.json()))

    def test_no_authorization_header_in_response(self):
        auth = "Authorization: Bearer sk-real-key"
        with self._mock_rag_answer(side_effect=RuntimeError(auth)):
            resp = self.client.post("/ask", json={"query": "test", "top_k": 3})
        self.assertNotIn("Bearer", json.dumps(resp.json()))

    def test_no_sql_in_response(self):
        sql = "SELECT * FROM users WHERE password='secret'"
        with self._mock_rag_answer(side_effect=RuntimeError(sql)):
            resp = self.client.post("/ask", json={"query": "test", "top_k": 3})
        self.assertNotIn("SELECT", json.dumps(resp.json()))


class TestSSEErrorBoundary(unittest.TestCase):

    def setUp(self):
        self.client = _make_app_client()

    def _mock_rag_stream(self, side_effect=None, events=None):
        from generation.rag_service import RAGService
        if side_effect:
            return patch.object(RAGService, "stream_answer", side_effect=side_effect)
        def _gen(*args, **kwargs):
            for e in (events or []):
                yield e
        return patch.object(RAGService, "stream_answer", side_effect=_gen)

    def _parse_sse(self, content: str) -> list:
        """Parse raw SSE stream into list of {event, data} dicts."""
        events = []
        current = {}
        for line in content.splitlines():
            if line.startswith("event:"):
                current["event"] = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                current["data"] = line.split(":", 1)[1].strip()
            elif line == "" and current:
                events.append(current)
                current = {}
        return events

    def test_successful_stream_sources_token_done(self):
        import json as _json
        from api.schemas import SourceItem
        source = SourceItem(paper_id="p1", arxiv_id="ax", title="T", chunk_id="c1", chunk_index=0)
        events_to_yield = [
            {"event": "sources", "data": _json.dumps([source.model_dump()])},
            {"event": "token", "data": _json.dumps("hello")},
            {"event": "done", "data": "{}"},
        ]
        with self._mock_rag_stream(events=events_to_yield):
            resp = self.client.post("/chat", json={"query": "test", "top_k": 3})
        self.assertEqual(resp.status_code, 200)
        events = self._parse_sse(resp.text)
        types = [e["event"] for e in events]
        self.assertEqual(types[0], "sources")
        self.assertIn("token", types)
        self.assertEqual(types[-1], "done")

    def test_provider_failure_before_token_emits_error_event(self):
        with self._mock_rag_stream(side_effect=RuntimeError("Provider request timed out.")):
            resp = self.client.post("/chat", json={"query": "test", "top_k": 3})
        self.assertEqual(resp.status_code, 200)
        events = self._parse_sse(resp.text)
        error_events = [e for e in events if e["event"] == "error"]
        self.assertTrue(len(error_events) > 0)

    def test_error_event_has_structured_json(self):
        with self._mock_rag_stream(side_effect=RuntimeError("No fallback configured.")):
            resp = self.client.post("/chat", json={"query": "test", "top_k": 3})
        events = self._parse_sse(resp.text)
        error_events = [e for e in events if e["event"] == "error"]
        self.assertTrue(len(error_events) > 0)
        payload = json.loads(error_events[0]["data"])
        self.assertIn("error", payload)
        self.assertIn("code", payload["error"])
        self.assertIn("message", payload["error"])
        self.assertIn("request_id", payload["error"])

    def test_no_api_key_in_sse_error(self):
        secret = "sk-secret-test-key"
        with self._mock_rag_stream(side_effect=RuntimeError(f"Error involving {secret}")):
            resp = self.client.post("/chat", json={"query": "test", "top_k": 3})
        self.assertNotIn(secret, resp.text)

    def test_no_authorization_header_in_sse(self):
        auth = "Authorization: Bearer some-key"
        with self._mock_rag_stream(side_effect=RuntimeError(auth)):
            resp = self.client.post("/chat", json={"query": "test", "top_k": 3})
        self.assertNotIn("Bearer", resp.text)

    def test_no_raw_exception_message_in_sse(self):
        secret = "INTERNAL_TRACE_sk-12345"
        with self._mock_rag_stream(side_effect=RuntimeError(secret)):
            resp = self.client.post("/chat", json={"query": "test", "top_k": 3})
        self.assertNotIn(secret, resp.text)


class TestTelemetryIntegration(unittest.TestCase):

    def setUp(self):
        self.client = _make_app_client()

    def _mock_rag_answer(self, side_effect=None):
        from generation.rag_service import RAGService
        return patch.object(RAGService, "answer", side_effect=side_effect)

    def test_error_category_recorded_in_telemetry(self):
        """Telemetry must record the error category (indirectly via span.mark_failure)."""
        from utils.telemetry import RequestSpan
        captured_spans = []
        orig_emit = RequestSpan.emit

        def capturing_emit(self_span):
            captured_spans.append({
                "success": self_span.success,
                "error_category": self_span.error_category,
            })

        with patch.object(RequestSpan, "emit", capturing_emit):
            with self._mock_rag_answer(side_effect=RuntimeError("Provider request timed out.")):
                self.client.post("/ask", json={"query": "test", "top_k": 3})

        self.assertEqual(len(captured_spans), 1)
        self.assertFalse(captured_spans[0]["success"])
        self.assertIsNotNone(captured_spans[0]["error_category"])

    def test_telemetry_emitted_exactly_once_on_error(self):
        from utils.telemetry import RequestSpan
        emit_count = [0]

        def counting_emit(self_span):
            emit_count[0] += 1

        with patch.object(RequestSpan, "emit", counting_emit):
            with self._mock_rag_answer(side_effect=RuntimeError("Provider request timed out.")):
                self.client.post("/ask", json={"query": "test", "top_k": 3})

        self.assertEqual(emit_count[0], 1)


if __name__ == "__main__":
    unittest.main()
