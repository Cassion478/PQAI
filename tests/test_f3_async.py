import os
import uuid
import tempfile
import pytest
from unittest.mock import patch, MagicMock

from api.app import services
import psycopg
from contextlib import contextmanager

@contextmanager
def get_db():
    pw = os.getenv("DB_PASSWORD", "")
    with psycopg.connect(f"dbname=paperquery_db user=postgres password={pw} host=localhost port=5432") as conn:
        yield conn

from ingestion.document_repository import DocumentRepository
from ingestion.background_processing import process_document_background

MINIMAL_PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R >>\nendobj\n4 0 obj\n<< /Length 44 >>\nstream\nBT /F1 12 Tf 100 700 Td (Hello World) Tj ET\nendstream\nendobj\nxref\n0 5\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n0000000214 00000 n \ntrailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n309\n%%EOF\n"

@pytest.fixture
def test_setup():
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO users (username, password_hash) VALUES (%s, 'hash') RETURNING id", (str(uuid.uuid4()),))
            user_id = cur.fetchone()[0]
            cur.execute("INSERT INTO collections (user_id, name) VALUES (%s, 'F3 Collection') RETURNING id", (user_id,))
            col_id = cur.fetchone()[0]
        conn.commit()
    return user_id, col_id

def test_f3_background_success_and_cleanup(test_setup):
    user_id, col_id = test_setup
    
    tmp_dir = tempfile.mkdtemp()
    temp_path = os.path.join(tmp_dir, f"{uuid.uuid4()}.pdf")
    with open(temp_path, "wb") as f:
        f.write(MINIMAL_PDF)
        
    owner_token = str(uuid.uuid4())
    from psycopg_pool import ConnectionPool
    pw = os.getenv("DB_PASSWORD", "")
    pool = ConnectionPool(f"dbname=paperquery_db user=postgres password={pw} host=localhost port=5432")
    
    with get_db() as conn:
        repo = DocumentRepository(conn)
        doc_id = repo.insert_document(col_id, temp_path, "f3_success.pdf", "hash_succ", owner_token)
        conn.commit()
        
    # Run the background function synchronously
    process_document_background(str(doc_id), temp_path, tmp_dir, owner_token, pool)
    
    # Check DB state
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT status, processing_owner FROM documents WHERE id = %s", (doc_id,))
            status, owner = cur.fetchone()
            assert status == "READY"
            assert owner is None  # F2 cleared owner on READY
            
    # Check cleanup
    assert not os.path.exists(temp_path)
    assert not os.path.exists(tmp_dir)

def test_f3_background_failure_and_cleanup(test_setup):
    user_id, col_id = test_setup
    
    tmp_dir = tempfile.mkdtemp()
    temp_path = os.path.join(tmp_dir, f"{uuid.uuid4()}.pdf")
    with open(temp_path, "wb") as f:
        f.write(MINIMAL_PDF)
        
    owner_token = str(uuid.uuid4())
    from psycopg_pool import ConnectionPool
    pw = os.getenv("DB_PASSWORD", "")
    pool = ConnectionPool(f"dbname=paperquery_db user=postgres password={pw} host=localhost port=5432")
    
    with get_db() as conn:
        repo = DocumentRepository(conn)
        doc_id = repo.insert_document(col_id, temp_path, "f3_fail.pdf", "hash_fail", owner_token)
        conn.commit()
        
    # Force an exception in embedding
    with patch("ingestion.background_processing.DocumentEmbeddingProcessor.embed_document", side_effect=Exception("mock embed err")):
        process_document_background(str(doc_id), temp_path, tmp_dir, owner_token, pool)
        
    # Check DB state
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT status, processing_owner FROM documents WHERE id = %s", (doc_id,))
            status, owner = cur.fetchone()
            assert status == "FAILED"
            assert owner is None  # F2 cleared owner on FAILED
            
    # Check cleanup
    assert not os.path.exists(temp_path)
    assert not os.path.exists(tmp_dir)

def test_f3_background_unexpected_crash_cleanup(test_setup):
    user_id, col_id = test_setup
    
    tmp_dir = tempfile.mkdtemp()
    temp_path = os.path.join(tmp_dir, f"{uuid.uuid4()}.pdf")
    with open(temp_path, "wb") as f:
        f.write(MINIMAL_PDF)
        
    owner_token = str(uuid.uuid4())
    from psycopg_pool import ConnectionPool
    pw = os.getenv("DB_PASSWORD", "")
    pool = ConnectionPool(f"dbname=paperquery_db user=postgres password={pw} host=localhost port=5432")
    
    with get_db() as conn:
        repo = DocumentRepository(conn)
        doc_id = repo.insert_document(col_id, temp_path, "f3_crash.pdf", "hash_crash", owner_token)
        conn.commit()
        
    # Force a hard exception where cleanup still runs in finally block
    with patch("ingestion.background_processing.PDFParser.parse", side_effect=RuntimeError("HARD CRASH")):
        process_document_background(str(doc_id), temp_path, tmp_dir, owner_token, pool)
        
    # Check DB state (the outer except should mark it FAILED)
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT status FROM documents WHERE id = %s", (doc_id,))
            assert cur.fetchone()[0] == "FAILED"
            
    # Check cleanup
    assert not os.path.exists(temp_path)
    assert not os.path.exists(tmp_dir)

def test_f3_independent_db_connection():
    from psycopg_pool import ConnectionPool
    pw = os.getenv("DB_PASSWORD", "")
    pool = ConnectionPool(f"dbname=paperquery_db user=postgres password={pw} host=localhost port=5432")
    
    with patch.object(pool, 'connection') as mock_conn_method:
        tmp_dir = tempfile.mkdtemp()
        temp_path = os.path.join(tmp_dir, "test.pdf")
        
        # We don't care if it fails, just that it asks the pool for a connection
        process_document_background("dummy_id", temp_path, tmp_dir, "dummy_token", pool)
        
        assert mock_conn_method.called, "Background worker did not request its own connection from the pool"


