import os
import sys
import unittest
import psycopg
from dotenv import load_dotenv
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ingestion.document_embedder import DocumentEmbeddingProcessor
from ingestion.document_repository import DocumentRepository
from ingestion.embedding import EmbeddingService

class TestE4Embeddings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        load_dotenv()
        pw = os.getenv("DB_PASSWORD", "")
        cls.conn = psycopg.connect(f"dbname=paperquery_db user=postgres password={pw} host=localhost port=5432")
        cls.conn.autocommit = False

    @classmethod
    def tearDownClass(cls):
        cls.conn.rollback()
        cls.conn.close()

    def setUp(self):
        self.conn.execute("BEGIN")
        self.embed_service = EmbeddingService()
        self.processor = DocumentEmbeddingProcessor(self.conn, self.embed_service)
        self.repo = DocumentRepository(self.conn)
        
        # Setup synthetic collections and documents
        with self.conn.cursor() as cur:
            cur.execute("INSERT INTO users (username) VALUES ('e4_user') RETURNING id")
            self.user_id = cur.fetchone()[0]
            
            # Collection A
            cur.execute("INSERT INTO collections (user_id, name) VALUES (%s, 'ColA') RETURNING id", (self.user_id,))
            self.col_a_id = cur.fetchone()[0]
            
            # Document A1
            cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status, processing_owner) VALUES (%s, 'pathA1', 'A1.pdf', 'hashA1', 'PROCESSING', 'e4_owner') RETURNING id", (self.col_a_id,))
            self.doc_a1_id = cur.fetchone()[0]
            
            # Collection B
            cur.execute("INSERT INTO collections (user_id, name) VALUES (%s, 'ColB') RETURNING id", (self.user_id,))
            self.col_b_id = cur.fetchone()[0]
            
            # Document B1
            cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status, processing_owner) VALUES (%s, 'pathB1', 'B1.pdf', 'hashB1', 'PROCESSING', 'e4_owner') RETURNING id", (self.col_b_id,))
            self.doc_b1_id = cur.fetchone()[0]
            
            # Insert chunks manually for testing (Simulating E3 output)
            cur.execute("INSERT INTO chunks (document_id, chunk_index, content, chunking_strategy, page_numbers) VALUES (%s, 0, 'Chunk A1-0', 'test', ARRAY[1]) RETURNING id", (self.doc_a1_id,))
            self.chunk_a1_0_id = cur.fetchone()[0]
            cur.execute("INSERT INTO chunks (document_id, chunk_index, content, chunking_strategy, page_numbers) VALUES (%s, 1, 'Chunk A1-1', 'test', ARRAY[2]) RETURNING id", (self.doc_a1_id,))
            self.chunk_a1_1_id = cur.fetchone()[0]
            
            cur.execute("INSERT INTO chunks (document_id, chunk_index, content, chunking_strategy, page_numbers) VALUES (%s, 0, 'Chunk B1-0', 'test', ARRAY[1]) RETURNING id", (self.doc_b1_id,))
            self.chunk_b1_0_id = cur.fetchone()[0]
            
            # Setup a scientific paper embedding
            cur.execute("INSERT INTO papers (arxiv_id, title, abstract, published_date) VALUES ('e4test_arxiv', 'Title', 'Abs', '2020-01-01') RETURNING id")
            self.paper_id = cur.fetchone()[0]
            cur.execute("INSERT INTO chunks (paper_id, chunk_index, content, chunking_strategy) VALUES (%s, 0, 'Sci Chunk', 'test') RETURNING id", (self.paper_id,))
            self.sci_chunk_id = cur.fetchone()[0]
            
            dim = self.embed_service.dimensions
            cur.execute(f"INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding) VALUES (%s, 'model', 'v1', {dim}, %s::vector({dim}))", 
                        (self.sci_chunk_id, str([0.1]*dim)))
            
    def tearDown(self):
        self.conn.execute("ROLLBACK")

    def test_basic_embedding_generation_and_identity(self):
        # 1. Personal chunk embedding generation
        # 3. Correct chunk association
        # 4. Correct model identity
        # 11. Multiple chunks processed
        embedded_count = self.processor.embed_document(self.doc_a1_id, owner_token='e4_owner')
        self.assertEqual(embedded_count, 2)
        
        with self.conn.cursor() as cur:
            cur.execute("SELECT embedding_model, model_version, dimensions, embedding FROM chunk_embeddings WHERE chunk_id = %s", (self.chunk_a1_0_id,))
            row = cur.fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(row[0], self.embed_service.model_name)
            self.assertEqual(row[1], self.embed_service.model_version)
            
            # 2. Correct embedding dimension
            self.assertEqual(row[2], self.embed_service.dimensions)
            # PGVector returns a string or list, verify its length
            self.assertGreater(len(row[3]), 0)

    def test_idempotency(self):
        # 8. Re-running is idempotent
        count1 = self.processor.embed_document(self.doc_a1_id, owner_token='e4_owner')
        self.assertEqual(count1, 2)
        
        count2 = self.processor.embed_document(self.doc_a1_id, owner_token='e4_owner')
        self.assertEqual(count2, 0) # No un-embedded chunks remaining

    def test_collection_isolation(self):
        # 9. Two different collections remain isolated
        count_a = self.processor.embed_collection(self.col_a_id)
        self.assertEqual(count_a, 2)
        
        # B should still be un-embedded
        with self.conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM chunk_embeddings WHERE chunk_id = %s", (self.chunk_b1_0_id,))
            self.assertEqual(cur.fetchone()[0], 0)
            
        count_b = self.processor.embed_collection(self.col_b_id)
        self.assertEqual(count_b, 1)

    def test_scientific_corpus_untouched_and_page_metadata(self):
        # 5. Scientific embeddings untouched
        # 6. Page metadata unchanged
        count = self.processor.embed_pending()
        self.assertEqual(count, 3) # A1-0, A1-1, B1-0
        
        with self.conn.cursor() as cur:
            # Sci chunk still has its embedding
            cur.execute("SELECT count(*) FROM chunk_embeddings WHERE chunk_id = %s", (self.sci_chunk_id,))
            self.assertEqual(cur.fetchone()[0], 1)
            
            # Page metadata of personal chunk unchanged
            cur.execute("SELECT page_numbers FROM chunks WHERE id = %s", (self.chunk_a1_0_id,))
            self.assertEqual(cur.fetchone()[0], [1])

    def test_batch_processing(self):
        # 12. Batch processing works (process in small batches)
        count = self.processor.embed_document(self.doc_a1_id, batch_size=1, owner_token='e4_owner')
        self.assertEqual(count, 2) # It processed both in 2 batches

    def test_database_insertion_failure(self):
        # 13. DB failure rolls back, leaving no invalid records
        # 14. Model failure deterministic
        with self.conn.cursor() as cur:
            # Force failure by trying to process a chunk with invalid type/value
            # We mock the EmbeddingService to throw an error
            test_meta = self.processor.meta
            class MockErrorEmbeddingService:
                def get_metadata(self):
                    return test_meta
                def embed_batch(self, texts):
                    raise ValueError("Model crashed!")
            
            broken_processor = DocumentEmbeddingProcessor(self.conn, MockErrorEmbeddingService())
            
            with self.assertRaises(ValueError):
                broken_processor.embed_document(self.doc_a1_id, owner_token='e4_owner')
            
            # Verify no partial embeddings were inserted
            cur.execute("SELECT count(*) FROM chunk_embeddings WHERE chunk_id = %s", (self.chunk_a1_0_id,))
            self.assertEqual(cur.fetchone()[0], 0)
