import pytest
from fastapi.testclient import TestClient
import io
import os
import uuid

from api.app import app

def get_auth_headers(client: TestClient) -> dict:
    username = f"testuser_{uuid.uuid4()}"
    password = "securepassword"
    client.post("/auth/register", json={"username": username, "password": password})
    res = client.post("/auth/token", data={"username": username, "password": password})
    return {"Authorization": f"Bearer {res.json()['access_token']}"}

def test_personal_collection_crud():
    with TestClient(app) as client:
        headers = get_auth_headers(client)
        # 1. Create collection
        resp = client.post("/personal/collections", json={"name": "My E9 Collection"}, headers=headers)
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert "id" in data
        assert data["name"] == "My E9 Collection"
        col_id = data["id"]
        
        # 2. List collections
        resp2 = client.get("/personal/collections", headers=headers)
        assert resp2.status_code == 200
        cols = resp2.json()
        assert any(c["id"] == col_id for c in cols)
        
        # 3. Invalid collection for upload
        dummy_uuid = str(uuid.uuid4())
        resp3 = client.post(f"/personal/collections/{dummy_uuid}/documents", files={"file": ("test.pdf", b"dummy")}, headers=headers)
        assert resp3.status_code == 404
        
        # 4. Upload valid PDF (synthetic)
        # Create a simple PDF for test
        import fitz
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((50, 50), "This is a test personal document.")
        pdf_bytes = doc.write()
        doc.close()
        
        resp4 = client.post(
            f"/personal/collections/{col_id}/documents",
            files={"file": ("test_doc.pdf", pdf_bytes, "application/pdf")},
            headers=headers
        )
        assert resp4.status_code == 202
        doc_data = resp4.json()
        assert "document_id" in doc_data
        assert doc_data["filename"] == "test_doc.pdf"
        assert doc_data["chunk_count"] == 0
        
        # 5. List documents
        resp5 = client.get(f"/personal/collections/{col_id}/documents", headers=headers)
        assert resp5.status_code == 200
        docs = resp5.json()
        assert len(docs) == 1
        assert docs[0]["filename"] == "test_doc.pdf"
        
        # 6. Ask question
        resp6 = client.post(
            f"/personal/collections/{col_id}/ask",
            json={"query": "What does the document say?"},
            headers=headers
        )
        assert resp6.status_code == 200
        ans = resp6.json()
        assert "answer" in ans
        assert "sources" in ans
        
        # 7. Ask with invalid document
        resp7 = client.post(
            f"/personal/collections/{col_id}/ask",
            json={"query": "hello", "document_id": str(uuid.uuid4())},
            headers=headers
        )
        # Assuming the validator or pipeline handles this cleanly (E6 behavior)
        assert resp7.status_code == 200
