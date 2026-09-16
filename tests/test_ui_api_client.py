import unittest
from unittest.mock import patch, MagicMock
import httpx
from ui.api_client import PQAIClient, APIClientError

class TestPQAIClient(unittest.TestCase):
    def setUp(self):
        self.client = PQAIClient(base_url="http://localhost:8000", timeout=5.0)

    def test_init_base_url_strip(self):
        client = PQAIClient(base_url="http://localhost:8000/api/", timeout=10.0)
        self.assertEqual(client.base_url, "http://localhost:8000/api")
        self.assertEqual(client.timeout, 10.0)

    @patch("httpx.Client.get")
    def test_get_health_success(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"status": "ok"}
        mock_get.return_value = mock_resp

        result = self.client.get_health()
        self.assertEqual(result, {"status": "ok"})
        mock_get.assert_called_once_with("http://localhost:8000/health")

    @patch("httpx.Client.get")
    def test_get_ready_success(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"status": "ready", "checks": {"database": "ok", "llm": "ok"}}
        mock_get.return_value = mock_resp

        result = self.client.get_ready()
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["checks"]["database"], "ok")

    @patch("httpx.Client.post")
    def test_search_success(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "query": "transformer",
            "mode": "hybrid",
            "result_count": 1,
            "results": [{"chunk_id": "c1", "paper_id": "p1", "content": "Attention is all you need"}]
        }
        mock_post.return_value = mock_resp

        res = self.client.search("transformer", mode="hybrid", top_k=5, rerank=True)
        self.assertEqual(res["result_count"], 1)
        mock_post.assert_called_once_with(
            "http://localhost:8000/search",
            json={"query": "transformer", "mode": "hybrid", "top_k": 5, "rerank": True}
        )

    @patch("httpx.Client.post")
    def test_ask_success(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "query": "What is PQAI?",
            "answer": "PQAI is a paper QA framework.",
            "sources": []
        }
        mock_post.return_value = mock_resp

        res = self.client.ask("What is PQAI?", top_k=5, session_id="s123")
        self.assertEqual(res["answer"], "PQAI is a paper QA framework.")
        mock_post.assert_called_once_with(
            "http://localhost:8000/ask",
            json={"query": "What is PQAI?", "top_k": 5, "session_id": "s123"}
        )

    @patch("httpx.Client.post")
    def test_nl2sql_success(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "query": "How many papers?",
            "generated_sql": "SELECT COUNT(*) FROM papers;",
            "columns": ["count"],
            "rows": [["197"]],
            "row_count": 1,
            "execution_time_ms": 12.5
        }
        mock_post.return_value = mock_resp

        res = self.client.nl2sql("How many papers?")
        self.assertEqual(res["generated_sql"], "SELECT COUNT(*) FROM papers;")
        self.assertEqual(res["rows"], [["197"]])

    @patch("httpx.Client.post")
    def test_route_success(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "query": "How many papers?",
            "route": "sql",
            "confidence": 0.99,
            "reasoning": "Count query",
            "intent": "statistical",
            "classification_source": "deterministic",
            "execution_time_ms": 15.2
        }
        mock_post.return_value = mock_resp

        res = self.client.route("How many papers?", force_route="sql")
        self.assertEqual(res["route"], "sql")
        mock_post.assert_called_once_with(
            "http://localhost:8000/router",
            json={"query": "How many papers?", "top_k": 5, "force_route": "sql"}
        )

    @patch("httpx.Client.stream")
    def test_stream_chat_success(self, mock_stream):
        sse_lines = [
            "event: metadata",
            'data: {"rewritten_query": "what is rag?"}',
            "",
            "event: token",
            "data: Hello",
            "",
            "event: token",
            "data:  world!",
            "",
            "event: done",
            'data: "[DONE]"',
            ""
        ]

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.iter_lines.return_value = iter(sse_lines)
        
        # MagicMock context manager support for client.stream()
        cm = MagicMock()
        cm.__enter__.return_value = mock_response
        cm.__exit__.return_value = None
        mock_stream.return_value = cm

        events = list(self.client.stream_chat("what is rag?"))
        self.assertEqual(len(events), 4)
        self.assertEqual(events[0], {"event": "metadata", "data": {"rewritten_query": "what is rag?"}})
        self.assertEqual(events[1], {"event": "token", "data": "Hello"})
        self.assertEqual(events[2], {"event": "token", "data": " world!"})
        self.assertEqual(events[3], {"event": "done", "data": "[DONE]"})

    @patch("httpx.Client.get")
    def test_connect_error(self, mock_get):
        mock_get.side_effect = httpx.ConnectError("Connection refused")
        with self.assertRaises(APIClientError) as ctx:
            self.client.get_health()
        self.assertEqual(ctx.exception.status_code, 503)
        self.assertIn("Cannot connect to PQAI API", str(ctx.exception))

    @patch("httpx.Client.post")
    def test_http_status_error(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 422
        mock_resp.json.return_value = {"detail": "Unprocessable Entity"}
        mock_post.return_value = mock_resp

        with self.assertRaises(APIClientError) as ctx:
            self.client.search("", mode="invalid_mode")
        self.assertEqual(ctx.exception.status_code, 422)

if __name__ == "__main__":
    unittest.main()
