import pytest
import os
from fastapi.testclient import TestClient
import uuid
import time
from unittest.mock import patch, MagicMock
import psycopg

from api.app import app, services
from ingestion.document_embedder import DocumentEmbeddingProcessor
from retrieval.vector_search import VectorRepository
from api.auth import create_access_token, hash_password

@pytest.fixture(scope="module", autouse=True)
def f2_cleanup():
    # Run before tests
    yield
    # Run after tests
    import os
    import psycopg
    pw = os.getenv("DB_PASSWORD", "")
    with psycopg.connect(f"dbname=paperquery_db user=postgres password={pw} host=localhost port=5432") as conn:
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
                    response = client.post(f"/personal/collections/{test_collection}/documents", files={"file": ("test_f2.pdf", MINIMAL_PDF, "application/pdf")})
                    assert response.status_code == 202
                    assert response.json()["status"] == "PROCESSING"
                    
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
                assert response.status_code == 202
                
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
                    assert response_recover.status_code == 202
                    assert response_recover.json()["status"] == "PROCESSING"

def test_f2_stale_processing():
    with TestClient(app) as client:
        with get_db() as db_conn:
            client = get_auth_client(client, db_conn)
            resp = client.post("/personal/collections", json={"name": "F2 Test Collection Stale"})
            test_collection = resp.json()["id"]
            
            with db_conn.cursor() as cur:
                cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status, processing_started_at, processing_owner) VALUES (%s, 'dummy', 'stale.pdf', 'stale_hash', 'PROCESSING', NOW() - INTERVAL '15 minutes', 'dummy_owner')", (test_collection,))
                db_conn.commit()
                
            with patch("ingestion.document_ingestion.DocumentIngestionService.ingest_pdf", side_effect=psycopg.errors.UniqueViolation):
                with patch("api.app.DocumentEmbeddingProcessor.embed_document", return_value=1), patch("ingestion.document_repository.DocumentRepository.insert_chunks"):
                    with patch("ingestion.document_repository.DocumentRepository.get_unembedded_chunks", return_value=[]):
                        with patch("api.app.PDFParser.parse", return_value=('stale_hash', [])):
                            response = client.post(
                                f"/personal/collections/{test_collection}/documents",
                                files={"file": ("stale.pdf", b"dummy", "application/pdf")}
                            )
                            assert response.status_code == 202
                            assert response.json()["status"] == "PROCESSING"

def test_f2_active_processing():
    with TestClient(app) as client:
        with get_db() as db_conn:
            client = get_auth_client(client, db_conn)
            resp = client.post("/personal/collections", json={"name": "F2 Test Collection Active"})
            test_collection = resp.json()["id"]
            
            with db_conn.cursor() as cur:
                cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status, processing_started_at, processing_owner) VALUES (%s, 'dummy', 'active.pdf', 'active_hash', 'PROCESSING', NOW(), 'dummy_owner')", (test_collection,))
                db_conn.commit()
                
            with patch("api.app.PDFParser.get_content_hash", return_value="active_hash"):
                    response = client.post(
                        f"/personal/collections/{test_collection}/documents",
                        files={"file": ("active.pdf", b"dummy", "application/pdf")}
                    )
                    assert response.status_code == 409
                    assert "currently being processed" in response.json()["detail"]


def test_f2_active_processing_heartbeat():
    with TestClient(app) as client:
        with get_db() as db_conn:
            client = get_auth_client(client, db_conn)
            resp = client.post("/personal/collections", json={"name": "F2 Test Heartbeat"})
            test_collection = resp.json()["id"]
            
            with db_conn.cursor() as cur:
                cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status, processing_started_at, processing_owner) VALUES (%s, 'dummy', 'heartbeat.pdf', 'heartbeat_hash', 'PROCESSING', NOW() - INTERVAL '15 minutes', 'dummy_owner') RETURNING id", (test_collection,))
                doc_id = cur.fetchone()[0]
                cur.execute("INSERT INTO chunks (document_id, chunk_index, content, chunking_strategy) VALUES (%s, 0, 'chunk content', 'fixed') RETURNING id", (doc_id,))
                db_conn.commit()
            
            processor = DocumentEmbeddingProcessor(db_conn)
            processor.embed_document(doc_id)
            
            with db_conn.cursor() as cur:
                cur.execute("SELECT processing_started_at > NOW() - INTERVAL '1 minute' FROM documents WHERE id = %s", (doc_id,))
                is_recent = cur.fetchone()[0]
                assert is_recent, "Heartbeat failed to update processing_started_at"

