"""
Retrieval Reranking Baseline

Implements a deterministic linear combination reranker over hybrid retrieval
results. It normalizes heterogeneous signals (cosine similarity, FTS rank,
RRF score) to [0, 1] via per-candidate min-max scaling, then combines them
with configurable weights.

IMPORTANT DESIGN NOTES
-----------------------
1. These three signals are on incompatible scales:
   - similarity:  cosine similarity in [0, 1]  (vector-only chunks)
   - fts_rank:    ts_rank_cd output in [0, ∞)  (keyword-only chunks)
   - rrf_score:   RRF in (0, 2/61]             (all hybrid chunks)

   Direct addition of raw values would be mathematically meaningless. This
   module normalises each signal independently within the candidate pool
   before combining them.

2. A chunk that was retrieved by only one path will have None for the signal
   from the other path. After normalisation, missing values are treated as 0
   (i.e. that signal contributes nothing for that chunk). This is an explicit
   design choice; see docs/retrieval-reranking.md.

3. If all values in a signal column are identical (or there is only one
   candidate), min-max normalisation produces NaN (division by zero). In that
   case the normalised column is set to 1.0 for every candidate so that the
   weight contributes equally to all of them.

4. Tie-breaking is deterministic: equal rerank_scores are broken by chunk_id
   (lexicographic ascending).
"""

from dataclasses import dataclass
from typing import List, Optional

from .hybrid_search import HybridResult


@dataclass
class RerankResult:
    """Hybrid retrieval result enriched with a deterministic rerank score."""
    chunk_id: str
    paper_id: str
    content: str

    # Reranker output
    rerank_score: float

    # Original retrieval signals (preserved for traceability)
    rrf_score: Optional[float] = None
    similarity: Optional[float] = None
    fts_rank: Optional[float] = None
    vector_rank: Optional[int] = None
    keyword_rank: Optional[int] = None


def _min_max_normalise(values: List[Optional[float]]) -> List[float]:
    """
    Normalise a list of optional floats to [0, 1] using min-max scaling.
    None values are excluded from computing min/max but map to 0.0 (absent
    signal). If all present values are identical (range == 0), every present
    value maps to 1.0 so the weight contributes equally.
    """
    present = [v for v in values if v is not None]
    if not present:
        return [0.0] * len(values)

    lo, hi = min(present), max(present)
    span = hi - lo

    result = []
    for v in values:
        if v is None:
            result.append(0.0)
        elif span == 0:
            result.append(1.0)
        else:
            result.append((v - lo) / span)
    return result


class Reranker:
    """
    Deterministic linear-combination reranker.

    Parameters
    ----------
    alpha   Weight for normalised cosine similarity (vector signal).
    beta    Weight for normalised FTS rank (keyword signal).
    gamma   Weight for normalised RRF score (fusion signal).
    max_candidates
            Maximum number of HybridResults to accept as input before
            truncation (DoS guard). Excess candidates are silently dropped
            before scoring.
    """

    DEFAULT_ALPHA = 0.5
    DEFAULT_BETA = 0.2
    DEFAULT_GAMMA = 0.3
    MAX_CANDIDATES_LIMIT = 500

    def __init__(
        self,
        alpha: float = DEFAULT_ALPHA,
        beta: float = DEFAULT_BETA,
        gamma: float = DEFAULT_GAMMA,
        max_candidates: int = 200,
    ):
        if not (0.0 <= alpha <= 1.0):
            raise ValueError(f"alpha must be in [0, 1], got {alpha}")
        if not (0.0 <= beta <= 1.0):
            raise ValueError(f"beta must be in [0, 1], got {beta}")
        if not (0.0 <= gamma <= 1.0):
            raise ValueError(f"gamma must be in [0, 1], got {gamma}")
        if not isinstance(max_candidates, int) or max_candidates <= 0:
            raise ValueError(f"max_candidates must be a positive integer, got {max_candidates}")
        if max_candidates > self.MAX_CANDIDATES_LIMIT:
            raise ValueError(
                f"max_candidates exceeds safety limit of {self.MAX_CANDIDATES_LIMIT}"
            )

        self.alpha = alpha
        self.beta = beta
        self.gamma = gamma
        self.max_candidates = max_candidates

    def rerank(
        self, candidates: List[HybridResult], top_k: int
    ) -> List[RerankResult]:
        """
        Rerank a list of HybridResult objects and return the top_k results.

        Parameters
        ----------
        candidates  Retrieved HybridResult objects (e.g. from HybridSearchService).
        top_k       Number of results to return (1 – 100).

        Returns
        -------
        List[RerankResult] sorted by rerank_score descending, tie-broken by
        chunk_id ascending (deterministic).
        """
        if not isinstance(top_k, int) or top_k <= 0 or top_k > 100:
            raise ValueError(f"top_k must be 1–100, got {top_k}")

        if not candidates:
            return []

        # DoS guard: truncate before doing any work
        candidates = candidates[: self.max_candidates]

        # Extract signal columns (preserving None for absent values)
        similarities = [c.similarity for c in candidates]
        fts_ranks = [c.fts_rank for c in candidates]
        rrf_scores = [c.rrf_score for c in candidates]

        # Normalise each signal independently
        norm_sim = _min_max_normalise(similarities)
        norm_fts = _min_max_normalise(fts_ranks)
        norm_rrf = _min_max_normalise(rrf_scores)

        results: List[RerankResult] = []
        for i, cand in enumerate(candidates):
            score = (
                self.alpha * norm_sim[i]
                + self.beta * norm_fts[i]
                + self.gamma * norm_rrf[i]
            )
            results.append(
                RerankResult(
                    chunk_id=cand.chunk_id,
                    paper_id=cand.paper_id,
                    content=cand.content,
                    rerank_score=score,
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
