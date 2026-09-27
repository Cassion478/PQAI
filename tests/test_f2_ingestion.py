import pytest
import os
from fastapi.testclient import TestClient
import uuid
import time
from unittest.mock import patch, MagicMock
import psycopg

from api.app import app, services
from api.auth import create_access_token, hash_password

@pytest.fixture(scope="module", autouse=True)
def f2_cleanup():
    # Run before tests
    yield
    # Run after tests
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM chunks WHERE document_id IN (SELECT id FROM documents WHERE collection_id IN (SELECT id FROM collections WHERE name LIKE 'F2 Test%'))")
            cur.execute("DELETE FROM documents WHERE collection_id IN (SELECT id FROM collections WHERE name LIKE 'F2 Test%')")
            cur.execute("DELETE FROM collections WHERE name LIKE 'F2 Test%'")
        conn.commit()

def get_db():
    pool = services.get("pool")
    if pool:
        return pool.connection()
    raise RuntimeError("No pool")

def get_auth_client(client, db_connection):
    pwd = os.getenv("PQAI_DEFAULT_USER_PASSWORD", "password")
    hashed = hash_password(pwd)
    
    with db_connection.cursor() as cur:
        cur.execute("SELECT id FROM users WHERE username = 'test_f2_user'")
        row = cur.fetchone()
        if not row:
            cur.execute("INSERT INTO users (username, password_hash) VALUES ('test_f2_user', %s) RETURNING id", (hashed,))
            user_id = cur.fetchone()[0]
            db_connection.commit()
        else:
            user_id = row[0]
            
    token = create_access_token(data={"sub": str(user_id)})
    client.headers = {"Authorization": f"Bearer {token}"}
    return client

from ingestion.document_models import DocumentPage

@pytest.fixture(autouse=True)
def mock_parser():
    page = DocumentPage(page_number=1, text="mock text")
    with patch("api.app.PDFParser.parse", return_value=('mock_hash', [page])):
        with patch("ingestion.document_ingestion.PDFParser.parse", return_value=('mock_hash', [page])):
            yield

MINIMAL_PDF = b"dummy"

def test_f2_upload_lifecycle():
    with TestClient(app) as client:
        with get_db() as db_conn:
            client = get_auth_client(client, db_conn)
            resp = client.post("/personal/collections", json={"name": "F2 Test Collection Lifecycle"})
            test_collection = resp.json()["id"]
            
            with patch("api.app.DocumentEmbeddingProcessor.embed_document", return_value=1), patch("ingestion.document_repository.DocumentRepository.insert_chunks"):
                with patch("ingestion.document_repository.DocumentRepository.get_unembedded_chunks", return_value=[]):
                    response = client.post(
                        f"/personal/collections/{test_collection}/documents",
                        files={"file": ("test_f2.pdf", MINIMAL_PDF, "application/pdf")}
                    )
                    assert response.status_code == 200
                    assert response.json()["status"] == "READY"
                    
                    response_dup = client.post(
                        f"/personal/collections/{test_collection}/documents",
                        files={"file": ("test_f2.pdf", MINIMAL_PDF, "application/pdf")}
                    )
                    assert response_dup.status_code == 409
                    assert "fully processed" in response_dup.json()["detail"]

def test_f2_failed_recovery():
    with TestClient(app) as client:
        with get_db() as db_conn:
            client = get_auth_client(client, db_conn)
            resp = client.post("/personal/collections", json={"name": "F2 Test Collection Recovery"})
            test_collection = resp.json()["id"]
            
            with patch("api.app.DocumentEmbeddingProcessor.embed_document", side_effect=Exception("Mock embedding failure")), patch("ingestion.document_repository.DocumentRepository.insert_chunks"):
                response = client.post(
                    f"/personal/collections/{test_collection}/documents",
                    files={"file": ("test_f2_fail.pdf", MINIMAL_PDF, "application/pdf")}
                )
                assert response.status_code == 500
                assert "Embedding process failed" in response.json()["detail"]
                
            with db_conn.cursor() as cur:
                cur.execute("SELECT status FROM documents WHERE collection_id = %s AND filename = 'test_f2_fail.pdf'", (test_collection,))
                status = cur.fetchone()[0]
                assert status == "FAILED"
                
            # Recover
            with patch("api.app.DocumentEmbeddingProcessor.embed_document", return_value=1), patch("ingestion.document_repository.DocumentRepository.insert_chunks"):
                with patch("ingestion.document_repository.DocumentRepository.get_unembedded_chunks", return_value=[]):
                    response_recover = client.post(
                        f"/personal/collections/{test_collection}/documents",
                        files={"file": ("test_f2_fail.pdf", MINIMAL_PDF, "application/pdf")}
                    )
                    assert response_recover.status_code == 200
                    assert response_recover.json()["status"] == "READY"

def test_f2_stale_processing():
    with TestClient(app) as client:
        with get_db() as db_conn:
            client = get_auth_client(client, db_conn)
            resp = client.post("/personal/collections", json={"name": "F2 Test Collection Stale"})
            test_collection = resp.json()["id"]
            
            with db_conn.cursor() as cur:
                cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status, processing_started_at) VALUES (%s, 'dummy', 'stale.pdf', 'stale_hash', 'PROCESSING', NOW() - INTERVAL '15 minutes')", (test_collection,))
                db_conn.commit()
                
            with patch("ingestion.document_ingestion.DocumentIngestionService.ingest_pdf", side_effect=psycopg.errors.UniqueViolation):
                with patch("api.app.DocumentEmbeddingProcessor.embed_document", return_value=1), patch("ingestion.document_repository.DocumentRepository.insert_chunks"):
                    with patch("ingestion.document_repository.DocumentRepository.get_unembedded_chunks", return_value=[]):
                        with patch("api.app.PDFParser.parse", return_value=('stale_hash', [])):
                            response = client.post(
                                f"/personal/collections/{test_collection}/documents",
                                files={"file": ("stale.pdf", b"dummy", "application/pdf")}
                            )
                            assert response.status_code == 200
                            assert response.json()["status"] == "READY"

def test_f2_active_processing():
    with TestClient(app) as client:
        with get_db() as db_conn:
            client = get_auth_client(client, db_conn)
            resp = client.post("/personal/collections", json={"name": "F2 Test Collection Active"})
            test_collection = resp.json()["id"]
            
            with db_conn.cursor() as cur:
                cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status, processing_started_at) VALUES (%s, 'dummy', 'active.pdf', 'active_hash', 'PROCESSING', NOW())", (test_collection,))
                db_conn.commit()
                
            with patch("ingestion.document_ingestion.DocumentIngestionService.ingest_pdf", side_effect=psycopg.errors.UniqueViolation):
                with patch("api.app.PDFParser.parse", return_value=('active_hash', [])):
                    response = client.post(
                        f"/personal/collections/{test_collection}/documents",
                        files={"file": ("active.pdf", b"dummy", "application/pdf")}
                    )
                    assert response.status_code == 409
                    assert "currently being processed" in response.json()["detail"]
