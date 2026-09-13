import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import time
import json
import logging
import unittest
from unittest.mock import MagicMock, patch
from api.schemas import AskRequest, AskResponse, SourceItem
from utils.telemetry import RequestSpan, new_span
from generation.rag_service import RAGService


class TestRequestSpanTimer(unittest.TestCase):
    def test_positive_duration(self):
        span = new_span()
        time.sleep(0.01)
        span.end()
        self.assertGreater(span.total_ms, 0)

    def test_retrieval_duration(self):
        span = new_span()
        span.start_retrieval()
        time.sleep(0.005)
        span.end_retrieval()
        span.end()
        self.assertGreater(span.retrieval_ms, 0)

    def test_reranking_duration(self):
        span = new_span()
        span.start_reranking()
        time.sleep(0.005)
        span.end_reranking()
        span.end()
        self.assertGreater(span.reranking_ms, 0)

    def test_context_duration(self):
        span = new_span()
        span.start_context()
        time.sleep(0.005)
        span.end_context()
        span.end()
        self.assertGreater(span.context_ms, 0)

    def test_llm_duration(self):
        span = new_span()
        span.start_llm()
        time.sleep(0.005)
        span.end_llm()
        span.end()
        self.assertGreater(span.llm_ms, 0)

    def test_zero_before_end_called(self):
        span = new_span()
        # total_ms should be 0 before .end() is called
        self.assertEqual(span.total_ms, 0.0)


class TestStructuredOutput(unittest.TestCase):
    def test_emit_contains_required_fields(self):
        span = new_span()
        span.end()
        span.provider = "openrouter"
        span.model = "openai/gpt-4o-mini"
        span.source_count = 3
        span.cache_hit = False

        with self.assertLogs("pqai.telemetry", level="INFO") as captured:
            span.emit()

        record = json.loads(captured.output[0].split("INFO:pqai.telemetry:")[1])

        self.assertIn("request_id", record)
        self.assertIn("total_ms", record)
        self.assertIn("retrieval_ms", record)
        self.assertIn("reranking_ms", record)
        self.assertIn("context_ms", record)
        self.assertIn("llm_ms", record)
        self.assertIn("success", record)
        self.assertIn("cache_hit", record)
        self.assertIn("provider", record)
        self.assertIn("model", record)
        self.assertIn("source_count", record)
        self.assertEqual(record["event"], "rag_request")


class TestRequestIdUniqueness(unittest.TestCase):
    def test_two_spans_have_different_ids(self):
        span1 = new_span()
        span2 = new_span()
        self.assertNotEqual(span1.request_id, span2.request_id)

    def test_custom_request_id_used(self):
        span = new_span(request_id="my-custom-id")
        self.assertEqual(span.request_id, "my-custom-id")

    def test_request_id_is_non_empty_string(self):
        span = new_span()
        self.assertIsInstance(span.request_id, str)
        self.assertTrue(len(span.request_id) > 0)


class TestCacheTelemetry(unittest.TestCase):
    def _make_rag(self, cache_returns_hit: bool):
        mock_sibling = MagicMock()
        mock_reranker = MagicMock()
        mock_cb = MagicMock()
        mock_llm = MagicMock(spec=["generate", "generate_stream", "provider", "model_name"])
        mock_llm.generate.return_value = "Answer text [1]."
        mock_llm.provider = "mock"
        mock_llm.model_name = "mock-model"
        mock_memory = MagicMock()
        mock_rewriter = MagicMock()
        mock_rewriter.rewrite.side_effect = lambda q, h: q

        mock_cache = MagicMock()
        if cache_returns_hit:
            mock_cache.get.return_value = [MagicMock(chunk_id="c1", paper_id="p1", content="x")]
        else:
            mock_cache.get.return_value = None
            mock_sibling.search.return_value = []
            mock_reranker.rerank.return_value = []

        mock_cache.normalize_query.return_value = "test"
        mock_cache.generate_key.return_value = "key123"

        mock_cb.build.return_value = ("ctx", [
            SourceItem(paper_id="p1", arxiv_id="ax1", title="T", chunk_id="c1", chunk_index=0)
        ])

        return RAGService(
            sibling_hybrid_service=mock_sibling,
            reranker=mock_reranker,
            context_builder=mock_cb,
            llm_service=mock_llm,
            memory=mock_memory,
            query_rewriter=mock_rewriter,
            retrieval_cache=mock_cache
        )

    def test_cache_miss_recorded(self):
        rag = self._make_rag(cache_returns_hit=False)
        span = new_span()
        req = AskRequest(query="Test query", top_k=3)
        rag.answer(req, span=span)
        span.end()
        self.assertFalse(span.cache_hit)

    def test_cache_hit_recorded(self):
        rag = self._make_rag(cache_returns_hit=True)
        span = new_span()
        req = AskRequest(query="Test query", top_k=3)
        rag.answer(req, span=span)
        span.end()
        self.assertTrue(span.cache_hit)


