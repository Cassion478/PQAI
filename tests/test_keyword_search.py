import sys
import unittest
import psycopg
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from retrieval.keyword_search import KeywordSearchService, KeywordRepository
from db.migrate import get_connection

class TestKeywordSearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = get_connection()
        cls.conn.autocommit = True
        cls.repository = KeywordRepository(conn=cls.conn)
        cls.search_service = KeywordSearchService(repository=cls.repository)
        
        # Insert Fixture Data
        with cls.conn.cursor() as cur:
            cur.execute("INSERT INTO papers (arxiv_id, title, abstract) VALUES ('kw-paper-1', 'Keyword Testing', 'Testing') RETURNING id")
            cls.paper_id = cur.fetchone()[0]
            
            chunks = [
                (cls.paper_id, 0, "The quick brown fox jumps over the lazy dog.", "test"),
                (cls.paper_id, 1, "PostgreSQL features excellent full-text xyzzsearch capabilities using tsvector and GIN.", "test"),
                (cls.paper_id, 2, "A completely unrelated document discussing culinary techniques for baking bread.", "test"),
                (cls.paper_id, 3, "Another document about xyzzsearching, but focusing on heuristic algorithms.", "test"),
                (cls.paper_id, 4, "UniqueTermXYZ is a highly distinctive token.", "test")
            ]
            
            cls.chunk_ids = []
            for item in chunks:
                # The generated column 'content_tsvector' will automatically be populated
                cur.execute("INSERT INTO chunks (paper_id, chunk_index, content, chunking_strategy) VALUES (%s, %s, %s, %s) RETURNING id", item)
                cls.chunk_ids.append(cur.fetchone()[0])

    @classmethod
    def tearDownClass(cls):
        with cls.conn.cursor() as cur:
            cur.execute("DELETE FROM papers WHERE id = %s", (cls.paper_id,))
        cls.conn.close()

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            self.search_service.search("")
        
        with self.assertRaises(ValueError):
            self.search_service.search("Valid query", top_k=-1)
            
        with self.assertRaises(ValueError):
            self.search_service.search("   ", top_k=10)

    def test_distinctive_term(self):
        results = self.search_service.search("UniqueTermXYZ", top_k=5)
        self.assertEqual(len(results), 1)
        self.assertIn("distinctive token", results[0].content)
        self.assertGreater(results[0].fts_rank, 0.0)

    def test_multiple_terms(self):
        # Should match chunk 1 ("PostgreSQL", "xyzzsearch", "tsvector")
        results = self.search_service.search("PostgreSQL tsvector xyzzsearch", top_k=5)
        self.assertEqual(len(results), 1)
        self.assertIn("GIN", results[0].content)

    def test_ranking_order(self):
        # Both chunks 1 and 3 contain the root of "xyzzsearch", but chunk 1 has it closer/more relevant context to "PostgreSQL"
        # Let's search for "xyzzsearch" - should return both.
        results = self.search_service.search("xyzzsearch", top_k=5)
        self.assertEqual(len(results), 2)
        
        # Test they are correctly ordered by rank descending
        self.assertGreaterEqual(results[0].fts_rank, results[1].fts_rank)

    def test_no_results(self):
        results = self.search_service.search("Quantum Mechanics Superposition", top_k=5)
        self.assertEqual(len(results), 0)
        
    def test_case_and_punctuation_insensitivity(self):
        # websearch_to_tsquery handles case and ignores trailing punctuation natively
        res_upper = self.search_service.search("POSTGRESQL", top_k=5)
        res_punct = self.search_service.search("PostgreSQL!!!", top_k=5)
        
        self.assertEqual(len(res_upper), 1)
        self.assertEqual(len(res_punct), 1)
        self.assertEqual(res_upper[0].chunk_id, res_punct[0].chunk_id)

    def test_gin_explain_compatibility(self):
        # Verify that PostgreSQL recognizes the GIN index for the query.
        with self.conn.cursor() as cur:
            cur.execute("SET enable_seqscan = off;")
            cur.execute("""
                EXPLAIN 
                WITH search_query AS (
                    SELECT websearch_to_tsquery('english'::regconfig, 'PostgreSQL') AS q
                )
                SELECT c.id 
                FROM chunks c, search_query sq
                WHERE c.content_tsvector @@ sq.q
            """)
            plan = "\n".join([row[0] for row in cur.fetchall()])
            cur.execute("SET enable_seqscan = on;")
            
        self.assertIn("Bitmap Index Scan on idx_chunks_content_tsvector", plan, "The full text query is not utilizing the GIN index.")

if __name__ == "__main__":
    unittest.main()
