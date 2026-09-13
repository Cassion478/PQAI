import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import unittest
from unittest.mock import patch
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

    @patch('generation.llm_service.LLMService.generate')
    def test_evaluator_judge_logic(self, mock_generate):
        evaluator = RAGEvaluator()
        
        # Mock successful JSON from the judge
        mock_generate.return_value = '```json\n{"baseline_llm": {"correctness": 3, "faithfulness": 4, "citation_correctness": 2, "hallucination": false, "abstention_correct": true, "reason": "test"}}\n```'
        
        res1 = evaluator.judge_all_answers("Q", "E", True, "A", "A", "C", "A", "C")
        self.assertEqual(res1["baseline_llm"]["correctness"], 3)
        self.assertEqual(res1["baseline_llm"]["faithfulness"], 4)
        self.assertTrue(res1["baseline_llm"]["abstention_correct"])
        
        # Mock a failed/malformed JSON
        mock_generate.return_value = "This is not json"
        res2 = evaluator.judge_all_answers("Q", "E", True, "A", "A", "C", "A", "C")
        self.assertIn("error", res2)

if __name__ == "__main__":
    unittest.main()