class TestFailureTelemetry(unittest.TestCase):
    def test_mark_failure_success_false(self):
        span = new_span()
        span.mark_failure("generation_error")
        self.assertFalse(span.success)
        self.assertEqual(span.error_category, "generation_error")

    def test_unknown_category_sanitized(self):
        span = new_span()
        span.mark_failure("OPENAI_API_KEY=sk-1234 leaked in exception")
        self.assertEqual(span.error_category, "unknown_error")

    def test_failure_telemetry_no_api_key_in_output(self):
        span = new_span()
        span.mark_failure("provider_timeout")
        span.end()

        with self.assertLogs("pqai.telemetry", level="INFO") as captured:
            span.emit()

        output = captured.output[0]
        # Ensure no secret patterns appear in the log
        self.assertNotIn("sk-", output)
        self.assertNotIn("API_KEY", output)
        self.assertNotIn("Authorization", output)

    def test_failure_telemetry_contains_error_category(self):
        span = new_span()
        span.mark_failure("provider_rate_limit")
        span.end()

        with self.assertLogs("pqai.telemetry", level="INFO") as captured:
            span.emit()

        record = json.loads(captured.output[0].split("INFO:pqai.telemetry:")[1])
        self.assertFalse(record["success"])
        self.assertEqual(record["error_category"], "provider_rate_limit")


class TestStreamingTelemetry(unittest.TestCase):
    def _make_streaming_rag(self, llm_raises=False):
        mock_sibling = MagicMock()
        mock_sibling.search.return_value = []
        mock_reranker = MagicMock()
        mock_reranker.rerank.return_value = []
        mock_cb = MagicMock()

        source = SourceItem(paper_id="p1", arxiv_id="ax1", title="T", chunk_id="c1", chunk_index=0)
        mock_cb.build.return_value = ("context text", [source])

        mock_llm = MagicMock(spec=["generate", "generate_stream", "provider", "model_name"])
        mock_llm.provider = "ollama"
        mock_llm.model_name = "mistral:latest"

        if llm_raises:
            def raise_on_stream(q, c):
                raise RuntimeError("Simulated provider failure")
                yield
            mock_llm.generate_stream = raise_on_stream
        else:
            mock_llm.generate_stream.return_value = iter(["chunk1", " chunk2"])

        mock_memory = MagicMock()
        mock_rewriter = MagicMock()
        mock_rewriter.rewrite.side_effect = lambda q, h: q

        mock_cache = MagicMock()
        mock_cache.get.return_value = None
        mock_cache.normalize_query.return_value = "test"
        mock_cache.generate_key.return_value = "key123"

        return RAGService(
            sibling_hybrid_service=mock_sibling,
            reranker=mock_reranker,
            context_builder=mock_cb,
            llm_service=mock_llm,
            memory=mock_memory,
            query_rewriter=mock_rewriter,
            retrieval_cache=mock_cache
        )

    def test_streaming_sources_token_done_order(self):
        rag = self._make_streaming_rag()
        span = new_span()
        req = AskRequest(query="test?", top_k=3)
        events = list(rag.stream_answer(req, span=span))
        span.end()

        event_types = [e["event"] for e in events]
        self.assertEqual(event_types[0], "sources")
        self.assertIn("token", event_types)
        self.assertEqual(event_types[-1], "done")

    def test_streaming_error_produces_failure_span(self):
        rag = self._make_streaming_rag(llm_raises=True)
        span = new_span()
        req = AskRequest(query="test?", top_k=3)
        events = list(rag.stream_answer(req, span=span))
        span.end()

        event_types = [e["event"] for e in events]
        # sources is yielded before LLM is called
        self.assertIn("sources", event_types)
        self.assertIn("error", event_types)
        self.assertFalse(span.success)

    def test_one_telemetry_record_per_stream(self):
        rag = self._make_streaming_rag()
        span = new_span()
        req = AskRequest(query="test?", top_k=3)
        list(rag.stream_answer(req, span=span))
        span.end()

        # Emit and confirm exactly one record
        with self.assertLogs("pqai.telemetry", level="INFO") as captured:
            span.emit()

        self.assertEqual(len(captured.output), 1)


