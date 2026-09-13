import logging
from typing import Optional
from api.schemas import AskRequest, AskResponse
from retrieval.sibling_expansion import SiblingExpansionHybridSearchService
from retrieval.reranker import Reranker
from generation.context_builder import ContextBuilder
from generation.llm_service import LLMService
from generation.memory import ConversationMemory
from generation.query_rewriter import QueryRewriter
from retrieval.cache import RetrievalCache

logger = logging.getLogger("generation.rag")

import json
import re

class CitationValidator:
    @staticmethod
    def filter_invalid_citations(text: str, max_source_id: int) -> str:
        def repl(match):
            val = int(match.group(1))
            if 1 <= val <= max_source_id:
                return match.group(0)
            return ""
        return re.sub(r'\[(\d+)\]', repl, text)

    @staticmethod
    def stream_filter(chunk_stream, max_source_id: int):
        buffer = ""
        for chunk in chunk_stream:
            if not chunk:
                continue
            buffer += chunk

            # If buffer might be forming a citation (e.g. ends with `[12`), hold it
            if re.search(r'\[\d*$', buffer):
                continue

            # Replace complete citations in the buffer
            buffer = CitationValidator.filter_invalid_citations(buffer, max_source_id)

            # Yield safe part
            match = re.search(r'\[\d*$', buffer)
            if match:
                safe_part = buffer[:match.start()]
                buffer = buffer[match.start():]
                if safe_part:
                    yield safe_part
            else:
                if buffer:
                    yield buffer
                buffer = ""

        if buffer:
            buffer = CitationValidator.filter_invalid_citations(buffer, max_source_id)
            if buffer:
                yield buffer

class RAGService:
    def __init__(
        self,
        sibling_hybrid_service: SiblingExpansionHybridSearchService,
        reranker: Reranker,
        context_builder: ContextBuilder,
        llm_service: LLMService,
        memory: ConversationMemory,
        query_rewriter: QueryRewriter,
        retrieval_cache: RetrievalCache
    ):
        self.sibling_hybrid_service = sibling_hybrid_service
        self.reranker = reranker
        self.context_builder = context_builder
        self.llm_service = llm_service
        self.memory = memory
        self.query_rewriter = query_rewriter
        self.retrieval_cache = retrieval_cache

    def answer(self, request: AskRequest, span=None) -> AskResponse:
        # M7: Query Rewriting for Multi-turn
        search_query = request.query
        if getattr(request, "session_id", None):
            history = self.memory.get_history(request.session_id)
            search_query = self.query_rewriter.rewrite(request.query, history)

        # M9: Retrieval Cache
        candidate_k = max(request.top_k * 4, 50)
        norm_query = self.retrieval_cache.normalize_query(search_query)
        cache_key = self.retrieval_cache.generate_key(norm_query, request.top_k, candidate_k)

        if span:
            span.start_retrieval()
        reranked_results = self.retrieval_cache.get(cache_key)
        if reranked_results is not None:
            if span:
                span.end_retrieval()
                span.cache_hit = True
        else:
            # 1. Candidate Retrieval (Overfetch)
            # We explicitly use the sibling expansion hybrid service for the RAG pipeline
            raw_results = self.sibling_hybrid_service.search(search_query, candidate_k)
            if span:
                span.end_retrieval()

            # 2. Rerank
            if span:
                span.start_reranking()
            reranked_results = self.reranker.rerank(search_query, raw_results, request.top_k)
            if span:
                span.end_reranking()

            # Save to cache
            self.retrieval_cache.set(cache_key, reranked_results)

        # 3. Context Construction
        if span:
            span.start_context()
        context_text, sources = self.context_builder.build(reranked_results)
        if span:
            span.end_context()
            span.source_count = len(sources)
        max_source_id = len(sources)

        # 4. LLM Generation
        if span:
            span.start_llm()
            span.provider = getattr(self.llm_service, "provider", "unknown")
            span.model = getattr(self.llm_service, "model_name", "unknown")
        answer_text = self.llm_service.generate(request.query, context_text)
        if span:
            span.end_llm()

        # 4b. Citation Validation
        answer_text = CitationValidator.filter_invalid_citations(answer_text, max_source_id)

        # M7: Save to memory
        if getattr(request, "session_id", None):
            self.memory.add_turn(request.session_id, request.query, answer_text)

        # 5. Build Response
        return AskResponse(
            query=request.query,
            answer=answer_text,
            sources=sources
        )

    def stream_answer(self, request: AskRequest, span=None):
        try:
            # M7: Query Rewriting for Multi-turn
            search_query = request.query
            if getattr(request, "session_id", None):
                history = self.memory.get_history(request.session_id)
                search_query = self.query_rewriter.rewrite(request.query, history)

            # M9: Retrieval Cache
            candidate_k = max(request.top_k * 4, 50)
            norm_query = self.retrieval_cache.normalize_query(search_query)
            cache_key = self.retrieval_cache.generate_key(norm_query, request.top_k, candidate_k)

            if span:
                span.start_retrieval()
            reranked_results = self.retrieval_cache.get(cache_key)
            if reranked_results is not None:
                if span:
                    span.end_retrieval()
                    span.cache_hit = True
            else:
                # 1. Candidate Retrieval (Overfetch)
                raw_results = self.sibling_hybrid_service.search(search_query, candidate_k)
                if span:
                    span.end_retrieval()

                # 2. Rerank
                if span:
                    span.start_reranking()
                reranked_results = self.reranker.rerank(search_query, raw_results, request.top_k)
                if span:
                    span.end_reranking()

                # Save to cache
                self.retrieval_cache.set(cache_key, reranked_results)

            # 3. Context Construction
            if span:
                span.start_context()
            context_text, sources = self.context_builder.build(reranked_results)
            if span:
                span.end_context()
                span.source_count = len(sources)
            max_source_id = len(sources)

            # 4. Yield Sources Event
            sources_dict = [s.model_dump() for s in sources]
            yield {
                "event": "sources",
                "data": json.dumps(sources_dict)
            }

            # 5. LLM Generation Streaming with Validation
            if span:
                span.start_llm()
                span.provider = getattr(self.llm_service, "provider", "unknown")
                span.model = getattr(self.llm_service, "model_name", "unknown")
            full_answer = ""
            raw_stream = self.llm_service.generate_stream(request.query, context_text)
            for chunk in CitationValidator.stream_filter(raw_stream, max_source_id):
                full_answer += chunk
                yield {
                    "event": "token",
                    "data": json.dumps(chunk)
                }
            if span:
                span.end_llm()

            # M7: Save to memory
            if getattr(request, "session_id", None):
                self.memory.add_turn(request.session_id, request.query, full_answer)

            # 6. Yield Done Event
            yield {
                "event": "done",
                "data": "{}"
            }
        except Exception as e:
            logger.error(f"Streaming error: {e}")
            if span:
                span.mark_failure("generation_error")
            yield {
                "event": "error",
                "data": json.dumps("An internal error occurred during generation.")
            }
