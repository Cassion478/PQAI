import unittest
import json
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock

from api.app import app
from api.schemas import SourceItem

class TestStreaming(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

        self.patcher = patch("api.app.services")
        self.mock_services = self.patcher.start()
        self.pool_mock = MagicMock()
        self.conn_mock = MagicMock()
        self.conn_mock.__enter__.return_value = self.conn_mock
        self.pool_mock.connection.return_value = self.conn_mock

        self.mock_services.get.side_effect = lambda k: self.pool_mock if k == "pool" else MagicMock()
        self.mock_services.__getitem__.side_effect = lambda k: MagicMock()

    def tearDown(self):
        self.patcher.stop()

    @patch("generation.rag_service.RAGService.stream_answer")
    def test_chat_streaming_success(self, mock_stream_answer):
        def fake_stream(*args, **kwargs):
            yield {"event": "sources", "data": json.dumps([{"paper_id": "1", "arxiv_id": "111", "title": "A", "chunk_id": "c1", "chunk_index": 0}])}
            yield {"event": "token", "data": json.dumps("Hello")}
            yield {"event": "token", "data": json.dumps(" world")}
            yield {"event": "done", "data": "{}"}

        mock_stream_answer.side_effect = fake_stream

        response = self.client.post("/chat", json={"query": "test query", "top_k": 5})
        self.assertEqual(response.status_code, 200)
        self.assertTrue("text/event-stream" in response.headers["content-type"])

        content = response.text
        events = content.strip().split("\n\n")
        self.assertEqual(len(events), 4)

        self.assertTrue(events[0].startswith("event: sources"))
        self.assertTrue(events[1].startswith("event: token"))
        self.assertTrue('"Hello"' in events[1])
        self.assertTrue(events[2].startswith("event: token"))
        self.assertTrue('" world"' in events[2])
        self.assertTrue(events[3].startswith("event: done"))

    @patch("generation.rag_service.RAGService.stream_answer")
    def test_chat_streaming_error(self, mock_stream_answer):
        def fake_stream(*args, **kwargs):
            yield {"event": "error", "data": json.dumps("An internal error occurred during generation.")}

        mock_stream_answer.side_effect = fake_stream

        response = self.client.post("/chat", json={"query": "test query", "top_k": 5})
        self.assertEqual(response.status_code, 200)
        content = response.text
        self.assertTrue("event: error" in content)
        self.assertTrue("An internal error occurred during generation" in content)
        self.assertFalse("API_KEY" in content)

    @patch("generation.rag_service.RAGService.answer")
    def test_ask_backward_compatibility(self, mock_answer):
        from api.schemas import AskResponse

        mock_response = AskResponse(query="test", answer="legacy answer", sources=[])
        mock_answer.return_value = mock_response

        response = self.client.post("/ask", json={"query": "test query", "top_k": 5})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["answer"], "legacy answer")

    @patch("generation.llm_service.LLMService.generate_stream")
    def test_empty_tokens_ignored(self, mock_gen_stream):
        from generation.rag_service import RAGService
        mock_gen_stream.return_value = ["chunk 1", "", "chunk 2"]

        # Test directly
        mock_cache = MagicMock()
        mock_cache.get.return_value = None
        rag = RAGService(MagicMock(), MagicMock(), MagicMock(), MagicMock(), MagicMock(), MagicMock(), mock_cache)
        rag.context_builder.build.return_value = ("context", [])

        # Setup mock dependencies
        request = MagicMock()
        request.query = "test"
        request.top_k = 5
        request.session_id = None

        def fake_llm(*args, **kwargs):
            yield "Valid"
            yield ""
            yield None
            yield " Token"

        rag.llm_service.generate_stream = fake_llm

        class FakeRequest:
            query = "q"
            top_k = 5
            session_id = None

        events = list(rag.stream_answer(FakeRequest()))
        self.assertEqual(len(events), 4)
        self.assertEqual(events[0]["event"], "sources")
        self.assertEqual(events[1]["event"], "token")
        self.assertEqual(json.loads(events[1]["data"]), "Valid")
        self.assertEqual(events[2]["event"], "token")
        self.assertEqual(json.loads(events[2]["data"]), " Token")
        self.assertEqual(events[3]["event"], "done")

if __name__ == "__main__":
    unittest.main()