class TestBackwardCompatibility(unittest.TestCase):
    def test_answer_without_span_works(self):
        """Verify answer() can still be called without a span argument."""
        mock_sibling = MagicMock()
        mock_sibling.search.return_value = []
        mock_reranker = MagicMock()
        mock_reranker.rerank.return_value = []
        mock_cb = MagicMock()
        source = SourceItem(paper_id="p1", arxiv_id="ax1", title="T", chunk_id="c1", chunk_index=0)
        mock_cb.build.return_value = ("context", [source])
        mock_llm = MagicMock(spec=["generate", "generate_stream", "provider", "model_name"])
        mock_llm.generate.return_value = "answer"
        mock_llm.provider = "mock"
        mock_llm.model_name = "mock"
        mock_memory = MagicMock()
        mock_rewriter = MagicMock()
        mock_rewriter.rewrite.side_effect = lambda q, h: q
        mock_cache = MagicMock()
        mock_cache.get.return_value = None
        mock_cache.normalize_query.return_value = "q"
        mock_cache.generate_key.return_value = "k"

        rag = RAGService(mock_sibling, mock_reranker, mock_cb, mock_llm, mock_memory, mock_rewriter, mock_cache)
        req = AskRequest(query="test", top_k=3)
        # Must not raise
        result = rag.answer(req)
        self.assertIsNotNone(result)

    def test_stream_answer_without_span_works(self):
        """Verify stream_answer() can still be called without a span argument."""
        mock_sibling = MagicMock()
        mock_sibling.search.return_value = []
        mock_reranker = MagicMock()
        mock_reranker.rerank.return_value = []
        mock_cb = MagicMock()
        source = SourceItem(paper_id="p1", arxiv_id="ax1", title="T", chunk_id="c1", chunk_index=0)
        mock_cb.build.return_value = ("context", [source])
        mock_llm = MagicMock(spec=["generate", "generate_stream", "provider", "model_name"])
        mock_llm.generate_stream.return_value = iter(["token1"])
        mock_llm.provider = "mock"
        mock_llm.model_name = "mock"
        mock_memory = MagicMock()
        mock_rewriter = MagicMock()
        mock_rewriter.rewrite.side_effect = lambda q, h: q
        mock_cache = MagicMock()
        mock_cache.get.return_value = None
        mock_cache.normalize_query.return_value = "q"
        mock_cache.generate_key.return_value = "k"

        rag = RAGService(mock_sibling, mock_reranker, mock_cb, mock_llm, mock_memory, mock_rewriter, mock_cache)
        req = AskRequest(query="test", top_k=3)
        events = list(rag.stream_answer(req))
        self.assertTrue(any(e["event"] == "done" for e in events))


if __name__ == "__main__":
    unittest.main()
