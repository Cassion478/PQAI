import unittest
from unittest.mock import MagicMock
from generation.query_rewriter import QueryRewriter

class TestQueryRewriter(unittest.TestCase):
    def setUp(self):
        self.mock_llm = MagicMock()
        self.rewriter = QueryRewriter(self.mock_llm)

    def test_standalone_query(self): # Test 4
        # Empty history -> returns as is
        result = self.rewriter.rewrite("What is BERT?", [])
        self.assertEqual(result, "What is BERT?")
        self.mock_llm.generate.assert_not_called()

    def test_pronoun_resolution(self): # Test 5
        history = [{"user": "What is the Transformer architecture?", "assistant": "It is an architecture."}]
        self.mock_llm.generate.return_value = "Who proposed the Transformer architecture?"
        
        result = self.rewriter.rewrite("Who proposed it?", history)
        self.assertEqual(result, "Who proposed the Transformer architecture?")
        self.mock_llm.generate.assert_called_once()
        
        # Check that prompt contains history
        call_kwargs = self.mock_llm.generate.call_args[1]
        self.assertIn("What is the Transformer architecture?", call_kwargs["context"])

    def test_contextual_followup(self): # Test 6
        history = [{"user": "What datasets were used in BERT?", "assistant": "BooksCorpus and English Wikipedia."}]
        self.mock_llm.generate.return_value = "How large were the datasets used in BERT?"
        
        result = self.rewriter.rewrite("How large were they?", history)
        self.assertEqual(result, "How large were the datasets used in BERT?")

    def test_ambiguous_safety(self): # Test 7
        # Mock LLM fallback when ambiguous
        history = [{"user": "Hi", "assistant": "Hello."}]
        self.mock_llm.generate.return_value = "What is it?"
        
        result = self.rewriter.rewrite("What is it?", history)
        self.assertEqual(result, "What is it?")

    def test_cleanup_quotes(self):
        history = [{"user": "A", "assistant": "B"}]
        self.mock_llm.generate.return_value = '"Rewritten query"'
        result = self.rewriter.rewrite("query", history)
        self.assertEqual(result, "Rewritten query")
        
        self.mock_llm.generate.return_value = "Standalone Query: Rewritten query 2"
        result2 = self.rewriter.rewrite("query", history)
        self.assertEqual(result2, "Rewritten query 2")

if __name__ == '__main__':
    unittest.main()
