import re
import json
import logging
from typing import Optional

from generation.llm_service import LLMService
from api.schemas import UnifiedRouteType

logger = logging.getLogger("generation.unified_router")

class UnifiedQueryRouter:
    """
    Classifies a query into SCIENTIFIC, PERSONAL, or MIXED domains.
    """
    def __init__(self, llm_service: LLMService):
        self.llm_service = llm_service

    def classify_deterministic(self, query: str, has_collection: bool) -> Optional[UnifiedRouteType]:
        if not has_collection:
            # If no collection is selected, we cannot search personal data in the F4 MVP.
            return UnifiedRouteType.SCIENTIFIC

        q_lower = query.lower()

        personal_indicators = [
            r"\bmy (paper|document|research|proposal|notes)\b",
            r"\buploaded\b",
            r"\bthis document\b",
            r"\bmy collection\b"
        ]
        
        scientific_indicators = [
            r"\bliterature\b",
            r"\bscientific\b",
            r"\bother papers\b",
            r"\bstate of the art\b",
            r"\bpublished research\b",
            r"\brelated work\b"
        ]
        
        mixed_indicators = [
            r"\bcompare\b",
            r"\bdifference between\b",
            r"\bhow does my\b"
        ]

        has_personal = any(re.search(p, q_lower) for p in personal_indicators)
        has_scientific = any(re.search(p, q_lower) for p in scientific_indicators)
        has_mixed = any(re.search(p, q_lower) for p in mixed_indicators)

        if has_mixed and has_personal:
            return UnifiedRouteType.MIXED
            
        if has_personal and has_scientific:
            return UnifiedRouteType.MIXED

        if has_personal and not has_scientific:
            return UnifiedRouteType.PERSONAL
            
        if has_scientific and not has_personal:
            return UnifiedRouteType.SCIENTIFIC

        return None

    def classify_llm(self, query: str) -> UnifiedRouteType:
        prompt = (
            "Classify the following research query into exactly ONE of these three domains:\n\n"
            "1. 'scientific': The user is asking a general scientific question about papers, concepts, or literature, without referring to their own uploaded personal documents.\n"
            "2. 'personal': The user is asking specifically about the content, methodology, or details of their own uploaded document(s), without asking to compare it to the broader scientific literature.\n"
            "3. 'mixed': The user is asking to compare, contrast, or contextualize their personal uploaded document(s) with the broader scientific literature.\n\n"
            "Respond ONLY with a valid JSON object in this exact format:\n"
            "{\n"
            '  "route": "scientific" | "personal" | "mixed"\n'
            "}\n\n"
            f"Query: {query}"
        )
        try:
            raw_response = self.llm_service.generate(prompt, "", is_judge=True)
            cleaned = raw_response.strip()
            if cleaned.startswith("```"):
                cleaned = re.sub(r"^```(?:json)?\n?", "", cleaned, flags=re.IGNORECASE)
                cleaned = re.sub(r"\n?```$", "", cleaned)
            cleaned = cleaned.strip()

            data = json.loads(cleaned)
            route_str = str(data.get("route", "")).lower().strip()
            if route_str in ("scientific", "personal", "mixed"):
                return UnifiedRouteType(route_str)
        except Exception as e:
            logger.warning(f"LLM unified routing failed: {e}")
            
        # Safe fallback
        return UnifiedRouteType.PERSONAL

    def classify(self, query: str, has_collection: bool) -> UnifiedRouteType:
        if not has_collection:
            return UnifiedRouteType.SCIENTIFIC
            
        decision = self.classify_deterministic(query, has_collection)
        if decision:
            return decision
            
        return self.classify_llm(query)
