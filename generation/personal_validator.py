import re
import logging
from typing import List, Optional

from api.schemas import PersonalSourceItem, PersonalValidationResult, ValidationStatus
from generation.llm_service import LLMService

logger = logging.getLogger("generation.personal_validator")

class PersonalAnswerValidator:
    def __init__(self, llm_service: LLMService):
        self.llm_service = llm_service

    def validate(
        self,
        answer: str,
        context_text: str,
        sources: List[PersonalSourceItem],
        span=None
    ) -> PersonalValidationResult:
        """
        Validates if the generated answer is supported by the retrieved context.
        Preserves deterministic citation checking before utilizing LLM semantics.
        """
        if span:
            span.set_attribute("pqai.validation.input_sources", len(sources))

        # 1. Deterministic Rule: Empty Context / No Evidence
        if not sources or not context_text or context_text == "No personal document context available.":
            return PersonalValidationResult(
                status=ValidationStatus.INSUFFICIENT_EVIDENCE,
                details="No evidence was retrieved to support the answer."
            )

        # 2. Deterministic Rule: Empty Answer
        if not answer.strip():
            return PersonalValidationResult(
                status=ValidationStatus.INSUFFICIENT_EVIDENCE,
                details="The generated answer is empty."
            )

        # 3. Deterministic Citation Check
        # Extract citations like [1], [2], [999]
        citations = set(re.findall(r"\[(\d+)\]", answer))
        valid_source_ids = {str(i + 1) for i in range(len(sources))}
        
        invalid_citations = citations - valid_source_ids
        if invalid_citations:
            return PersonalValidationResult(
                status=ValidationStatus.INVALID_CITATION,
                details=f"Answer contains fabricated or invalid citations: {', '.join(invalid_citations)}"
            )

        # 4. Semantic Validation via LLM
        try:
            # We pass `answer` as `query` and `context_text` as `context`
            validation_response = self.llm_service.generate(
                query=answer,
                context=context_text,
                is_judge=False,
                prompt_type="personal_validator"
            ).strip().upper()

            # Parse LLM response (look for the first keyword)
            # Check longer strings first so "SUPPORTED" doesn't match inside "UNSUPPORTED"
            for status in [ValidationStatus.UNSUPPORTED, ValidationStatus.INSUFFICIENT_EVIDENCE, ValidationStatus.SUPPORTED]:
                if validation_response.startswith(status.value) or status.value in validation_response:
                    return PersonalValidationResult(status=status)

            # Fallback if LLM returns unexpected output
            logger.warning(f"Validator LLM returned unrecognized status: {validation_response}")
            return PersonalValidationResult(
                status=ValidationStatus.VALIDATION_UNAVAILABLE,
                details="Semantic validation failed to return a recognized status."
            )

        except Exception as e:
            logger.error(f"Semantic validation failed: {str(e)}")
            return PersonalValidationResult(
                status=ValidationStatus.VALIDATION_UNAVAILABLE,
                details=f"Semantic validation encountered an error: {str(e)}"
            )