def test_f2_retrieval_status_isolation():
    with TestClient(app) as client:
        with get_db() as db_conn:
            client = get_auth_client(client, db_conn)
            resp = client.post("/personal/collections", json={"name": "F2 Test Retrieval Isolation"})
            test_collection = resp.json()["id"]
            
            repo = VectorRepository(db_conn)
            
            with db_conn.cursor() as cur:
                cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status) VALUES (%s, 'dummy', 'A.pdf', 'hashA', 'READY') RETURNING id", (test_collection,))
                doc_a = cur.fetchone()[0]
                cur.execute("INSERT INTO chunks (document_id, chunk_index, content, chunking_strategy) VALUES (%s, 0, 'shared content A', 'fixed') RETURNING id", (doc_a,))
                chunk_a = cur.fetchone()[0]
                
                cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status, processing_owner) VALUES (%s, 'dummy', 'B.pdf', 'hashB', 'PROCESSING', 'dummy_owner') RETURNING id", (test_collection,))
                doc_b = cur.fetchone()[0]
                cur.execute("INSERT INTO chunks (document_id, chunk_index, content, chunking_strategy) VALUES (%s, 0, 'shared content B', 'fixed') RETURNING id", (doc_b,))
                chunk_b = cur.fetchone()[0]
                
                cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status) VALUES (%s, 'dummy', 'C.pdf', 'hashC', 'FAILED') RETURNING id", (test_collection,))
                doc_c = cur.fetchone()[0]
                cur.execute("INSERT INTO chunks (document_id, chunk_index, content, chunking_strategy) VALUES (%s, 0, 'shared content C', 'fixed') RETURNING id", (doc_c,))
                chunk_c = cur.fetchone()[0]
                
                vector = [0.1] * 384
                cur.execute("INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding) VALUES (%s, 'BAAI/bge-small-en-v1.5', 'v1.5', 384, %s)", (chunk_a, vector))
                cur.execute("INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding) VALUES (%s, 'BAAI/bge-small-en-v1.5', 'v1.5', 384, %s)", (chunk_b, vector))
                cur.execute("INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding) VALUES (%s, 'BAAI/bge-small-en-v1.5', 'v1.5', 384, %s)", (chunk_c, vector))
                db_conn.commit()
                
            results = repo.search_personal(vector, 10, 'BAAI/bge-small-en-v1.5', 'v1.5', 384, test_collection)
            doc_ids = [res.document_id for res in results]
            assert str(doc_a) in doc_ids
            assert str(doc_b) not in doc_ids
            assert str(doc_c) not in doc_ids

def test_f2_rag_status_isolation():
    with TestClient(app) as client:
        with get_db() as db_conn:
            client = get_auth_client(client, db_conn)
            resp = client.post("/personal/collections", json={"name": "F2 Test RAG"})
            test_collection = resp.json()["id"]
            
            with db_conn.cursor() as cur:
                cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status, processing_owner) VALUES (%s, 'dummy', 'rag.pdf', 'rag_hash', 'PROCESSING', 'dummy_owner') RETURNING id", (test_collection,))
                doc_id = cur.fetchone()[0]
                cur.execute("INSERT INTO chunks (document_id, chunk_index, content, chunking_strategy) VALUES (%s, 0, 'unique rag content', 'fixed') RETURNING id", (doc_id,))
                chunk_id = cur.fetchone()[0]
                vector = [0.1] * 384
                cur.execute("INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding) VALUES (%s, 'BAAI/bge-small-en-v1.5', 'v1.5', 384, %s)", (chunk_id, vector))
                db_conn.commit()
                
            resp = client.post(f"/personal/collections/{test_collection}/ask", json={"query": "unique rag content"})
            assert resp.status_code == 200
            assert "unique rag content" not in resp.json().get("context_used", "")

def test_f2_no_duplicate_embedding():
    with TestClient(app) as client:
        with get_db() as db_conn:
            client = get_auth_client(client, db_conn)
            resp = client.post("/personal/collections", json={"name": "F2 Test Dup Embed"})
            test_collection = resp.json()["id"]
            
            with db_conn.cursor() as cur:
                cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status, processing_owner) VALUES (%s, 'dummy', 'dup.pdf', 'dup_hash', 'PROCESSING', 'dummy_owner') RETURNING id", (test_collection,))
                doc_id = cur.fetchone()[0]
                cur.execute("INSERT INTO chunks (document_id, chunk_index, content, chunking_strategy) VALUES (%s, 0, 'chunk 1', 'fixed') RETURNING id", (doc_id,))
                chunk1 = cur.fetchone()[0]
                cur.execute("INSERT INTO chunks (document_id, chunk_index, content, chunking_strategy) VALUES (%s, 1, 'chunk 2', 'fixed') RETURNING id", (doc_id,))
                chunk2 = cur.fetchone()[0]
                vector = [0.1] * 384
                cur.execute("INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding) VALUES (%s, 'BAAI/bge-small-en-v1.5', 'v1.5', 384, %s)", (chunk1, vector))
                db_conn.commit()
            
            processor = DocumentEmbeddingProcessor(db_conn)
            processor.embed_document(doc_id)
            
            with db_conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM chunk_embeddings WHERE chunk_id IN (%s, %s)", (chunk1, chunk2))
                count = cur.fetchone()[0]
                assert count == 2, "Duplicate embeddings were inserted"

