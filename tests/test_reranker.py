import sys
import unittest
from unittest.mock import MagicMock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from retrieval.hybrid_search import HybridResult
from retrieval.reranker import Reranker, RerankResult


def _make_hybrid(chunk_id, similarity=None, fts_rank=None, rrf_score=0.0,
                 vector_rank=None, keyword_rank=None):
    return HybridResult(
        chunk_id=chunk_id, paper_id="p1", content=f"content-{chunk_id}",
        rrf_score=rrf_score, similarity=similarity, fts_rank=fts_rank,
        vector_rank=vector_rank, keyword_rank=keyword_rank
    )


class TestReranker(unittest.TestCase):
    def setUp(self):
        self.mock_cross_encoder = MagicMock()
        self.reranker = Reranker(cross_encoder_service=self.mock_cross_encoder, max_candidates=100)

    def test_empty_candidates(self):
        results = self.reranker.rerank("query", [], top_k=5)
        self.assertEqual(results, [])
        self.mock_cross_encoder.score_pairs.assert_not_called()

    def test_single_candidate(self):
        self.mock_cross_encoder.score_pairs.return_value = [5.5]
        cands = [_make_hybrid("A", similarity=0.9, rrf_score=0.016)]
        
        results = self.reranker.rerank("query", cands, top_k=1)
        
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].chunk_id, "A")
        self.assertEqual(results[0].rerank_score, 5.5)

    def test_metadata_preserved(self):
        self.mock_cross_encoder.score_pairs.return_value = [10.0]
        cands = [_make_hybrid("A", similarity=0.8, fts_rank=0.5, rrf_score=0.016,
                               vector_rank=1, keyword_rank=2)]
                               
        result = self.reranker.rerank("query", cands, top_k=1)[0]
        
        self.assertAlmostEqual(result.similarity, 0.8)
        self.assertAlmostEqual(result.fts_rank, 0.5)
        self.assertAlmostEqual(result.rrf_score, 0.016)
        self.assertEqual(result.vector_rank, 1)
        self.assertEqual(result.keyword_rank, 2)
        self.assertEqual(result.rerank_score, 10.0)

    def test_top_k_truncation(self):
        self.mock_cross_encoder.score_pairs.return_value = [1.0, 2.0, 3.0, 4.0, 5.0]
        cands = [_make_hybrid(f"c{i}") for i in range(5)]
        
        results = self.reranker.rerank("query", cands, top_k=3)
        
        self.assertEqual(len(results), 3)
        # 5.0 was highest, corresponds to c4
        self.assertEqual(results[0].chunk_id, "c4")
        self.assertEqual(results[1].chunk_id, "c3")
        self.assertEqual(results[2].chunk_id, "c2")

    def test_deterministic_tie_breaking(self):
        # Two candidates with identical scores -> chunk_id breaks tie ascending
        self.mock_cross_encoder.score_pairs.return_value = [5.0, 5.0]
        cands = [
            _make_hybrid("z-chunk"),
            _make_hybrid("a-chunk"),
        ]
        
        results = self.reranker.rerank("query", cands, top_k=2)
        
        self.assertEqual(results[0].chunk_id, "a-chunk")
        self.assertEqual(results[1].chunk_id, "z-chunk")

    def test_invalid_top_k(self):
        cands = [_make_hybrid("A")]
        with self.assertRaises(ValueError):
            self.reranker.rerank("query", cands, top_k=0)
        with self.assertRaises(ValueError):
            self.reranker.rerank("query", cands, top_k=101)

    def test_invalid_config(self):
        with self.assertRaises(ValueError):
            Reranker(self.mock_cross_encoder, max_candidates=0)
        with self.assertRaises(ValueError):
            Reranker(self.mock_cross_encoder, max_candidates=501)

    def test_max_candidates_dos_guard(self):
        cands = [_make_hybrid(f"c{i}") for i in range(300)]
        self.mock_cross_encoder.score_pairs.return_value = [1.0] * 50
        
        reranker = Reranker(self.mock_cross_encoder, max_candidates=50)
        
        # Should not raise; silently caps at 50 BEFORE sending to cross-encoder
        results = reranker.rerank("query", cands, top_k=10)
        
        self.assertEqual(len(results), 10)
        # Should only send 50 pairs
        args = self.mock_cross_encoder.score_pairs.call_args[0]
        self.assertEqual(len(args[1]), 50)


if __name__ == "__main__":
    unittest.main()
