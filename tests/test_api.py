import sys
import unittest
from pathlib import Path
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from api.app import app


class TestAPI(unittest.TestCase):
    """
    API tests using FastAPI TestClient.
    Each test opens its own client context to properly trigger the
    app's lifespan startup/shutdown (database connection setup).
    """

    def test_health_check(self):
        with TestClient(app) as client:
            response = client.get("/health")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"status": "ok"})

    def test_search_vector_valid(self):
        with TestClient(app) as client:
            payload = {
                "query": "database index structures",
                "mode": "vector",
                "top_k": 5
            }
            response = client.post("/search", json=payload)
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data["mode"], "vector")
            self.assertEqual(data["query"], "database index structures")
            self.assertIn("results", data)
            self.assertIsInstance(data["results"], list)
            self.assertLessEqual(len(data["results"]), 5)

            if len(data["results"]) > 0:
                first_res = data["results"][0]
                self.assertIn("chunk_id", first_res)
                self.assertIn("distance", first_res)
                self.assertIn("similarity", first_res)

    def test_search_keyword_valid(self):
        with TestClient(app) as client:
            payload = {
                "query": "relational database",
                "mode": "keyword",
                "top_k": 3
            }
            response = client.post("/search", json=payload)
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data["mode"], "keyword")
            if len(data["results"]) > 0:
                self.assertIn("fts_rank", data["results"][0])

    def test_search_hybrid_valid(self):
        with TestClient(app) as client:
            payload = {
                "query": "approximate nearest neighbor",
                "mode": "hybrid",
                "top_k": 4
            }
            response = client.post("/search", json=payload)
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data["mode"], "hybrid")
            if len(data["results"]) > 0:
                self.assertIn("rrf_score", data["results"][0])

    def test_search_hybrid_rerank_valid(self):
        with TestClient(app) as client:
            payload = {
                "query": "approximate nearest neighbor",
                "mode": "hybrid",
                "top_k": 4,
                "rerank": True
            }
            response = client.post("/search", json=payload)
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data["mode"], "hybrid")
            if len(data["results"]) > 0:
                self.assertIn("rerank_score", data["results"][0])
                self.assertIn("rrf_score", data["results"][0])
                self.assertIn("similarity", data["results"][0])
                self.assertIn("fts_rank", data["results"][0])

    def test_rerank_invalid_mode(self):
        with TestClient(app) as client:
            payload = {
                "query": "approximate nearest neighbor",
                "mode": "vector",
                "top_k": 4,
                "rerank": True
            }
            response = client.post("/search", json=payload)
            self.assertEqual(response.status_code, 400) # ValueError -> 400

    def test_empty_query_rejected(self):
        with TestClient(app) as client:
            payload = {
                "query": "",
                "mode": "vector",
                "top_k": 10
            }
            response = client.post("/search", json=payload)
            self.assertEqual(response.status_code, 422)

    def test_invalid_mode_rejected(self):
        with TestClient(app) as client:
            payload = {
                "query": "test",
                "mode": "magic",
                "top_k": 10
            }
            response = client.post("/search", json=payload)
            self.assertEqual(response.status_code, 422)

    def test_invalid_top_k_too_large(self):
        with TestClient(app) as client:
            payload = {
                "query": "test",
                "mode": "vector",
                "top_k": 500
            }
            response = client.post("/search", json=payload)
            self.assertEqual(response.status_code, 422)

    def test_invalid_top_k_zero(self):
        with TestClient(app) as client:
            payload = {
                "query": "test",
                "mode": "vector",
                "top_k": 0
            }
            response = client.post("/search", json=payload)
            self.assertEqual(response.status_code, 422)

    def test_whitespace_query_rejected(self):
        with TestClient(app) as client:
            payload = {
                "query": "   ",
                "mode": "hybrid",
                "top_k": 10
            }
            response = client.post("/search", json=payload)
            self.assertEqual(response.status_code, 400) # Caught by ValueError in service layer

    def test_malformed_json_rejected(self):
        with TestClient(app) as client:
            response = client.post("/search", data="not json", headers={"Content-Type": "application/json"})
            self.assertEqual(response.status_code, 422)

    def test_response_schema_structure(self):
        with TestClient(app) as client:
            payload = {
                "query": "quantum physics",
                "mode": "hybrid",
                "top_k": 2
            }
            response = client.post("/search", json=payload)
            self.assertEqual(response.status_code, 200)
            data = response.json()
            # Verify top-level schema fields exist
            for field in ["query", "mode", "result_count", "results"]:
                self.assertIn(field, data)
            self.assertEqual(data["result_count"], len(data["results"]))


if __name__ == "__main__":
    unittest.main()
