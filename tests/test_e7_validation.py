import unittest
from unittest.mock import MagicMock

from api.schemas import PersonalSourceItem, ValidationStatus
from generation.personal_validator import PersonalAnswerValidator
from generation.llm_service import LLMService

class MockValidatorLLM(LLMService):
    def __init__(self, expected_response="SUPPORTED"):
        self.provider = "mock"
        self.model_name = "mock-validator"
        self.client = "mock"
        self.expected_response = expected_response
        self.last_query = None
        self.last_context = None

    def generate(self, query: str, context: str, is_judge: bool = False, prompt_type: str = "scientific", span=None) -> str:
        self.last_query = query
        self.last_context = context
        return self.expected_response

class TestE7PersonalValidation(unittest.TestCase):
    def setUp(self):
        self.llm = MockValidatorLLM()
        self.validator = PersonalAnswerValidator(self.llm)
        self.sources = [
            PersonalSourceItem(
                document_id="doc1",
                filename="file1.pdf",
                page_numbers=[1],
                chunk_id="chunk1",
                chunk_index=0
            ),
            PersonalSourceItem(
                document_id="doc2",
                filename="file2.pdf",
                page_numbers=[4],
                chunk_id="chunk2",
                chunk_index=0
            )
        ]
        self.context_text = "--- Source [1] ---\nContent 1\n--- Source [2] ---\nContent 2"

    def test_empty_answer(self):
        """1. Answer is empty."""
        res = self.validator.validate("   ", self.context_text, self.sources)
        self.assertEqual(res.status, ValidationStatus.INSUFFICIENT_EVIDENCE)

    def test_empty_evidence(self):
        """2. Evidence is empty."""
        res = self.validator.validate("Valid answer", "", [])
        self.assertEqual(res.status, ValidationStatus.INSUFFICIENT_EVIDENCE)
        
        # Or placeholder context
        res2 = self.validator.validate("Valid answer", "No personal document context available.", [])
        self.assertEqual(res2.status, ValidationStatus.INSUFFICIENT_EVIDENCE)

    def test_invalid_citations(self):
        """3. Invalid source citation."""
        answer = "This is a fact [1] and [99] and [2]."
        res = self.validator.validate(answer, self.context_text, self.sources)
        self.assertEqual(res.status, ValidationStatus.INVALID_CITATION)
        self.assertIn("99", res.details)
        
    def test_supported_answer(self):
        """4. Supported answer."""
        self.llm.expected_response = "SUPPORTED. The text matches."
        answer = "This is a fact [1]."
        res = self.validator.validate(answer, self.context_text, self.sources)
        self.assertEqual(res.status, ValidationStatus.SUPPORTED)

    def test_unsupported_answer(self):
        """5. Unsupported answer."""
        self.llm.expected_response = "UNSUPPORTED because it invents facts."
        answer = "This is a fact [2]."
        res = self.validator.validate(answer, self.context_text, self.sources)
        self.assertEqual(res.status, ValidationStatus.UNSUPPORTED)

    def test_insufficient_evidence_llm(self):
        """6. Insufficient evidence determined by LLM."""
        self.llm.expected_response = "INSUFFICIENT_EVIDENCE to verify the claims."
        answer = "This is a fact [1]."
        res = self.validator.validate(answer, self.context_text, self.sources)
        self.assertEqual(res.status, ValidationStatus.INSUFFICIENT_EVIDENCE)

    def test_llm_failure_handled(self):
        """7. Validator failure/error handling."""
        self.llm.expected_response = "I am a helpful assistant and I like pizza."
        answer = "This is a fact [1]."
        res = self.validator.validate(answer, self.context_text, self.sources)
        self.assertEqual(res.status, ValidationStatus.VALIDATION_UNAVAILABLE)

        # Explicit exception
        def failing_gen(*args, **kwargs):
            raise ValueError("API Offline")
        self.llm.generate = failing_gen
        res_error = self.validator.validate(answer, self.context_text, self.sources)
        self.assertEqual(res_error.status, ValidationStatus.VALIDATION_UNAVAILABLE)
        self.assertIn("API Offline", res_error.details)

if __name__ == '__main__':
    unittest.main()