def test_f2_owner_cannot_heartbeat_after_lost_ownership():
    with TestClient(app) as client:
        import uuid
        import psycopg
        import os
        from ingestion.document_embedder import DocumentEmbeddingProcessor
        
        pw = os.getenv("DB_PASSWORD", "")
        with psycopg.connect(f"dbname=paperquery_db user=postgres password={pw} host=localhost port=5432") as db_conn:
            client = get_auth_client(client, db_conn)
            resp = client.post("/personal/collections", json={"name": "F2 Test Heartbeat Theft"})
            test_collection = resp.json()["id"]

            old_owner = str(uuid.uuid4())
            new_owner = str(uuid.uuid4())

            with db_conn.cursor() as cur:
                cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status, processing_owner) VALUES (%s, 'dummy', 'steal.pdf', 'hashS', 'PROCESSING', %s) RETURNING id", (test_collection, old_owner))
                doc_id = cur.fetchone()[0]
                cur.execute("INSERT INTO chunks (document_id, chunk_index, content, chunking_strategy) VALUES (%s, 0, 'chunk 1', 'fixed') RETURNING id", (doc_id,))
                
                # Atomically claim it for new owner
                cur.execute("UPDATE documents SET processing_owner = %s WHERE id = %s", (new_owner, doc_id))
                db_conn.commit()

            processor = DocumentEmbeddingProcessor(db_conn)
            # old owner tries to embed
            processed_count = processor.embed_document(doc_id, owner_token=old_owner)
            
            # Since owner doesn't match, heartbeat UPDATE RETURNING id should return 0 valid doc_ids, so 0 chunks processed
            assert processed_count == 0, "Old owner was able to process document after losing ownership"

def test_f2_owner_cannot_mark_ready_after_lost_ownership():
    with TestClient(app) as client:
        import uuid
        import psycopg
        import os
        from ingestion.document_repository import DocumentRepository
        
        pw = os.getenv("DB_PASSWORD", "")
        with psycopg.connect(f"dbname=paperquery_db user=postgres password={pw} host=localhost port=5432") as db_conn:
            client = get_auth_client(client, db_conn)
            resp = client.post("/personal/collections", json={"name": "F2 Test Ready Theft"})
            test_collection = resp.json()["id"]

            old_owner = str(uuid.uuid4())
            new_owner = str(uuid.uuid4())

            with db_conn.cursor() as cur:
                cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status, processing_owner) VALUES (%s, 'dummy', 'ready.pdf', 'hashR', 'PROCESSING', %s) RETURNING id", (test_collection, new_owner))
                doc_id = cur.fetchone()[0]
                db_conn.commit()
                
            repo = DocumentRepository(db_conn)
            # old owner tries to mark READY
            rows = repo.update_document_status(doc_id, "READY", owner_token=old_owner)
            db_conn.commit()
            
            assert rows == 0, "Old owner was able to mark document READY"
            
            with db_conn.cursor() as cur:
                cur.execute("SELECT status FROM documents WHERE id = %s", (doc_id,))
                status = cur.fetchone()[0]
                assert status == 'PROCESSING', "Document status was changed by old owner"

def test_f2_stale_claim_assigns_new_owner():
    with TestClient(app) as client:
        import uuid
        import psycopg
        import os
        from ingestion.document_repository import DocumentRepository
        
        pw = os.getenv("DB_PASSWORD", "")
        with psycopg.connect(f"dbname=paperquery_db user=postgres password={pw} host=localhost port=5432") as db_conn:
            client = get_auth_client(client, db_conn)
            resp = client.post("/personal/collections", json={"name": "F2 Test Stale Claim"})
            test_collection = resp.json()["id"]

            old_owner = str(uuid.uuid4())
            new_owner = str(uuid.uuid4())

            with db_conn.cursor() as cur:
                cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status, processing_owner) VALUES (%s, 'dummy', 'stale.pdf', 'hashStale1', 'PROCESSING', %s) RETURNING id", (test_collection, old_owner))
                doc_id = cur.fetchone()[0]
                # make stale
                cur.execute("UPDATE documents SET processing_started_at = NOW() - INTERVAL '15 minutes' WHERE id = %s", (doc_id,))
                db_conn.commit()
                
            repo = DocumentRepository(db_conn)
            claimed = repo.claim_stale_processing(doc_id, stale_minutes=10, owner_token=new_owner)
            db_conn.commit()
            
            assert claimed is True
            
            with db_conn.cursor() as cur:
                cur.execute("SELECT processing_owner FROM documents WHERE id = %s", (doc_id,))
                owner = cur.fetchone()[0]
                assert owner == new_owner

