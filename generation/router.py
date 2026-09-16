"""
Query Router Engine for Phase 15.
Centralized orchestration engine for classifying natural-language research queries
and dispatching them to NL2SQLService, RAGService, or direct unsupported response.
"""

import time
import json
import logging
import re
from enum import Enum
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field

from generation.llm_service import LLMService
from generation.sql_service import NL2SQLService

from utils.telemetry import get_tracer_span
from utils.metrics import pqai_route_decisions_total, OBSERVABILITY_ENABLED

logger = logging.getLogger("generation.router")



class RouteType(str, Enum):
    SQL = "sql"
    RAG = "rag"
    UNSUPPORTED = "unsupported"


class RoutingDecision(BaseModel):
    route: RouteType
    confidence: float = Field(..., ge=0.0, le=1.0)
    reasoning: str
    intent: str
    classification_source: str = Field(..., description="deterministic, llm_fallback, or llm_fallback_error")


class QueryRouter:
    """
    Query classification engine.
    Uses conservative multi-signal deterministic rules first, and falls back to
    structured LLM classification for ambiguous queries.
    """

    def __init__(self, llm_service: LLMService):
        self.llm_service = llm_service

    def classify_deterministic(self, query: str) -> Optional[RoutingDecision]:
        """
        Conservative multi-signal deterministic classifier.
        Returns RoutingDecision if high confidence, or None if ambiguous/uncertain.
        """
        q_clean = query.strip()
        q_lower = q_clean.lower()

        # 1. High-Confidence UNSUPPORTED Signals (Out-of-domain trivia, general non-research topics)
        unsupported_patterns = [
            r"\b(weather|temperature|forecast|rain|sunny|snow)\b",
            r"\b(sports|football|basketball|soccer|baseball|score|match|fifa|world cup)\b",
            r"\b(capital\s+(city\s+)?of|population of|currency of|president of|prime minister of)\b",
            r"\b(tell me a joke|sing a song|write a poem|who won)\b",
            r"\b(recipe|cook|baking|dinner|ingredients)\b",
            r"\bwrite (a )?(python|java|javascript|c\+\+)?\s*(code|script|program)\b",
        ]
        for pattern in unsupported_patterns:
            if re.search(pattern, q_lower):
                if not re.search(r"\b(paper|arxiv|dataset|study|research|model|publication)\b", q_lower):
                    return RoutingDecision(
                        route=RouteType.UNSUPPORTED,
                        confidence=0.95,
                        reasoning="Query matches out-of-domain pattern unrelated to scientific research corpus.",
                        intent="out_of_domain",
                        classification_source="deterministic"
                    )

        # Multi-signal extraction
        has_metadata_entity = bool(re.search(
            r"\b(papers?|authors?|categories|category|chunks?|dataset|corpus|publications?|arxiv|embedding models?)\b",
            q_lower
        ))
        
        has_sql_aggregation = bool(re.search(
            r"\b(how many|count|number of|total|list|show|which authors|top \d+|published|in category|written the most|most papers|exist|find|authored by|20\d{2}|19\d{2})\b",
            q_lower
        ))

        has_semantic_explanation = bool(re.search(
            r"\b(explain|summarize|methodology|architecture|approach|how (do|does|can)|why|compare|findings|contributions?|limitations?|propos(e|es|ing)?|benchmarks?|best way)\b",
            q_lower
        ))

        # Check for mixed-intent queries (e.g., "How many papers use transformers and why?")
        is_mixed_intent = has_sql_aggregation and has_semantic_explanation

        if is_mixed_intent:
            # Explicitly delegate mixed-intent queries to LLM fallback for nuanced reasoning
            return None

        # 2. High-Confidence SQL Signals
        # Requires BOTH structured metadata entities AND aggregation/filter operators
        if has_metadata_entity and has_sql_aggregation and not has_semantic_explanation:
            return RoutingDecision(
                route=RouteType.SQL,
                confidence=0.95,
                reasoning="Query requests structured metadata aggregation, counting, or filtering over database entities.",
                intent="metadata_aggregation",
                classification_source="deterministic"
            )

        # Pure schema questions without explicit "paper" word (e.g. "How many chunks are stored?")
        if re.search(r"\b(how many|count|list|what)\s+(chunks|categories|authors|embedding models)\s+(are|exist|stored)?\b", q_lower):
            return RoutingDecision(
                route=RouteType.SQL,
                confidence=0.95,
                reasoning="Query asks for database entity count or listing.",
                intent="metadata_aggregation",
                classification_source="deterministic"
            )

        # 3. High-Confidence RAG Signals
        # Requires scientific explanation / content synthesis keywords WITHOUT structured SQL aggregation
        if has_semantic_explanation and not has_sql_aggregation:
            return RoutingDecision(
                route=RouteType.RAG,
                confidence=0.95,
                reasoning="Query requests scientific concepts, methodology explanations, paper content synthesis, or technical research practices.",
                intent="semantic_search",
                classification_source="deterministic"
            )

        # Ambiguous / neutral query -> Return None to trigger LLM fallback
        return None

    def classify_llm_fallback(self, query: str) -> RoutingDecision:
        """
        LLM classification fallback for ambiguous queries.
        Returns structured JSON RoutingDecision with strict schema validation and error recovery.
        """
        prompt = (
            "You are a scientific research query classifier for PaperQuery AI (PQAI).\n"
            "Classify the following query into exactly ONE of these three routes:\n\n"
            "1. 'rag': Questions seeking information contained in, derived from, or answerable using scientific paper content. "
            "This includes paper contributions, proposed methods/benchmarks, findings, architectures, training practices, technical LLM/GPU optimization, "
            "and scientific/technical explanations. Do NOT classify a technical/scientific question as 'unsupported' merely because it uses "
            "phrases like 'best way', 'how to', or asks for practical ML/LLM guidance.\n\n"
            "2. 'sql': Questions seeking structured database metadata fields such as counts, dates, author names, category codes, IDs, or explicit table listings.\n\n"
            "3. 'unsupported': Questions genuinely outside computer science and scientific paper research domain (e.g. weather, sports scores, cooking recipes, non-scientific trivia, or personal advice).\n\n"
            "Respond ONLY with a valid JSON object in this exact format:\n"
            "{\n"
            '  "route": "sql" | "rag" | "unsupported",\n'
            '  "confidence": 0.0 to 1.0,\n'
            '  "intent": "short intent description",\n'
            '  "reasoning": "one sentence explanation"\n'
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

            if route_str not in ("sql", "rag", "unsupported"):
                raise ValueError(f"Invalid route returned by LLM: '{route_str}'")

            confidence = float(data.get("confidence", 0.8))
            confidence = max(0.0, min(1.0, confidence))

            intent = str(data.get("intent", "ambiguous_query"))
            reasoning = str(data.get("reasoning", "LLM fallback classification."))

            return RoutingDecision(
                route=RouteType(route_str),
                confidence=confidence,
                reasoning=reasoning,
                intent=intent,
                classification_source="llm_fallback"
            )

        except Exception as e:
            logger.warning(f"LLM router fallback classification failed: {e}. Recovering safely to unsupported.")
            return RoutingDecision(
                route=RouteType.UNSUPPORTED,
                confidence=0.0,
                reasoning=f"LLM classifier failed to produce valid response ({type(e).__name__}). Recovered safely to unsupported route.",
                intent="llm_classification_error",
                classification_source="llm_fallback_error"
            )

    def classify(self, query: str) -> RoutingDecision:
        """
        Public classification method.
        Evaluates conservative deterministic rules first; uses LLM fallback if ambiguous.
        """
        decision = self.classify_deterministic(query)
        if decision is not None:
            return decision

        return self.classify_llm_fallback(query)


class RouterService:
    """
    Router orchestration service.
    Classifies queries and dispatches execution to NL2SQLService, RAGService,
    or returns direct unsupported response.
    """

    def __init__(
        self,
        router: QueryRouter,
        sql_service: NL2SQLService,
        rag_service_factory=None,
        conn_pool=None
    ):
        self.router = router
        self.sql_service = sql_service
        self.rag_service_factory = rag_service_factory
        self.conn_pool = conn_pool

    def execute(
        self,
        query: str,
        session_id: Optional[str] = None,
        top_k: int = 5,
        force_route: Optional[RouteType] = None,
        conn=None
    ) -> Dict[str, Any]:
        """
        Classifies and executes the user query.
        Returns a unified dictionary suitable for RouterResponse.
        """
        start_time = time.time()

        with get_tracer_span("router.execute") as span:
            # 1. Routing Decision
            if force_route is not None:
                decision = RoutingDecision(
                    route=force_route,
                    confidence=1.0,
                    reasoning=f"Route forced explicitly via API parameter to '{force_route.value}'.",
                    intent="forced_route",
                    classification_source="forced"
                )
            else:
                decision = self.router.classify(query)

            if OBSERVABILITY_ENABLED:
                pqai_route_decisions_total.labels(route_type=decision.route.value).inc()
                span.set_attribute("pqai.route.type", decision.route.value)
                span.set_attribute("pqai.route.confidence", decision.confidence)
                span.set_attribute("pqai.route.source", decision.classification_source)

        selected_route = decision.route

        sql_resp = None
        rag_resp = None
        direct_resp = None

        # 2. Downstream Execution
        if selected_route == RouteType.SQL:
            # SQL execution strictly enforces SQLSecurityValidator and read-only transaction semantics
            sql_data = self.sql_service.execute_nl_query(query, conn=conn)
            sql_resp = sql_data

        elif selected_route == RouteType.RAG:
            from api.schemas import AskRequest
            ask_req = AskRequest(query=query, top_k=top_k, session_id=session_id)
            if callable(self.rag_service_factory):
                if conn:
                    rag_inst = self.rag_service_factory(conn)
                else:
                    rag_inst = self.rag_service_factory()
                ask_res = rag_inst.answer(ask_req)
            elif self.rag_service_factory is not None:
                ask_res = self.rag_service_factory.answer(ask_req)
            else:
                raise RuntimeError("RAGService factory not configured in RouterService")
            
            rag_resp = ask_res.model_dump()

        else: # RouteType.UNSUPPORTED
            if decision.classification_source == "llm_fallback_error":
                direct_resp = (
                    "I encountered a temporary issue classifying your request. "
                    "Please rephrase your question or try asking a specific research metadata or scientific concept question."
                )
            else:
                direct_resp = (
                    "I am specialized in analyzing scientific papers, author metadata, publication statistics, "
                    "and research methodologies in the indexed computer science corpus. "
                    "Your query appears to be outside my supported domain."
                )

        elapsed_ms = round((time.time() - start_time) * 1000.0, 2)

        return {
            "query": query,
            "route": selected_route,
            "confidence": decision.confidence,
            "reasoning": decision.reasoning,
            "intent": decision.intent,
            "classification_source": decision.classification_source,
            "sql_response": sql_resp,
            "rag_response": rag_resp,
            "direct_response": direct_resp,
            "execution_time_ms": elapsed_ms
        }
