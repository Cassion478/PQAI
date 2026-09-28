import unittest
from unittest.mock import patch, MagicMock
from ui.api_client import PQAIClient, APIClientError
import streamlit as st
from ui.components.personal import render_personal_tab

class TestUIPersonalAPIClient(unittest.TestCase):
    def setUp(self):
        self.client = PQAIClient(base_url="http://localhost:8000", timeout=5.0, token="mock_token")

    @patch("httpx.Client.post")
    def test_create_personal_collection(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"id": "col-123", "name": "My Collection"}
        mock_post.return_value = mock_resp
        res = self.client.create_personal_collection("My Collection")
        self.assertEqual(res["id"], "col-123")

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

    @patch("httpx.Client.get")
    def test_api_error_handling(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 404
        mock_resp.json.return_value = {"detail": "Not found"}
        mock_get.return_value = mock_resp
        with self.assertRaises(APIClientError):
            self.client.list_personal_documents("invalid")

class TestUIPersonalComponent(unittest.TestCase):
    def setUp(self):
        st.session_state.clear()
        st.session_state.token = "mock_token"
        self.client = MagicMock()
        self.client.list_personal_collections.return_value = [{"id": "col-1", "name": "Col A"}]
        self.client.list_personal_documents.return_value = [{"filename": "doc.pdf", "created_at": "2026"}]

    @patch("streamlit.rerun")
    @patch("streamlit.success")
    @patch("streamlit.file_uploader")
    @patch("streamlit.button")
    def test_successful_upload(self, mock_button, mock_uploader, mock_success, mock_rerun):
        st.session_state.active_collection_id = "col-1"
        mock_file = MagicMock()
        mock_file.read.return_value = b"test"
        mock_file.name = "test.pdf"
        mock_uploader.return_value = mock_file
        
        # Simulate upload button click
        mock_button.side_effect = lambda text, **kwargs: True if "Upload to Collection" in text else False
        
        self.client.upload_personal_document.return_value = {
            "filename": "test.pdf",
            "page_count": 1,
            "chunk_count": 5,
            "embedding_count": 5
        }
        
        # Run component
        render_personal_tab(self.client)
        
        # Verify success flow
        self.assertIn("upload_success", st.session_state)
        mock_rerun.assert_called_once()
        self.client.upload_personal_document.assert_called_once_with("col-1", b"test", "test.pdf")

    @patch("streamlit.rerun")
    @patch("streamlit.warning")
    @patch("streamlit.file_uploader")
    @patch("streamlit.button")
    def test_duplicate_upload(self, mock_button, mock_uploader, mock_warning, mock_rerun):
        st.session_state.active_collection_id = "col-1"
        mock_file = MagicMock()
        mock_file.read.return_value = b"test"
        mock_file.name = "test.pdf"
        mock_uploader.return_value = mock_file
        
        # Simulate upload button click
        mock_button.side_effect = lambda text, **kwargs: True if "Upload to Collection" in text else False
        
        # Simulate 409 API error
        error = APIClientError("Duplicate", status_code=409)
        self.client.upload_personal_document.side_effect = error
        
        # Run component
        render_personal_tab(self.client)
        
        # Verify duplicate handling
        self.assertNotIn("upload_success", st.session_state)
        mock_warning.assert_called_with("⚠️ **This document is already uploaded in this collection.**\n\nYou can ask questions about the existing document below.")

    @patch("streamlit.markdown")
    def test_collection_switching(self, mock_markdown):
        st.session_state.active_collection_id = "col-1"
        render_personal_tab(self.client)
        
        # Document rendering checked by asserting markdown calls
        calls = [call.args[0] for call in mock_markdown.call_args_list if isinstance(call.args[0], str)]
        self.assertTrue(any("- 📄 `doc.pdf`" in c for c in calls))

    @patch("streamlit.chat_input")
    @patch("streamlit.chat_message")
    def test_chat_behavior(self, mock_chat_message, mock_chat_input):
        st.session_state.active_collection_id = "col-1"
        mock_chat_input.return_value = "What is this?"
        self.client.ask_personal.return_value = {
            "answer": "This is a test.",
            "validation": {"status": "SUPPORTED"},
            "sources": [{"filename": "test.pdf", "pages": [1], "chunk_id": "chunk-1"}]
        }
        
        render_personal_tab(self.client)
        
        # Verify history appended
        history = st.session_state.personal_chat_history["col-1"]
        self.assertEqual(history[0]["role"], "user")
        self.assertEqual(history[0]["content"], "What is this?")
        self.assertEqual(history[1]["role"], "assistant")
        self.assertEqual(history[1]["content"], "This is a test.")
        self.assertEqual(history[1]["validation_status"], "SUPPORTED")

if __name__ == "__main__":
    unittest.main()
