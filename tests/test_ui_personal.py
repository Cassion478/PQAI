import unittest
from unittest.mock import patch, MagicMock
from ui.api_client import PQAIClient, APIClientError
import streamlit as st

class TestUIPersonalAPIClient(unittest.TestCase):
    def setUp(self):
        self.client = PQAIClient(base_url="http://localhost:8000", timeout=5.0)

    @patch("httpx.Client.post")
    def test_create_personal_collection(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"id": "col-123", "name": "My Collection"}
        mock_post.return_value = mock_resp

        res = self.client.create_personal_collection("My Collection")
        self.assertEqual(res["id"], "col-123")
        self.assertEqual(res["name"], "My Collection")

    @patch("httpx.Client.get")
    def test_list_personal_collections(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [{"id": "col-123", "name": "My Collection"}]
        mock_get.return_value = mock_resp

        res = self.client.list_personal_collections()
        self.assertEqual(len(res), 1)

    @patch("httpx.Client.post")
    def test_upload_personal_document(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"document_id": "doc-1", "filename": "test.pdf"}
        mock_post.return_value = mock_resp

        res = self.client.upload_personal_document("col-123", b"pdf data", "test.pdf")
        self.assertEqual(res["document_id"], "doc-1")

    @patch("httpx.Client.get")
    def test_list_personal_documents(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [{"document_id": "doc-1", "filename": "test.pdf"}]
        mock_get.return_value = mock_resp

        res = self.client.list_personal_documents("col-123")
        self.assertEqual(len(res), 1)

    @patch("httpx.Client.post")
    def test_ask_personal(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "query": "Q",
            "answer": "A",
            "sources": [{"filename": "f.pdf"}],
            "validation": {"status": "SUPPORTED"}
        }
        mock_post.return_value = mock_resp

        res = self.client.ask_personal("col-123", "Q")
        self.assertEqual(res["answer"], "A")
        self.assertEqual(res["validation"]["status"], "SUPPORTED")

    @patch("httpx.Client.get")
    def test_api_error_handling(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 404
        mock_resp.json.return_value = {"detail": "Not found"}
        mock_get.return_value = mock_resp

        with self.assertRaises(APIClientError):
            self.client.list_personal_documents("invalid")

if __name__ == "__main__":
    unittest.main()
