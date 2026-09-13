import logging
from typing import Optional
from api.schemas import AskRequest, AskResponse
from retrieval.sibling_expansion import SiblingExpansionHybridSearchService
from retrieval.reranker import Reranker
from generation.context_builder import ContextBuilder
from generation.llm_service import LLMService

logger = logging.getLogger("generation.rag")

class RAGService:
    def __init__(
        self,
        sibling_hybrid_service: SiblingExpansionHybridSearchService,
        reranker: Reranker,
        context_builder: ContextBuilder,
        llm_service: LLMService
    ):
        self.sibling_hybrid_service = sibling_hybrid_service
        self.reranker = reranker
        self.context_builder = context_builder
        self.llm_service = llm_service

    def answer(self, request: AskRequest) -> AskResponse:
        # 1. Candidate Retrieval (Overfetch)
        candidate_k = max(request.top_k * 4, 50)

        # We explicitly use the sibling expansion hybrid service for the RAG pipeline
        raw_results = self.sibling_hybrid_service.search(request.query, candidate_k)

        # 2. Rerank
        reranked_results = self.reranker.rerank(request.query, raw_results, request.top_k)

        # 3. Context Construction
        context_text, sources = self.context_builder.build(reranked_results)

        # 4. LLM Generation
        answer_text = self.llm_service.generate(request.query, context_text)

        # 5. Build Response
        return AskResponse(
            query=request.query,
            answer=answer_text,
            sources=sources
        )

    def stream_answer(self, request: AskRequest):
        import json
        try:
            # 1. Candidate Retrieval (Overfetch)
            candidate_k = max(request.top_k * 4, 50)
            raw_results = self.sibling_hybrid_service.search(request.query, candidate_k)

            # 2. Rerank
            reranked_results = self.reranker.rerank(request.query, raw_results, request.top_k)

            # 3. Context Construction
            context_text, sources = self.context_builder.build(reranked_results)

            # 4. Yield Sources Event
            sources_dict = [s.model_dump() for s in sources]
            yield {
                "event": "sources",
                "data": json.dumps(sources_dict)
            }

            # 5. LLM Generation Streaming
            for chunk in self.llm_service.generate_stream(request.query, context_text):
                if chunk:  # Safely ignore empty token chunks
                    # We send raw text chunks as string. We JSON encode them to safely escape newlines.
                    yield {
                        "event": "token",
                        "data": json.dumps(chunk)
                    }

            # 6. Yield Done Event
            yield {
                "event": "done",
                "data": "{}"
            }
        except Exception as e:
            logger.error(f"Streaming error: {e}")
            yield {
                "event": "error",
                "data": json.dumps("An internal error occurred during generation.")
            }
