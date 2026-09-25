import logging
import tiktoken
from typing import List, Tuple, Optional
from pydantic import BaseModel, Field

from api.schemas import PersonalAskRequest, PersonalAskResponse, PersonalSourceItem
from retrieval.vector_search import VectorSearchService, PersonalRetrievalResult
from generation.llm_service import LLMService

logger = logging.getLogger("generation.personal_rag")

class PersonalContextBuilder:
    def __init__(self):
        self.encoding = tiktoken.get_encoding("cl100k_base")

    def build(self, results: List[PersonalRetrievalResult], token_budget: int = 15000) -> Tuple[str, List[PersonalSourceItem]]:
        """
        Takes retrieved personal document chunks, prevents duplicates,
        and builds the string context to pass to the LLM using exact token counting.
        Does not query the database, as metadata is already loaded.
        """
        from utils.telemetry import get_tracer_span

        with get_tracer_span("personal_context_builder.build") as span:
            span.set_attribute("pqai.personal_context.input_chunks", len(results))

            if not results:
                span.set_attribute("pqai.personal_context.output_chunks", 0)
                span.set_attribute("pqai.personal_context.tokens", 0)
                return "No personal document context available.", []

            # Dedup by chunk_id just in case
            seen_chunks = set()
            unique_results = []
            for r in results:
                if r.chunk_id not in seen_chunks:
                    unique_results.append(r)
                    seen_chunks.add(r.chunk_id)

            context_parts = []
            sources = []
            current_tokens = 0

            # Reserve some tokens for the LLM system prompt / question instructions
            effective_budget = max(0, token_budget - 500)

            for r in unique_results:
                # Format page numbers nicely
                pages_str = ", ".join(map(str, r.page_numbers)) if r.page_numbers else "Unknown"

                source_number = len(sources) + 1
                chunk_text = f"--- Source [{source_number}] ---\nDocument: {r.filename} (Pages: {pages_str})\nContent:\n{r.content}\n\n"
                chunk_tokens = len(self.encoding.encode(chunk_text))

                if current_tokens + chunk_tokens > effective_budget:
                    break # Reached token budget

                sources.append(
                    PersonalSourceItem(
                        document_id=r.document_id,
                        filename=r.filename,
                        page_numbers=r.page_numbers,
                        chunk_id=str(r.chunk_id),
                        chunk_index=r.chunk_index
                    )
                )

                context_parts.append(chunk_text)
                current_tokens += chunk_tokens

            final_context = "".join(context_parts)
            if not final_context:
                final_context = "No personal document context available."

            span.set_attribute("pqai.personal_context.output_chunks", len(sources))
            span.set_attribute("pqai.personal_context.tokens", current_tokens)

            return final_context, sources


from generation.personal_validator import PersonalAnswerValidator

class PersonalRAGService:
    def __init__(
        self,
        vector_search_service: VectorSearchService,
        context_builder: PersonalContextBuilder,
        llm_service: LLMService,
        validator: Optional[PersonalAnswerValidator] = None
    ):
        self.vector_search_service = vector_search_service
        self.context_builder = context_builder
        self.llm_service = llm_service
        self.validator = validator or PersonalAnswerValidator(llm_service)

    def answer(self, request: PersonalAskRequest, span=None) -> PersonalAskResponse:
        """
        Retrieves relevant personal document chunks scoped to a collection,
        builds context, and generates a grounded answer using the LLM.
        """
        if span:
            span.start_retrieval()

        # 1. E5 Personal Document Retrieval
        # Strictly enforces collection boundary and uses E5 vector search
        raw_results = self.vector_search_service.search_personal(
            query=request.query,
            collection_id=request.collection_id,
            document_id=request.document_id,
            top_k=request.top_k
        )

        if span:
            span.end_retrieval()

        # 2. Context Construction
        if span:
            span.start_context()

        context_text, sources = self.context_builder.build(raw_results)

        if span:
            span.end_context()
            span.source_count = len(sources)

        # 3. LLM Generation
        if span:
            span.start_llm()
            span.provider = getattr(self.llm_service, "provider", "unknown")
            span.model = getattr(self.llm_service, "model_name", "unknown")

        if not sources:
            answer_text = "I could not find any relevant information in your personal documents to answer this question."
        else:
            answer_text = self.llm_service.generate(
                query=request.query,
                context=context_text,
                prompt_type="personal",
                span=span
            )

        if span:
            span.end_llm()

        # 4. Validation
        if span:
            span.start_validation = True

        validation_result = self.validator.validate(
            answer=answer_text,
            context_text=context_text,
            sources=sources,
            span=span
        )

        if span:
            span.end_validation = True

        # 5. Build Response
        return PersonalAskResponse(
            query=request.query,
            answer=answer_text,
            sources=sources,
            collection_id=request.collection_id,
            validation=validation_result
        )
