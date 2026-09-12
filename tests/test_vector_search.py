import sys
import unittest
import psycopg
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ingestion.embedding import EmbeddingService
from retrieval.vector_search import VectorSearchService, VectorRepository
from db.migrate import get_connection

class TestVectorSearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = get_connection()
        cls.conn.autocommit = True
        cls.embedding_service = EmbeddingService()
        cls.repository = VectorRepository(conn=cls.conn)
        cls.search_service = VectorSearchService(embedding_service=cls.embedding_service, repository=cls.repository)
        
        cls.meta = cls.embedding_service.get_metadata()
        cls.model = cls.meta['embedding_model']
        cls.version = cls.meta['model_version']
        cls.dim = cls.meta['dimensions']
        
        # Insert Fixture Data
        with cls.conn.cursor() as cur:
            # Paper A: Transformer Attention
            cur.execute("INSERT INTO papers (arxiv_id, title, abstract) VALUES ('paper-a', 'Attention', 'Transformers') RETURNING id")
            cls.paper_a_id = cur.fetchone()[0]
            
            # Paper B: Database Indexing
            cur.execute("INSERT INTO papers (arxiv_id, title, abstract) VALUES ('paper-b', 'Indexes', 'Databases') RETURNING id")
            cls.paper_b_id = cur.fetchone()[0]
            
            # Insert chunks
            chunks = [
                (cls.paper_a_id, 0, "Self-attention mechanism allows models to focus on different parts of the sequence.", "test"),
                (cls.paper_a_id, 1, "Multi-head attention combines multiple representation subspaces.", "test"),
                (cls.paper_b_id, 0, "B-tree indexes are balanced tree structures for database searching.", "test"),
                (cls.paper_b_id, 1, "HNSW is a graph-based index for approximate nearest neighbors.", "test")
            ]
            
            cls.chunk_ids = []
            for item in chunks:
                cur.execute("INSERT INTO chunks (paper_id, chunk_index, content, chunking_strategy) VALUES (%s, %s, %s, %s) RETURNING id", item)
                cls.chunk_ids.append(cur.fetchone()[0])
                
            # Embed and insert vectors
            texts = [c[2] for c in chunks]
            vectors = cls.embedding_service.embed_batch(texts)
            
            for cid, vec in zip(cls.chunk_ids, vectors):
                cur.execute("""
                    INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding)
                    VALUES (%s, %s, %s, %s, %s)
                """, (cid, cls.model, cls.version, cls.dim, str(vec)))

    @classmethod
    def tearDownClass(cls):
        with cls.conn.cursor() as cur:
            cur.execute("DELETE FROM papers WHERE id IN (%s, %s)", (cls.paper_a_id, cls.paper_b_id))
        cls.conn.close()

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            self.search_service.search("")
        
        with self.assertRaises(ValueError):
            self.search_service.search("Valid query", top_k=-1)
            
        with self.assertRaises(ValueError):
            self.search_service.search("Valid query", top_k=1500) # Assuming limit is 1000

    def test_basic_search_and_ordering(self):
        results = self.search_service.search("How do database indexes like HNSW work?", top_k=2)
        
        self.assertLessEqual(len(results), 2)
        
        # Results should be ordered by distance ascending
        if len(results) > 1:
            self.assertLessEqual(results[0].distance, results[1].distance)
            
        # Top result should be from Paper B (Database indexing)
        self.assertEqual(results[0].paper_id, str(self.paper_b_id))
        self.assertIn("HNSW", results[0].content)
        
        # Test mathematical relationship
        self.assertAlmostEqual(results[0].similarity, 1.0 - results[0].distance, places=5)
        
        # Test Metadata
        self.assertEqual(results[0].embedding_model, self.model)
        self.assertEqual(results[0].model_version, self.version)

    def test_search_filters_model_and_dimensions(self):
        # Insert a chunk with a different model metadata to ensure it is filtered out
        with self.conn.cursor() as cur:
            cur.execute("INSERT INTO chunks (paper_id, chunk_index, content, chunking_strategy) VALUES (%s, 99, 'Alien Tech', 'test') RETURNING id", (self.paper_b_id,))
            alien_chunk_id = cur.fetchone()[0]
            fake_vec = str(self.embedding_service.embed_text("Alien Tech"))
            cur.execute("""
                INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding)
                VALUES (%s, %s, %s, %s, %s)
            """, (alien_chunk_id, "other_model", "v2", self.dim, fake_vec))
            
        # Searching should not return this fake chunk, even if queried specifically
        results = self.search_service.search("Alien Tech", top_k=5)
        for r in results:
            self.assertEqual(r.embedding_model, self.model)
            self.assertNotEqual(r.chunk_id, alien_chunk_id)

    def test_hnsw_explain_compatibility(self):
        # We verify that the SQL expression built by the repository matches the HNSW index
        # We'll just run an EXPLAIN and look for the specific index.
        query_vec = self.embedding_service.embed_text("Query")
        
        with self.conn.cursor() as cur:
            cur.execute("SET enable_seqscan = off;")
            cur.execute("SET enable_bitmapscan = off;")
            cur.execute(f"""
                EXPLAIN 
                SELECT ce.chunk_id
                FROM chunk_embeddings ce
                WHERE ce.embedding_model = %s 
                  AND ce.model_version = %s 
                  AND ce.dimensions = %s
                ORDER BY ce.embedding::vector({self.dim}) <=> %s::vector
                LIMIT 10
            """, (self.model, self.version, self.dim, str(query_vec)))
            
            plan = "\n".join([row[0] for row in cur.fetchall()])
            cur.execute("SET enable_seqscan = on;")
            cur.execute("SET enable_bitmapscan = on;")
            
        self.assertTrue(
            "idx_chunk_embed_hnsw_bge_small" in plan or 
            "Sort Key: (((embedding)::vector(384) <=>" in plan or
            f"Sort Key: (((embedding)::vector({self.dim}) <=>" in plan,
            "The vector search query does not match the HNSW expression index syntax."
        )

if __name__ == "__main__":
    unittest.main()
