import unittest
import json
from evaluation.e8_evaluator import E8Evaluator, EvaluationResult

class TestE8Evaluation(unittest.TestCase):
    def setUp(self):
        self.evaluator = E8Evaluator()

    def test_benchmark_schema(self):
        """1. Verify benchmark schema structure."""
        res = EvaluationResult(category="TEST", cases=5, passed=5, failed=0, failures=[], metrics={})
        self.assertEqual(res.category, "TEST")
        self.assertEqual(res.cases, 5)

    def test_evaluator_determinism(self):
        """2. Verify evaluator determinism."""
        res1 = self.evaluator.evaluate_ingestion()
        res2 = self.evaluator.evaluate_ingestion()
        self.assertEqual(res1.model_dump(), res2.model_dump())

    def test_retrieval_metric_calculations(self):
        """3. Verify retrieval metric calculations."""
        # MRR calculation test
        from evaluation.e8_evaluator import calculate_mrr
        self.assertEqual(calculate_mrr([1, 0, 0]), 1.0)
        self.assertEqual(calculate_mrr([0, 1, 0]), 0.5)
        self.assertEqual(calculate_mrr([0, 0, 0]), 0.0)

    def test_no_aggregate_accuracy_calculation(self):
        """7. Verify no aggregate accuracy calculation exists."""
        report = self.evaluator.generate_report()
        # Verify the report object does not have any 'overall_accuracy' or similar fields
        report_dict = report.model_dump()
        self.assertNotIn("overall_accuracy", report_dict)
        self.assertNotIn("accuracy", report_dict)
        self.assertIn("ingestion", report_dict)

    def test_result_serialization(self):
        """8. Verify result serialization."""
        report = self.evaluator.generate_report()
        json_str = report.model_dump_json()
        self.assertTrue(json_str.startswith("{"))
        
    def test_failure_classification(self):
        """9. Verify failure classification."""
        self.evaluator.record_failure("INGESTION", "INGESTION_FAILURE", "Missing pages")
        self.assertEqual(len(self.evaluator.failures), 1)
        self.assertEqual(self.evaluator.failures[0]["type"], "INGESTION_FAILURE")

    def test_privacy_checks(self):
        """10. Verify privacy checks where practical."""
        # Check that the evaluator strips sensitive data
        safe_log = self.evaluator.sanitize_log("User document contains secret password: 123")
        self.assertNotIn("secret password: 123", safe_log)

if __name__ == '__main__':
    unittest.main()
