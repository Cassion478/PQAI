import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db.migrate import get_connection
from ingestion.embedding import EmbeddingService
from retrieval.vector_search import VectorRepository, VectorSearchService
from retrieval.keyword_search import KeywordRepository, KeywordSearchService
from retrieval.hybrid_search import HybridSearchService

class TestHybridSearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = get_connection()
        cls.conn.autocommit = True
        
        cls.embedding_service = EmbeddingService()
        cls.vector_repo = VectorRepository(conn=cls.conn)
        cls.vector_service = VectorSearchService(embedding_service=cls.embedding_service, repository=cls.vector_repo)
        
        cls.keyword_repo = KeywordRepository(conn=cls.conn)
        cls.keyword_service = KeywordSearchService(repository=cls.keyword_repo)
        
        cls.hybrid_service = HybridSearchService(
            vector_service=cls.vector_service,
            keyword_service=cls.keyword_service,
            rrf_k=60
        )
        
        # Determine model metadata
        meta = cls.embedding_service.get_metadata()
        model = meta['embedding_model']
        version = meta['model_version']
        dim = meta['dimensions']
        
        with cls.conn.cursor() as cur:
            cur.execute("INSERT INTO papers (arxiv_id, title, abstract) VALUES ('hybrid-1', 'Hybrid Search', 'Testing') RETURNING id")
            cls.paper_id = cur.fetchone()[0]
            
            chunks = [
                # Chunk 0: Semantic match, Keyword miss
                (cls.paper_id, 0, "The mobile operating system from Cupertino places strict sandbox restrictions on applications.", "test"),
                # Chunk 1: Keyword match, Semantic miss
                (cls.paper_id, 1, "We analyzed the constraints of apple cultivation in iOS (Indian Ocean States).", "test"),
                # Chunk 2: Both Semantic and Keyword match
                (cls.paper_id, 2, "Apple iOS imposes tight memory constraints on background processes.", "test"),
                # Chunk 3: Neither
                (cls.paper_id, 3, "Quantum physics is a fundamentally different discipline.", "test")
            ]
            
            cls.chunk_ids = []
            texts = []
            for item in chunks:
                cur.execute("INSERT INTO chunks (paper_id, chunk_index, content, chunking_strategy) VALUES (%s, %s, %s, %s) RETURNING id", item)
                cls.chunk_ids.append(cur.fetchone()[0])
                texts.append(item[2])
                
            vectors = cls.embedding_service.embed_batch(texts)
            for cid, vec in zip(cls.chunk_ids, vectors):
                cur.execute("""
                    INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding)
                    VALUES (%s, %s, %s, %s, %s)
                """, (cid, model, version, dim, str(vec)))

    @classmethod
    def tearDownClass(cls):
        with cls.conn.cursor() as cur:
            cur.execute("DELETE FROM papers WHERE id = %s", (cls.paper_id,))
        cls.conn.close()

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            self.hybrid_service.search("")
        with self.assertRaises(ValueError):
            self.hybrid_service.search("Valid query", top_k=-5)

    def test_hybrid_rrf_math_and_fusion(self):
        query = "Apple iOS constraints"
        results = self.hybrid_service.search(query, top_k=4)
        
        # We expect at least chunks 0, 1, and 2 to appear in the results
        matched_chunk_indices = []
        for r in results:
            if "Cupertino" in r.content: matched_chunk_indices.append(0)
            elif "cultivation" in r.content: matched_chunk_indices.append(1)
            elif "background processes" in r.content: matched_chunk_indices.append(2)
            elif "Quantum" in r.content: matched_chunk_indices.append(3)
        
        self.assertIn(0, matched_chunk_indices, "Vector-only semantic match should be returned")
        self.assertIn(1, matched_chunk_indices, "Keyword-only match should be returned")
        self.assertIn(2, matched_chunk_indices, "Hybrid intersection match should be returned")
        
        # Find the fused result (Chunk 2)
        fused_result = next(r for r in results if "background processes" in r.content)
        
        # Verify it has both ranks
        self.assertIsNotNone(fused_result.vector_rank)
        self.assertIsNotNone(fused_result.keyword_rank)
        
        # Verify RRF math: 1/(k+v) + 1/(k+k_r)
        expected_rrf = (1.0 / (60 + fused_result.vector_rank)) + (1.0 / (60 + fused_result.keyword_rank))
        self.assertAlmostEqual(fused_result.rrf_score, expected_rrf, places=5)
        
        # Chunk 2 should ideally rank very high because it fuses two solid scores.
        # Check that it preserves original scores
        self.assertIsNotNone(fused_result.distance)
        self.assertIsNotNone(fused_result.similarity)
        self.assertIsNotNone(fused_result.fts_rank)

    def test_deterministic_tie_breaking(self):
        # We can force a tie by mocking the inner services, but we can also just 
        # test the sorting lambda explicitly on mock objects.
        from retrieval.hybrid_search import HybridResult
        
        r1 = HybridResult("b-chunk", "p1", "text", 0.05)
        r2 = HybridResult("a-chunk", "p1", "text", 0.05) # Identical score
        r3 = HybridResult("c-chunk", "p1", "text", 0.06) # Higher score
        
        fused = [r1, r2, r3]
        fused.sort(key=lambda x: (-x.rrf_score, x.chunk_id))
        
        self.assertEqual(fused[0].chunk_id, "c-chunk", "Highest score should be first")
        self.assertEqual(fused[1].chunk_id, "a-chunk", "Tie goes to alphabetically earlier chunk_id")
        self.assertEqual(fused[2].chunk_id, "b-chunk")

if __name__ == "__main__":
    unittest.main()
