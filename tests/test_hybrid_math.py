import sys
import unittest
from unittest.mock import MagicMock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from retrieval.vector_search import RetrievalResult
from retrieval.keyword_search import KeywordResult
from retrieval.hybrid_search import HybridSearchService

class TestHybridMath(unittest.TestCase):
    def test_pure_rrf_mathematics(self):
        """
        Tests RRF math and deduplication purely in memory without relying on 
        the database, network, or actual embedding model.
        """
        mock_vector_svc = MagicMock()
        mock_keyword_svc = MagicMock()
        
        # Setup pure deterministic inputs
        # Vector results: chunk-A (rank 1), chunk-B (rank 2)
        mock_vector_svc.search.return_value = [
            RetrievalResult("chunk-A", "p1", "content A", distance=0.1, similarity=0.9, embedding_model="m", model_version="1"),
            RetrievalResult("chunk-B", "p2", "content B", distance=0.2, similarity=0.8, embedding_model="m", model_version="1")
        ]
        
        # Keyword results: chunk-C (rank 1), chunk-A (rank 2)
        mock_keyword_svc.search.return_value = [
            KeywordResult("chunk-C", "p3", "content C", fts_rank=0.99),
            KeywordResult("chunk-A", "p1", "content A", fts_rank=0.50)
        ]
        
        hybrid_svc = HybridSearchService(
            vector_service=mock_vector_svc, 
            keyword_service=mock_keyword_svc,
            rrf_k=60
        )
        
        results = hybrid_svc.search("dummy query", top_k=3)
        
        # We expect 3 unique chunks: chunk-A, chunk-B, chunk-C
        self.assertEqual(len(results), 3)
        
        # chunk-A is in both (Vector Rank 1, Keyword Rank 2)
        # Score = 1/(60+1) + 1/(60+2) = 1/61 + 1/62
        expected_a_score = (1.0 / 61.0) + (1.0 / 62.0)
        
        # chunk-B is Vector only (Rank 2)
        # Score = 1/(60+2) = 1/62
        expected_b_score = 1.0 / 62.0
        
        # chunk-C is Keyword only (Rank 1)
        # Score = 1/(60+1) = 1/61
        expected_c_score = 1.0 / 61.0
        
        # Locate results
        res_a = next(r for r in results if r.chunk_id == "chunk-A")
        res_b = next(r for r in results if r.chunk_id == "chunk-B")
        res_c = next(r for r in results if r.chunk_id == "chunk-C")
        
        self.assertAlmostEqual(res_a.rrf_score, expected_a_score, places=6)
        self.assertAlmostEqual(res_b.rrf_score, expected_b_score, places=6)
        self.assertAlmostEqual(res_c.rrf_score, expected_c_score, places=6)
        
        # Since A > C > B, verify sorted order
        self.assertEqual(results[0].chunk_id, "chunk-A")
        self.assertEqual(results[1].chunk_id, "chunk-C")
        self.assertEqual(results[2].chunk_id, "chunk-B")

if __name__ == "__main__":
    unittest.main()
