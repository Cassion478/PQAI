"""
Experiment: Sibling chunk expansion in the candidate pool.

Root cause of the 10 missed targets:
  - Every paper has 2 chunks (char_split_1000_100).
  - Chunk 0 = title + abstract intro. High vector similarity.
  - Chunk 1 = continuation text. No title context. Semantically orphaned embedding.
  - Vector search retrieves chunk 0, but chunk 1 stays below rank ~50 because its
    embedding bears little resemblance to the query.

Fix: After building the initial fused candidate pool, expand it with all sibling chunks
     from any retrieved paper, assigning them the same RRF score as chunk 0 minus a small
     penalty (or simply the same score, since we want them to be candidates for the
     cross-encoder to score independently).

This experiment measures whether sibling expansion reliably closes the recall gap.
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import psycopg
from db.migrate import get_conn_info, get_connection
from evaluation.domain_dataset import DomainDatasetLoader
from retrieval.hybrid_search import HybridSearchService, HybridResult
from retrieval.vector_search import VectorSearchService
from retrieval.keyword_search import KeywordSearchService

DATASET_PATH = str(Path('evaluation/data/domain_queries.json').resolve())


def load_siblings(conn, paper_ids: list[str], exclude_chunk_ids: set[str]) -> list[HybridResult]:
    """Fetch all chunks belonging to the given paper_ids, excluding already-known chunk_ids."""
    if not paper_ids:
        return []
    with conn.cursor() as cur:
        placeholders = ','.join(['%s'] * len(paper_ids))
        cur.execute(f"""
            SELECT c.id, c.paper_id, c.content
            FROM chunks c
            WHERE c.paper_id IN ({placeholders})
        """, paper_ids)
        rows = cur.fetchall()

    siblings = []
    for row in rows:
        cid = str(row[0])
        if cid in exclude_chunk_ids:
            continue  # already in pool
        siblings.append(HybridResult(
            chunk_id=cid,
            paper_id=str(row[1]),
            content=str(row[2]),
            rrf_score=0.0,  # Will be set by caller
        ))
    return siblings


def hybrid_with_sibling_expansion(ev_conn, vector_service, keyword_service, query: str, top_k: int = 50, rrf_k: int = 60):
    """Hybrid RRF + sibling chunk expansion."""
    base_hybrid = HybridSearchService(vector_service, keyword_service, rrf_k=rrf_k)
    candidates = base_hybrid.search(query, top_k=top_k)
    
    # Collect all paper_ids in the current candidate pool
    seen_chunks = {r.chunk_id for r in candidates}
    paper_ids = list({r.paper_id for r in candidates})
    
    # Compute a floor RRF score to assign to siblings
    # Use the score of the last candidate as a gentle tie-in point
    floor_score = candidates[-1].rrf_score if candidates else 0.001

    # Load sibling chunks not already in the pool
    extra = load_siblings(ev_conn, paper_ids, seen_chunks)
    for sib in extra:
        sib.rrf_score = floor_score  # Add as marginal candidates

    combined = candidates + extra
    combined.sort(key=lambda x: (-x.rrf_score, x.chunk_id))
    return combined[:top_k]


def run():
    loader = DomainDatasetLoader(DATASET_PATH)
    queries = loader.load()
    conn = get_connection()
    
    vector_service = VectorSearchService()
    vector_service.embedding_service.embed_text("warmup")
    keyword_service = KeywordSearchService()
    hybrid_baseline = HybridSearchService(vector_service, keyword_service)
    
    total_rel = 0
    base_hit50 = 0
    expanded_hit50 = 0
    
    print(f"{'Query ID':<50} {'Base@50':>8} {'Exp@50':>8} {'Delta':>7}")
    print("-" * 80)
    
    for q in queries:
        rel = set(q.relevant_chunk_ids)
        total_rel += len(rel)
        
        # Baseline: standard hybrid top-50
        base_cands = hybrid_baseline.search(q.query_text, top_k=50)
        base_ids = {str(r.chunk_id) for r in base_cands}
        b = sum(1 for c in rel if c in base_ids)
        base_hit50 += b
        
        # Expanded: sibling expansion
        exp_cands = hybrid_with_sibling_expansion(conn, vector_service, keyword_service, q.query_text, top_k=50)
        exp_ids = {str(r.chunk_id) for r in exp_cands}
        e = sum(1 for c in rel if c in exp_ids)
        expanded_hit50 += e
        
        if b != e:
            print(f"{q.query_id:<50} {b:>8} {e:>8} {e-b:>+7}")
    
    print()
    print(f"=== SUMMARY ===")
    print(f"Baseline Candidate Recall@50:  {base_hit50/total_rel:.4f}  ({base_hit50}/{total_rel})")
    print(f"Expanded Candidate Recall@50:  {expanded_hit50/total_rel:.4f}  ({expanded_hit50}/{total_rel})")
    print(f"Delta:                         {(expanded_hit50 - base_hit50)/total_rel:+.4f}")
    
    conn.close()


if __name__ == "__main__":
    run()
