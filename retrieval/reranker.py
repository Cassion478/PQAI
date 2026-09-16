"""
Neural Cross-Encoder Reranker

Replaces the baseline linear-combination reranker with a genuine neural cross-encoder.
Scores each [query, chunk_text] pair using sentence-transformers, while preserving
original retrieval signals (RRF, vector similarity, FTS rank) for metadata visibility.
"""

from dataclasses import dataclass
from typing import List, Optional

from .hybrid_search import HybridResult
from .cross_encoder import CrossEncoderService


@dataclass
class RerankResult:
    """Hybrid retrieval result enriched with a neural cross-encoder score."""
    chunk_id: str
    paper_id: str
    content: str

    # Neural Reranker output
    rerank_score: float

    # Original retrieval signals (preserved for traceability)
    rrf_score: Optional[float] = None
    similarity: Optional[float] = None
    fts_rank: Optional[float] = None
    vector_rank: Optional[int] = None
    keyword_rank: Optional[int] = None


class Reranker:
    """
    Neural Cross-Encoder Reranker.
    """

    MAX_CANDIDATES_LIMIT = 500

    def __init__(
        self,
        cross_encoder_service: CrossEncoderService,
        max_candidates: int = 100,
    ):
        if not isinstance(max_candidates, int) or max_candidates <= 0:
            raise ValueError(f"max_candidates must be a positive integer, got {max_candidates}")
        if max_candidates > self.MAX_CANDIDATES_LIMIT:
            raise ValueError(
                f"max_candidates exceeds safety limit of {self.MAX_CANDIDATES_LIMIT}"
            )

        self.cross_encoder_service = cross_encoder_service
        self.max_candidates = max_candidates

    def rerank(
        self, query: str, candidates: List[HybridResult], top_k: int
    ) -> List[RerankResult]:
        """
        Rerank a list of HybridResult objects using the cross-encoder and return the top_k results.

        Parameters
        ----------
        query       The original search query string.
        candidates  Retrieved HybridResult objects.
        top_k       Number of results to return (1 - 100).

        Returns
        -------
        List[RerankResult] sorted by rerank_score descending, tie-broken by
        chunk_id ascending (deterministic).
        """
        from utils.telemetry import get_tracer_span

        with get_tracer_span("retrieval.rerank") as span:
            span.set_attribute("pqai.rerank.input_candidates", len(candidates))
            span.set_attribute("pqai.rerank.top_k", top_k)

            if not isinstance(top_k, int) or top_k <= 0 or top_k > 100:
                raise ValueError(f"top_k must be 1-100, got {top_k}")

            if not candidates:
                return []

            # DoS guard: truncate before doing heavy neural inference
            candidates = candidates[: self.max_candidates]

            # Extract texts for scoring
            texts = [cand.content for cand in candidates]

            # Neural inference
            scores = self.cross_encoder_service.score_pairs(query, texts)

        results: List[RerankResult] = []
        for i, cand in enumerate(candidates):
            results.append(
                RerankResult(
                    chunk_id=cand.chunk_id,
                    paper_id=cand.paper_id,
                    content=cand.content,
                    rerank_score=float(scores[i]),
                    rrf_score=cand.rrf_score,
                    similarity=cand.similarity,
                    fts_rank=cand.fts_rank,
                    vector_rank=cand.vector_rank,
                    keyword_rank=cand.keyword_rank,
                )
            )

        # Deterministic sort: descending score, ascending chunk_id on ties
        results.sort(key=lambda r: (-r.rerank_score, r.chunk_id))
        return results[:top_k]
