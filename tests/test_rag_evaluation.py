import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import unittest
from evaluation.rag_evaluator import RAGEvaluator

class TestRAGEvaluation(unittest.TestCase):
    def setUp(self):
        self.dataset_path = "evaluation/data/rag_questions.json"

    def test_dataset_loading(self):
        with open(self.dataset_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.assertGreater(len(data), 0, "Dataset should not be empty")

    def test_schema_validation(self):
        with open(self.dataset_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            
        for q in data:
            self.assertIn("id", q)
            self.assertIn("category", q)
            self.assertIn("question", q)
            self.assertIn("expected_answer", q)
            self.assertIn("answerable", q)
            self.assertIsInstance(q["answerable"], bool)

    def test_evaluator_judge_logic(self):
        # Quick unit test on the mock judge logic
        evaluator = RAGEvaluator()
        
        # When mocked, the json parse fails and it returns the default error dictionary
        res1 = evaluator.judge_answer("Q", "I don't have enough information", "", "Expected", False)
        self.assertFalse(res1["abstention_correct"])
        self.assertFalse(res1["hallucination"])
        
        # Answerable, mock response
        res3 = evaluator.judge_answer("Q", "This is a mock response", "Context", "Expected", True)
        self.assertEqual(res3["correctness"], 0)
        self.assertEqual(res3["faithfulness"], 0)

if __name__ == "__main__":
    unittest.main()
