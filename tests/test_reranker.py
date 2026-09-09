import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from retrieval.hybrid_search import HybridResult
from retrieval.reranker import Reranker, RerankResult, _min_max_normalise


class TestMinMaxNormalise(unittest.TestCase):
    def test_normal_case(self):
        result = _min_max_normalise([0.0, 0.5, 1.0])
        self.assertAlmostEqual(result[0], 0.0)
        self.assertAlmostEqual(result[1], 0.5)
        self.assertAlmostEqual(result[2], 1.0)

    def test_all_same_value(self):
        # Range == 0: every present value maps to 1.0
        result = _min_max_normalise([0.5, 0.5, 0.5])
        self.assertEqual(result, [1.0, 1.0, 1.0])

    def test_with_none_values(self):
        result = _min_max_normalise([None, 0.0, 1.0])
        self.assertAlmostEqual(result[0], 0.0)   # None → 0
        self.assertAlmostEqual(result[1], 0.0)
        self.assertAlmostEqual(result[2], 1.0)

    def test_all_none(self):
        result = _min_max_normalise([None, None])
        self.assertEqual(result, [0.0, 0.0])

    def test_empty(self):
        self.assertEqual(_min_max_normalise([]), [])


def _make_hybrid(chunk_id, similarity=None, fts_rank=None, rrf_score=0.0,
                 vector_rank=None, keyword_rank=None):
    return HybridResult(
        chunk_id=chunk_id, paper_id="p1", content=f"content-{chunk_id}",
        rrf_score=rrf_score, similarity=similarity, fts_rank=fts_rank,
        vector_rank=vector_rank, keyword_rank=keyword_rank
    )


class TestReranker(unittest.TestCase):
    def setUp(self):
        self.reranker = Reranker(alpha=0.5, beta=0.2, gamma=0.3)

    def test_empty_candidates(self):
        results = self.reranker.rerank([], top_k=5)
        self.assertEqual(results, [])

    def test_single_candidate(self):
        cands = [_make_hybrid("A", similarity=0.9, rrf_score=0.016)]
        results = self.reranker.rerank(cands, top_k=1)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].chunk_id, "A")

    def test_metadata_preserved(self):
        cands = [_make_hybrid("A", similarity=0.8, fts_rank=0.5, rrf_score=0.016,
                               vector_rank=1, keyword_rank=2)]
        result = self.reranker.rerank(cands, top_k=1)[0]
        self.assertAlmostEqual(result.similarity, 0.8)
        self.assertAlmostEqual(result.fts_rank, 0.5)
        self.assertAlmostEqual(result.rrf_score, 0.016)
        self.assertEqual(result.vector_rank, 1)
        self.assertEqual(result.keyword_rank, 2)

    def test_top_k_truncation(self):
        cands = [_make_hybrid(f"c{i}", similarity=float(i)/10, rrf_score=0.01) for i in range(5)]
        results = self.reranker.rerank(cands, top_k=3)
        self.assertEqual(len(results), 3)

    def test_deterministic_tie_breaking(self):
        # Two candidates with identical signals → chunk_id breaks tie
        cands = [
            _make_hybrid("z-chunk", similarity=0.5, rrf_score=0.01),
            _make_hybrid("a-chunk", similarity=0.5, rrf_score=0.01),
        ]
        results = self.reranker.rerank(cands, top_k=2)
        self.assertEqual(results[0].chunk_id, "a-chunk")
        self.assertEqual(results[1].chunk_id, "z-chunk")

    def test_mathematically_expected_ranking(self):
        """
        Vector-strong chunk should outscore keyword-strong chunk when alpha > beta.
        alpha=0.5, beta=0.2, gamma=0.3
        After normalisation of a 2-element pool the values are 0.0 and 1.0.
        Chunk A: norm_sim=1.0, norm_fts=0.0, norm_rrf=1.0 → 0.5+0+0.3 = 0.8
        Chunk B: norm_sim=0.0, norm_fts=1.0, norm_rrf=0.0 → 0+0.2+0  = 0.2
        """
        cands = [
            _make_hybrid("B", similarity=0.1, fts_rank=0.9, rrf_score=0.010),
            _make_hybrid("A", similarity=0.9, fts_rank=0.1, rrf_score=0.016),
        ]
        results = self.reranker.rerank(cands, top_k=2)
        self.assertEqual(results[0].chunk_id, "A")
        self.assertEqual(results[1].chunk_id, "B")
        self.assertAlmostEqual(results[0].rerank_score, 0.8, places=5)
        self.assertAlmostEqual(results[1].rerank_score, 0.2, places=5)

    def test_vector_only_candidate_no_fts(self):
        cands = [
            _make_hybrid("vec", similarity=0.9, fts_rank=None, rrf_score=0.016),
            _make_hybrid("kw",  similarity=None, fts_rank=0.6, rrf_score=0.010),
        ]
        results = self.reranker.rerank(cands, top_k=2)
        # Both must return without errors, and have valid rerank_scores
        self.assertEqual(len(results), 2)
        for r in results:
            self.assertIsInstance(r.rerank_score, float)

    def test_invalid_top_k(self):
        cands = [_make_hybrid("A", similarity=0.5, rrf_score=0.01)]
        with self.assertRaises(ValueError):
            self.reranker.rerank(cands, top_k=0)
        with self.assertRaises(ValueError):
            self.reranker.rerank(cands, top_k=101)

    def test_invalid_config(self):
        with self.assertRaises(ValueError):
            Reranker(alpha=1.5)
        with self.assertRaises(ValueError):
            Reranker(max_candidates=0)
        with self.assertRaises(ValueError):
            Reranker(max_candidates=501)

    def test_max_candidates_dos_guard(self):
        cands = [_make_hybrid(f"c{i}", similarity=float(i)/300, rrf_score=0.01)
                 for i in range(300)]
        reranker = Reranker(max_candidates=50)
        # Should not raise; silently caps at 50
        results = reranker.rerank(cands, top_k=10)
        self.assertEqual(len(results), 10)


if __name__ == "__main__":
    unittest.main()
