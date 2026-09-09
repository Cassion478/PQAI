import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db.migrate import get_connection
from evaluation.retrieval_eval import RetrievalEvaluator

class TestRetrievalEvaluation(unittest.TestCase):
    def test_evaluator_runs_cleanly(self):
        evaluator = RetrievalEvaluator()
        
        # Count initial papers to ensure we leave DB clean
        with evaluator.conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM papers")
            initial_count = cur.fetchone()[0]
            
        results = evaluator.run_all()
        
        # Verify result structure
        for strategy in ["Vector", "Keyword", "Hybrid"]:
            self.assertIn(strategy, results)
            metrics = results[strategy]
            for metric in ["Recall@5", "Recall@10", "Precision@5", "Precision@10", "MRR"]:
                self.assertIn(metric, metrics)
                val = metrics[metric]
                self.assertGreaterEqual(val, 0.0)
                self.assertLessEqual(val, 1.0)
                
        # Verify cleanup
        with evaluator.conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM papers")
            final_count = cur.fetchone()[0]
            
        self.assertEqual(initial_count, final_count, "Evaluator did not cleanly remove its synthetic test data")
        evaluator.close()

if __name__ == "__main__":
    unittest.main()
