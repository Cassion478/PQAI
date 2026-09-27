import os
import sys
import unittest
import psycopg
from dotenv import load_dotenv
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ingestion.embedding import EmbeddingService
from retrieval.vector_search import VectorSearchService, VectorRepository

class TestE5Retrieval(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        load_dotenv()
        pw = os.getenv("DB_PASSWORD", "")
        cls.conn = psycopg.connect(f"dbname=paperquery_db user=postgres password={pw} host=localhost port=5432")
        cls.conn.autocommit = True
        cls.embed_service = EmbeddingService()
        cls.repo = VectorRepository(cls.conn)
        cls.service = VectorSearchService(cls.embed_service, cls.repo)
        
        with cls.conn.cursor() as cur:
            # Clean up aborted previous runs
            cur.execute("DELETE FROM users WHERE username = 'e5_user'")
            cur.execute("DELETE FROM papers WHERE arxiv_id = 'e5test_arxiv'")
            
            # Create a user
            cur.execute("INSERT INTO users (username) VALUES ('e5_user') RETURNING id")
            cls.user_id = cur.fetchone()[0]
            
            # ----------------------------------------
            # Collection A Setup
            # ----------------------------------------
            cur.execute("INSERT INTO collections (user_id, name) VALUES (%s, 'ColA') RETURNING id", (cls.user_id,))
            cls.col_a_id = cur.fetchone()[0]
            
            cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status) VALUES (%s, 'pathA1', 'quantum_notes_A.pdf', 'hashA1', 'READY') RETURNING id", (cls.col_a_id,))
            cls.doc_a1_id = cur.fetchone()[0]
            
            cur.execute("INSERT INTO chunks (document_id, chunk_index, content, chunking_strategy, page_numbers) VALUES (%s, 0, 'This is a note about quantum computing in collection A.', 'test', ARRAY[1]) RETURNING id", (cls.doc_a1_id,))
            cls.chunk_a1_0_id = cur.fetchone()[0]
            
            # Embed chunk A1_0
            vec_a = cls.embed_service.embed_text("This is a note about quantum computing in collection A.")
            dim = cls.embed_service.dimensions
            cur.execute(f"INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding) VALUES (%s, %s, %s, {dim}, %s::vector({dim}))", 
                        (cls.chunk_a1_0_id, cls.embed_service.model_name, cls.embed_service.model_version, str(vec_a)))

            # ----------------------------------------
            # Collection B Setup (The Negative Test Target)
            # ----------------------------------------
            cur.execute("INSERT INTO collections (user_id, name) VALUES (%s, 'ColB') RETURNING id", (cls.user_id,))
            cls.col_b_id = cur.fetchone()[0]
            
            cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status) VALUES (%s, 'pathB1', 'quantum_notes_B.pdf', 'hashB1', 'READY') RETURNING id", (cls.col_b_id,))
            cls.doc_b1_id = cur.fetchone()[0]
            
            cur.execute("INSERT INTO chunks (document_id, chunk_index, content, chunking_strategy, page_numbers) VALUES (%s, 0, 'This is a note about quantum computing in collection B.', 'test', ARRAY[1]) RETURNING id", (cls.doc_b1_id,))
            cls.chunk_b1_0_id = cur.fetchone()[0]
            
            
            # Embed chunk B1_0
            vec_b = cls.embed_service.embed_text("This is a note about quantum computing in collection B.")
            cur.execute(f"INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding) VALUES (%s, %s, %s, {dim}, %s::vector({dim}))", 
                        (cls.chunk_b1_0_id, cls.embed_service.model_name, cls.embed_service.model_version, str(vec_b)))
            
            # ----------------------------------------
            # Scientific Corpus Setup
            # ----------------------------------------
            cur.execute("INSERT INTO papers (arxiv_id, title, abstract, published_date) VALUES ('e5test_arxiv', 'Quantum computing research', 'Abs', '2020-01-01') RETURNING id")
            cls.paper_id = cur.fetchone()[0]
            cur.execute("INSERT INTO chunks (paper_id, chunk_index, content, chunking_strategy) VALUES (%s, 0, 'Scientific paper about quantum computing.', 'test') RETURNING id", (cls.paper_id,))
            cls.sci_chunk_id = cur.fetchone()[0]
            
            vec_sci = cls.embed_service.embed_text("Scientific paper about quantum computing.")
            cur.execute(f"INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding) VALUES (%s, %s, %s, {dim}, %s::vector({dim}))", 
                        (cls.sci_chunk_id, cls.embed_service.model_name, cls.embed_service.model_version, str(vec_sci)))

    @classmethod
    def tearDownClass(cls):
        with cls.conn.cursor() as cur:
            cur.execute("DELETE FROM users WHERE id = %s", (cls.user_id,))
            cur.execute("DELETE FROM papers WHERE id = %s", (cls.paper_id,))
        cls.conn.close()

    def setUp(self):
        pass

    def tearDown(self):
        pass

    def test_cross_collection_negative_test(self):
        """MANDATORY TEST: Collection A cannot retrieve Collection B chunks."""
        # Querying Collection A for quantum computing
        results = self.service.search_personal(
            query="quantum computing",
            collection_id=self.col_a_id,
            top_k=5
        )
        
        self.assertTrue(len(results) > 0)
        
        # Verify Document A is returned
        returned_doc_ids = [res.document_id for res in results]
        self.assertIn(str(self.doc_a1_id), returned_doc_ids)
        
        # Verify Document B is NEVER returned
        self.assertNotIn(str(self.doc_b1_id), returned_doc_ids)
        
        # Verify Scientific Chunk is NEVER returned
        # PersonalRetrievalResult does not have paper_id, but chunk_id shouldn't be sci_chunk_id
        returned_chunk_ids = [res.chunk_id for res in results]
        self.assertNotIn(str(self.sci_chunk_id), returned_chunk_ids)
        
    def test_metadata_preservation(self):
        """Verify filename, page_numbers, chunk_index, content are preserved."""
        results = self.service.search_personal(
            query="quantum computing collection A",
            collection_id=self.col_a_id,
            top_k=1
        )
        self.assertEqual(len(results), 1)
        res = results[0]
        
        self.assertEqual(res.chunk_id, str(self.chunk_a1_0_id))
        self.assertEqual(res.document_id, str(self.doc_a1_id))
        self.assertEqual(res.filename, 'quantum_notes_A.pdf')
        self.assertEqual(res.page_numbers, [1])
        self.assertEqual(res.chunk_index, 0)
        self.assertTrue("collection A" in res.content)
        self.assertTrue(res.similarity > 0)
        self.assertEqual(res.embedding_model, self.embed_service.model_name)
        
    def test_document_filtering(self):
        """Verify filtering by specific document ID works."""
        # Create a second document in Collection A
        with self.conn.cursor() as cur:
            cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status) VALUES (%s, 'pathA2', 'A2.pdf', 'hashA2', 'READY') RETURNING id", (self.col_a_id,))
            doc_a2_id = cur.fetchone()[0]
            
            cur.execute("INSERT INTO chunks (document_id, chunk_index, content, chunking_strategy, page_numbers) VALUES (%s, 0, 'Another note about quantum computing.', 'test', ARRAY[1]) RETURNING id", (doc_a2_id,))
            chunk_a2_id = cur.fetchone()[0]
            
            vec_a2 = self.embed_service.embed_text("Another note about quantum computing.")
            dim = self.embed_service.dimensions
            cur.execute("UPDATE documents SET status = 'READY' WHERE id = %s", (doc_a2_id,))
            cur.execute(f"INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding) VALUES (%s, %s, %s, {dim}, %s::vector({dim}))", 
                        (chunk_a2_id, self.embed_service.model_name, self.embed_service.model_version, str(vec_a2)))

        # Retrieve specifically for doc A1
        results = self.service.search_personal(
            query="quantum computing",
            collection_id=self.col_a_id,
            document_id=self.doc_a1_id,
            top_k=5
        )
        
        returned_doc_ids = [res.document_id for res in results]
        self.assertIn(str(self.doc_a1_id), returned_doc_ids)
        self.assertNotIn(str(doc_a2_id), returned_doc_ids)
        
    def test_empty_or_nonexistent_collection(self):
        """Verify nonexistent collection returns empty results cleanly."""
        results = self.service.search_personal(
            query="quantum computing",
            collection_id="00000000-0000-0000-0000-000000000000",
            top_k=5
        )
        self.assertEqual(len(results), 0)
        
    def test_database_state_unchanged(self):
        """Verify retrieval is entirely read-only."""
        with self.conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM chunks")
            chunks_before = cur.fetchone()[0]
            cur.execute("SELECT count(*) FROM chunk_embeddings")
            embeddings_before = cur.fetchone()[0]
            
        _ = self.service.search_personal(query="test query", collection_id=self.col_a_id)
        
        with self.conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM chunks")
            chunks_after = cur.fetchone()[0]
            cur.execute("SELECT count(*) FROM chunk_embeddings")
            embeddings_after = cur.fetchone()[0]
            
        self.assertEqual(chunks_before, chunks_after)
        self.assertEqual(embeddings_before, embeddings_after)

    def test_scientific_retrieval_regression(self):
        """Verify scientific retrieval remains completely unaffected."""
        results = self.service.search(query="quantum computing", top_k=5)
        
        # Should return scientific paper
        returned_paper_ids = [res.paper_id for res in results]
        self.assertIn(str(self.paper_id), returned_paper_ids)
        
        # The result set should NOT contain any chunk_id from personal docs
        # (Since personal docs have paper_id IS NULL, and the scientific query joins on paper_id inherently or implicitly filters for it...
        # Wait, does the scientific query filter `paper_id IS NOT NULL`?
        # Let's check `VectorRepository.search`.)
        
        # Let's verify no None in paper_ids (which would mean a personal document leaked in)
        self.assertNotIn("None", returned_paper_ids)
        
        returned_chunk_ids = [res.chunk_id for res in results]
        self.assertNotIn(str(self.chunk_a1_0_id), returned_chunk_ids)
        self.assertNotIn(str(self.chunk_b1_0_id), returned_chunk_ids)
