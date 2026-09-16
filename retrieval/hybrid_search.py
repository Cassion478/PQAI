from dataclasses import dataclass
from typing import List, Optional, Dict

from .vector_search import VectorSearchService, RetrievalResult
from .keyword_search import KeywordSearchService, KeywordResult

@dataclass
class HybridResult:
    """Predictable structured result for hybrid (vector + keyword) retrieval."""
    chunk_id: str
    paper_id: str
    content: str
    rrf_score: float
    vector_rank: Optional[int] = None
    keyword_rank: Optional[int] = None
    distance: Optional[float] = None
    similarity: Optional[float] = None
    fts_rank: Optional[float] = None

class HybridSearchService:
    """
    Orchestrates both semantic vector search and exact keyword search,
    combining their results using Reciprocal Rank Fusion (RRF).
    """
    def __init__(self,
                 vector_service: Optional[VectorSearchService] = None,
                 keyword_service: Optional[KeywordSearchService] = None,
                 rrf_k: int = 60):
        self.vector_service = vector_service or VectorSearchService()
        self.keyword_service = keyword_service or KeywordSearchService()
        if rrf_k <= 0:
            raise ValueError("RRF constant k must be > 0")
        self.rrf_k = rrf_k

    def search(self, query: str, top_k: int = 10) -> List[HybridResult]:
        """
        Executes hybrid search using Reciprocal Rank Fusion.
        """
        if not query or not query.strip():
            raise ValueError("Search query cannot be empty.")

        if not isinstance(top_k, int) or top_k <= 0 or top_k > 100:
            raise ValueError(f"Invalid top_k: {top_k}. Must be between 1 and 100.")

        # Fetch candidate pools from both retrieval methods.
        # We fetch top_k candidates from each pipeline. To ensure deep fusion,
        # some systems fetch top_k * 2, but we stick to top_k for pure baseline performance.
        from utils.telemetry import get_tracer_span
        from utils.metrics import pqai_retrieval_results_count, OBSERVABILITY_ENABLED

        with get_tracer_span("retrieval.hybrid_search") as span:
            span.set_attribute("pqai.retrieval.mode", "hybrid")
            span.set_attribute("pqai.retrieval.top_k", top_k)

            with get_tracer_span("retrieval.vector_search"):
                vector_results: List[RetrievalResult] = self.vector_service.search(query, top_k=top_k)

            with get_tracer_span("retrieval.keyword_search"):
                keyword_results: List[KeywordResult] = self.keyword_service.search(query, top_k=top_k)
        keyword_results: List[KeywordResult] = self.keyword_service.search(query, top_k=top_k)

        # We need to deduplicate and fuse using chunk_id.
        fused_map: Dict[str, HybridResult] = {}

        # 1. Process Vector Results
        for rank_0_idx, v_res in enumerate(vector_results):
            rank = rank_0_idx + 1 # 1-indexed
            fused_map[v_res.chunk_id] = HybridResult(
                chunk_id=v_res.chunk_id,
                paper_id=v_res.paper_id,
                content=v_res.content,
                rrf_score=1.0 / (self.rrf_k + rank),
                vector_rank=rank,
                distance=v_res.distance,
                similarity=v_res.similarity
            )

        # 2. Process Keyword Results
        for rank_0_idx, k_res in enumerate(keyword_results):
            rank = rank_0_idx + 1 # 1-indexed

            if k_res.chunk_id in fused_map:
                # Chunk exists in both! Add keyword rank and update RRF score.
                existing = fused_map[k_res.chunk_id]
                existing.keyword_rank = rank
                existing.fts_rank = k_res.fts_rank
                existing.rrf_score += 1.0 / (self.rrf_k + rank)
            else:
                # Chunk only found by keyword search
                fused_map[k_res.chunk_id] = HybridResult(
                    chunk_id=k_res.chunk_id,
                    paper_id=k_res.paper_id,
                    content=k_res.content,
                    rrf_score=1.0 / (self.rrf_k + rank),
                    keyword_rank=rank,
                    fts_rank=k_res.fts_rank
                )

        # 3. Sort by rrf_score descending, tie-breaking by chunk_id deterministically
        fused_list = list(fused_map.values())
        fused_list.sort(key=lambda x: (-x.rrf_score, x.chunk_id))

        # 4. Truncate to top_k
        return fused_list[:top_k]
