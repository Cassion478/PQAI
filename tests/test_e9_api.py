import pytest
from fastapi.testclient import TestClient
import io
import os

from api.app import app

def test_personal_collection_crud():
    with TestClient(app) as client:
        # 1. Create collection
        resp = client.post("/personal/collections", json={"name": "My E9 Collection"})
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert "id" in data
        assert data["name"] == "My E9 Collection"
        col_id = data["id"]
        
        # 2. List collections
        resp2 = client.get("/personal/collections")
        assert resp2.status_code == 200
        cols = resp2.json()
        assert any(c["id"] == col_id for c in cols)
        
        # 3. Invalid collection for upload
        import uuid
        dummy_uuid = str(uuid.uuid4())
        resp3 = client.post(f"/personal/collections/{dummy_uuid}/documents", files={"file": ("test.pdf", b"dummy")})
        assert resp3.status_code == 404
        
        # 4. Upload valid PDF (synthetic)
        import fitz
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((50, 50), "This is a test document for E9 API. E9 is cool.")
        pdf_bytes = doc.write()
        doc.close()
        
        resp4 = client.post(
            f"/personal/collections/{col_id}/documents", 
            files={"file": ("test_upload.pdf", pdf_bytes, "application/pdf")}
        )
        assert resp4.status_code == 200, resp4.text
        doc_data = resp4.json()
        assert doc_data["filename"] == "test_upload.pdf"
        assert doc_data["page_count"] == 1
        assert doc_data["chunk_count"] > 0
        assert doc_data["embedding_count"] > 0
        doc_id = doc_data["document_id"]
        
        # 5. Upload duplicate PDF
        resp5 = client.post(
            f"/personal/collections/{col_id}/documents", 
            files={"file": ("test_upload_2.pdf", pdf_bytes, "application/pdf")}
        )
        assert resp5.status_code == 409
        
        # 6. List documents
        resp6 = client.get(f"/personal/collections/{col_id}/documents")
        assert resp6.status_code == 200
        docs = resp6.json()
        assert len(docs) == 1
        assert docs[0]["document_id"] == doc_id
        
        # 7. Ask question with evidence
        from unittest.mock import patch
        with patch("generation.llm_service.LLMService.generate") as mock_generate:
            mock_generate.return_value = "This is a mocked answer."
            
            resp7 = client.post(
                f"/personal/collections/{col_id}/ask", 
                json={"query": "What is E9?", "top_k": 1}
            )
            assert resp7.status_code == 200, resp7.text
            ans = resp7.json()
            assert ans["query"] == "What is E9?"
            assert ans["answer"] == "This is a mocked answer."
            
        with patch("generation.llm_service.LLMService.generate") as mock_generate:
            def side_effect(query, context, is_judge=False, prompt_type="scientific", span=None):
                if prompt_type == "personal_validator":
                    return "SUPPORTED"
                return "E9 is an API integration."
            mock_generate.side_effect = side_effect
            
            resp8 = client.post(
                f"/personal/collections/{col_id}/ask", 
                json={"query": "What is E9?", "top_k": 2}
            )
            assert resp8.status_code == 200
            assert resp8.json()["validation"]["status"] == "SUPPORTED"
            
def test_scientific_regression():
    with TestClient(app) as client:
        # Make sure we didn't break /search
        resp = client.post("/search", json={
            "query": "machine learning",
            "mode": "vector",
            "top_k": 1,
            "rerank": False
        })
        assert resp.status_code == 200
