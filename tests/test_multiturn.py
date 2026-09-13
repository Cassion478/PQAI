import unittest
import json
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient

from api.app import app
from api.schemas import AskRequest, SourceItem

class TestMultiTurn(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        
        self.patcher = patch("api.app.services")
        self.mock_services = self.patcher.start()
        self.pool_mock = MagicMock()
        self.conn_mock = MagicMock()
        self.conn_mock.__enter__.return_value = self.conn_mock
        self.pool_mock.connection.return_value = self.conn_mock
        
        self.mock_services.get.side_effect = lambda k: self.pool_mock if k == "pool" else MagicMock()
        
        # We need mock memory and rewriter
        from generation.memory import ConversationMemory
        from generation.query_rewriter import QueryRewriter
        self.memory = ConversationMemory()
        self.llm = MagicMock()
        self.query_rewriter = QueryRewriter(self.llm)
        
        def mock_getitem(key):
            if key == "memory": return self.memory
            if key == "query_rewriter": return self.query_rewriter
            if key == "llm_service": return self.llm
            return MagicMock()
            
        self.mock_services.__getitem__.side_effect = mock_getitem

    def tearDown(self):
        self.patcher.stop()

    @patch("generation.rag_service.RAGService.stream_answer")
    def test_sse_compatibility_multiturn(self, mock_stream): # Test 9
        # Should still emit sources, token, done
        def fake_stream(*args, **kwargs):
            yield {"event": "sources", "data": "[]"}
            yield {"event": "token", "data": "abc"}
            yield {"event": "done", "data": "{}"}
        mock_stream.side_effect = fake_stream

        response = self.client.post("/chat", json={"query": "q", "session_id": "sess_1"})
        self.assertEqual(response.status_code, 200)
        content = response.text
        self.assertIn("event: sources", content)
        self.assertIn("event: token", content)
        self.assertIn("event: done", content)

    @patch("generation.rag_service.RAGService.answer")
    def test_ask_backward_compatibility(self, mock_answer): # Test 10
        from api.schemas import AskResponse
        mock_answer.return_value = AskResponse(query="q", answer="a", sources=[])
        response = self.client.post("/ask", json={"query": "q", "top_k": 5})
        self.assertEqual(response.status_code, 200)

    @patch("generation.rag_service.RAGService.answer")
    def test_ask_session_id(self, mock_answer):
        from api.schemas import AskResponse
        mock_answer.return_value = AskResponse(query="q", answer="a", sources=[])
        response = self.client.post("/ask", json={"query": "q", "session_id": "test_session", "top_k": 5})
        self.assertEqual(response.status_code, 200)

    def test_retrieval_integration(self): # Test 8
        from generation.rag_service import RAGService
        from generation.context_builder import ContextBuilder
        
        mock_sibling = MagicMock()
        mock_rerank = MagicMock()
        mock_cb = MagicMock()
        mock_cb.build.return_value = ("context", [])
        
        self.llm.generate.return_value = "answer text" # LLM Answer
        self.llm.generate_stream.return_value = ["answer ", "text"] # Stream
        
        # Make rewriter do something specific
        self.query_rewriter.rewrite = MagicMock(return_value="REWRITTEN_QUERY")
        self.memory.add_turn("sess_int", "q1", "a1")
        
        mock_cache = MagicMock()
        mock_cache.get.return_value = None
        rag = RAGService(mock_sibling, mock_rerank, mock_cb, self.llm, self.memory, self.query_rewriter, mock_cache)
        
        request = AskRequest(query="it?", session_id="sess_int", top_k=5)
        
        # Test ask
        resp = rag.answer(request)
        # Verify rewritten query was used for retrieval (50 is max(5 * 4, 50))
        mock_sibling.search.assert_called_with("REWRITTEN_QUERY", 50)
        mock_rerank.rerank.assert_called_with("REWRITTEN_QUERY", mock_sibling.search.return_value, 5)
        
        # Ensure memory saved the ORIGINAL query and the answer
        hist = self.memory.get_history("sess_int")
        self.assertEqual(hist[-1]["user"], "it?")
        self.assertEqual(hist[-1]["assistant"], "answer text")

if __name__ == '__main__':
    unittest.main()
