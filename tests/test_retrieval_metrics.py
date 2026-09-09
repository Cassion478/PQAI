import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from evaluation.metrics import recall_at_k, precision_at_k, reciprocal_rank, mean_reciprocal_rank

class TestRetrievalMetrics(unittest.TestCase):

    def test_example_scenario(self):
        # ground truth = [A, B]
        # ranking = [X, A, Y, B]
        # Recall@4 = 1.0
        # Precision@4 = 0.5
        # RR = 1/2
        gt = ["A", "B"]
        ranking = ["X", "A", "Y", "B"]
        
        self.assertEqual(recall_at_k(ranking, gt, 4), 1.0)
        self.assertEqual(precision_at_k(ranking, gt, 4), 0.5)
        self.assertEqual(reciprocal_rank(ranking, gt), 0.5)

    def test_perfect_retrieval(self):
        gt = ["A", "B"]
        ranking = ["A", "B", "C"]
        
        self.assertEqual(recall_at_k(ranking, gt, 2), 1.0)
        self.assertEqual(precision_at_k(ranking, gt, 2), 1.0)
        self.assertEqual(reciprocal_rank(ranking, gt), 1.0)

    def test_zero_relevant_results(self):
        gt = ["A", "B"]
        ranking = ["X", "Y", "Z"]
        
        self.assertEqual(recall_at_k(ranking, gt, 3), 0.0)
        self.assertEqual(precision_at_k(ranking, gt, 3), 0.0)
        self.assertEqual(reciprocal_rank(ranking, gt), 0.0)

    def test_partial_retrieval(self):
        gt = ["A", "B", "C"]
        ranking = ["X", "A", "Y"]
        
        self.assertEqual(recall_at_k(ranking, gt, 3), 1.0 / 3.0)
        self.assertEqual(precision_at_k(ranking, gt, 3), 1.0 / 3.0)
        self.assertEqual(reciprocal_rank(ranking, gt), 0.5)

    def test_relevant_result_at_rank_k(self):
        gt = ["C"]
        ranking = ["A", "B", "C"]
        
        self.assertEqual(recall_at_k(ranking, gt, 2), 0.0) # not in top 2
        self.assertEqual(recall_at_k(ranking, gt, 3), 1.0) # in top 3
        
        self.assertEqual(precision_at_k(ranking, gt, 2), 0.0)
        self.assertEqual(precision_at_k(ranking, gt, 3), 1.0 / 3.0)
        
        self.assertAlmostEqual(reciprocal_rank(ranking, gt), 1.0 / 3.0)

    def test_k_larger_than_returned(self):
        gt = ["A", "B"]
        ranking = ["A"] # Only 1 result returned
        
        self.assertEqual(recall_at_k(ranking, gt, 5), 0.5)
        self.assertEqual(precision_at_k(ranking, gt, 5), 1.0) # 1 relevant / 1 returned
        self.assertEqual(reciprocal_rank(ranking, gt), 1.0)

    def test_empty_ground_truth(self):
        ranking = ["A", "B"]
        self.assertEqual(recall_at_k(ranking, [], 2), 0.0)
        self.assertEqual(precision_at_k(ranking, [], 2), 0.0)
        self.assertEqual(reciprocal_rank(ranking, []), 0.0)

    def test_empty_ranking(self):
        gt = ["A", "B"]
        self.assertEqual(recall_at_k([], gt, 2), 0.0)
        self.assertEqual(precision_at_k([], gt, 2), 0.0)
        self.assertEqual(reciprocal_rank([], gt), 0.0)
        
    def test_mrr(self):
        rrs = [1.0, 0.5, 0.0]
        self.assertEqual(mean_reciprocal_rank(rrs), 0.5)
        self.assertEqual(mean_reciprocal_rank([]), 0.0)

    def test_invalid_k(self):
        with self.assertRaises(ValueError):
            recall_at_k(["A"], ["A"], 0)
        with self.assertRaises(ValueError):
            precision_at_k(["A"], ["A"], -1)

if __name__ == "__main__":
    unittest.main()