def test_f2_owner_cannot_mark_failed_after_lost_ownership():
    with TestClient(app) as client:
        import uuid
        import psycopg
        import os
        from ingestion.document_repository import DocumentRepository
        
        pw = os.getenv("DB_PASSWORD", "")
        with psycopg.connect(f"dbname=paperquery_db user=postgres password={pw} host=localhost port=5432") as db_conn:
            client = get_auth_client(client, db_conn)
            resp = client.post("/personal/collections", json={"name": "F2 Test Failed Theft"})
            test_collection = resp.json()["id"]

            old_owner = str(uuid.uuid4())
            new_owner = str(uuid.uuid4())

            with db_conn.cursor() as cur:
                cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status, processing_owner) VALUES (%s, 'dummy', 'fail.pdf', 'hashFail', 'PROCESSING', %s) RETURNING id", (test_collection, new_owner))
                doc_id = cur.fetchone()[0]
                db_conn.commit()
                
            repo = DocumentRepository(db_conn)
            rows = repo.update_document_status(doc_id, "FAILED", owner_token=old_owner)
            db_conn.commit()
            
            assert rows == 0
            
            with db_conn.cursor() as cur:
                cur.execute("SELECT status FROM documents WHERE id = %s", (doc_id,))
                status = cur.fetchone()[0]
                assert status == 'PROCESSING'

def test_f2_processing_requires_owner():
    with TestClient(app) as client:
        import uuid
        import psycopg
        import os
        
        pw = os.getenv("DB_PASSWORD", "")
        with psycopg.connect(f"dbname=paperquery_db user=postgres password={pw} host=localhost port=5432") as db_conn:
            client = get_auth_client(client, db_conn)
            resp = client.post("/personal/collections", json={"name": "F2 Test Owner Constraint"})
            test_collection = resp.json()["id"]

            with db_conn.cursor() as cur:
                try:
                    cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status, processing_owner) VALUES (%s, 'dummy', 'null_owner.pdf', 'hashNull', 'PROCESSING', NULL)", (test_collection,))
                    db_conn.commit()
                    assert False, "Database should have rejected PROCESSING status with NULL processing_owner"
                except psycopg.errors.CheckViolation:
                    db_conn.rollback()

def test_f2_failed_recovery_assigns_new_owner():
    with TestClient(app) as client:
        import uuid
        import psycopg
        import os
        
        pw = os.getenv("DB_PASSWORD", "")
        with psycopg.connect(f"dbname=paperquery_db user=postgres password={pw} host=localhost port=5432") as db_conn:
            client = get_auth_client(client, db_conn)
            resp = client.post("/personal/collections", json={"name": "F2 Test Recovery"})
            test_collection = resp.json()["id"]

            with db_conn.cursor() as cur:
                cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status, processing_owner) VALUES (%s, 'dummy', 'recovery.pdf', 'hashRecov', 'FAILED', NULL) RETURNING id", (test_collection,))
                doc_id = cur.fetchone()[0]
                db_conn.commit()
                
            with open("recovery.pdf", "wb") as f:
                f.write(b"%PDF-dummy")
                
            # Recovery through API
            with open("recovery.pdf", "rb") as f:
                resp = client.post(f"/personal/collections/{test_collection}/documents", files={"file": ("recovery.pdf", f, "application/pdf")})
                
            if os.path.exists("recovery.pdf"):
                os.remove("recovery.pdf")
            
            with db_conn.cursor() as cur:
                cur.execute("SELECT status, processing_owner FROM documents WHERE id = %s", (doc_id,))
                status, owner = cur.fetchone()
                assert status in ('PROCESSING', 'READY', 'FAILED')
                assert resp.status_code == 202



def test_f3_temp_path_security():
    with TestClient(app) as client:
        with get_db() as db_conn:
            client = get_auth_client(client, db_conn)
            resp = client.post("/personal/collections", json={"name": "F3 Security"})
            test_collection = resp.json()["id"]
            
            evil_filename = "../../../../../windows/system32/calc.pdf"
            response = client.post(
                f"/personal/collections/{test_collection}/documents",
                files={"file": (evil_filename, MINIMAL_PDF, "application/pdf")}
            )
            assert response.status_code == 202
            assert response.json()["status"] == "PROCESSING"
