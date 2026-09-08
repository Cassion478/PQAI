import sys
import psycopg
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ingestion.embedding import EmbeddingService
from db.migrate import get_connection

class TestEmbeddings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.service = EmbeddingService()
        cls.conn = get_connection()
        cls.conn.autocommit = True
        
        # Setup temporary test data
        with cls.conn.cursor() as cur:
            cur.execute("INSERT INTO papers (arxiv_id, title, abstract) VALUES ('test-embed-1', 'Test', 'Test') RETURNING id")
            cls.paper_id = cur.fetchone()[0]
            cur.execute("INSERT INTO chunks (paper_id, chunk_index, content, chunking_strategy) VALUES (%s, 0, 'Apple', 'test') RETURNING id", (cls.paper_id,))
            cls.chunk1_id = cur.fetchone()[0]
            cur.execute("INSERT INTO chunks (paper_id, chunk_index, content, chunking_strategy) VALUES (%s, 1, 'Banana', 'test') RETURNING id", (cls.paper_id,))
            cls.chunk2_id = cur.fetchone()[0]
            cur.execute("INSERT INTO chunks (paper_id, chunk_index, content, chunking_strategy) VALUES (%s, 2, 'Car', 'test') RETURNING id", (cls.paper_id,))
            cls.chunk3_id = cur.fetchone()[0]

    @classmethod
    def tearDownClass(cls):
        with cls.conn.cursor() as cur:
            cur.execute("DELETE FROM papers WHERE id = %s", (cls.paper_id,))
        cls.conn.close()

    def test_embedding_generation_and_dimensions(self):
        metadata = self.service.get_metadata()
        self.assertEqual(metadata["dimensions"], 384) # BGE-small is 384
        
        vec = self.service.embed_text("Test string")
        self.assertEqual(len(vec), 384)
        
        with self.assertRaises(ValueError):
            self.service.embed_text("")

    def test_database_insertion_and_retrieval(self):
        vec1 = self.service.embed_text("Apple")
        vec2 = self.service.embed_text("Banana")
        vec3 = self.service.embed_text("Car")
        
        metadata = self.service.get_metadata()
        
        with self.conn.cursor() as cur:
            # Insert vectors
            cur.execute("""
                INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding)
                VALUES (%s, %s, %s, %s, %s)
            """, (self.chunk1_id, metadata['embedding_model'], metadata['model_version'], metadata['dimensions'], str(vec1)))
            
            cur.execute("""
                INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding)
                VALUES (%s, %s, %s, %s, %s)
            """, (self.chunk2_id, metadata['embedding_model'], metadata['model_version'], metadata['dimensions'], str(vec2)))
            
            cur.execute("""
                INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding)
                VALUES (%s, %s, %s, %s, %s)
            """, (self.chunk3_id, metadata['embedding_model'], metadata['model_version'], metadata['dimensions'], str(vec3)))

            # Query vector for 'Fruit'
            query_vec = self.service.embed_text("Fruit")
            
            # Perform nearest neighbor search using Cosine Distance (<=>)
            cur.execute("""
                SELECT c.content 
                FROM chunk_embeddings ce
                JOIN chunks c ON ce.chunk_id = c.id
                WHERE ce.embedding_model = %s
                ORDER BY ce.embedding <=> %s::vector
                LIMIT 2
            """, (metadata['embedding_model'], str(query_vec)))
            
            results = [row[0] for row in cur.fetchall()]
            
            # We expect Apple and Banana to be closer to 'Fruit' than 'Car'
            self.assertIn("Apple", results)
            self.assertIn("Banana", results)
            self.assertNotIn("Car", results)

if __name__ == "__main__":
    unittest.main()
