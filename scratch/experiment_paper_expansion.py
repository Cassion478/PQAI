"""
Experiment: Paper-level sibling expansion BEFORE truncating to top_k.

The key difference from the first experiment:
  - First experiment: expanded AFTER top_k=50 truncation (siblings may have already been evicted)
  - This experiment: fuses, then expands ALL sibling chunks of ALL fetched papers,
    THEN re-sorts and returns top_k

This is the production-correct approach.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from db.migrate import get_connection
from evaluation.domain_dataset import DomainDatasetLoader
from retrieval.vector_search import VectorSearchService
from retrieval.keyword_search import KeywordSearchService
from retrieval.hybrid_search import HybridSearchService, HybridResult
from typing import List, Dict

DATASET_PATH = str(Path('evaluation/data/domain_queries.json').resolve())

FAILED = [
    'eval_cv_2_vqa_relevance', 'hard_cv_1_scene_graph_captioning',
    'hard_cv_4_contrastive_clip_clustering', 'hard_cl_2_multimodal_one_shot',
    'hard_lg_2_self_supervised_mutual_info', 'hard_ai_1_gdpr_ml_automation',
    'hard_cl_5_image_diff_generation', 'hard_cv_5_referring_expression_shortcuts',
    'hard_stat_1_weight_space_sampling', 'hard_ro_4_occupancy_high_speed',
]


def load_all_paper_siblings(conn, paper_ids: list[str]) -> Dict[str, list[tuple]]:
    """Returns {paper_id: [(chunk_id, content), ...]}"""
    if not paper_ids:
        return {}
    with conn.cursor() as cur:
        placeholders = ','.join(['%s'] * len(paper_ids))
        cur.execute(f"""
            SELECT c.paper_id, c.id, c.content
            FROM chunks c
            WHERE c.paper_id IN ({placeholders})
            ORDER BY c.paper_id, c.chunk_index
        """, paper_ids)
        rows = cur.fetchall()

    result: Dict[str, list] = {}
    for row in rows:
        pid = str(row[0])
        if pid not in result:
            result[pid] = []
        result[pid].append((str(row[1]), str(row[2])))
    return result


def hybrid_with_paper_expansion(conn, vector_service, keyword_service, query: str, top_k: int = 50, rrf_k: int = 60, pre_expand_k: int = None):
    """
    Improved hybrid search with paper-level sibling expansion.
    1. Fetch pre_expand_k candidates (larger pool for more paper coverage)
    2. Expand each retrieved paper to include ALL its chunks
    3. Assign siblings the same score as their retrieved sibling (paper-level scoring)
    4. Re-sort and return top_k
    """
    fetch_k = pre_expand_k or top_k
    
    # Step 1: Get initial candidates (deeper fetch for more paper coverage)
    vector_results = vector_service.search(query, top_k=fetch_k)
    keyword_results = keyword_service.search(query, top_k=fetch_k)
    
    # Step 2: RRF fusion
    fused_map: Dict[str, HybridResult] = {}
    for rank_0_idx, v_res in enumerate(vector_results):
        rank = rank_0_idx + 1
        fused_map[v_res.chunk_id] = HybridResult(
            chunk_id=v_res.chunk_id, paper_id=v_res.paper_id, content=v_res.content,
            rrf_score=1.0 / (rrf_k + rank), vector_rank=rank
        )
    for rank_0_idx, k_res in enumerate(keyword_results):
        rank = rank_0_idx + 1
        if k_res.chunk_id in fused_map:
            fused_map[k_res.chunk_id].keyword_rank = rank
            fused_map[k_res.chunk_id].rrf_score += 1.0 / (rrf_k + rank)
        else:
            fused_map[k_res.chunk_id] = HybridResult(
                chunk_id=k_res.chunk_id, paper_id=k_res.paper_id, content=k_res.content,
                rrf_score=1.0 / (rrf_k + rank), keyword_rank=rank
            )
    
    # Step 3: Build paper → best_rrf_score mapping
    paper_best_score: Dict[str, float] = {}
    for chunk_id, result in fused_map.items():
        pid = result.paper_id
        if pid not in paper_best_score or result.rrf_score > paper_best_score[pid]:
            paper_best_score[pid] = result.rrf_score
    
    # Step 4: Load all siblings from retrieved papers
    all_paper_ids = list(paper_best_score.keys())
    siblings = load_all_paper_siblings(conn, all_paper_ids)
    
    # Step 5: Add siblings not yet in the pool, using their paper's best RRF score
    for pid, chunks in siblings.items():
        paper_score = paper_best_score[pid]
        for chunk_id, content in chunks:
            if chunk_id not in fused_map:
                # Sibling not retrieved — add it with a small penalty
                fused_map[chunk_id] = HybridResult(
                    chunk_id=chunk_id, paper_id=pid, content=content,
                    rrf_score=paper_score * 0.9  # 10% penalty to siblings
                )
    
    # Step 6: Sort and truncate
    fused_list = list(fused_map.values())
    fused_list.sort(key=lambda x: (-x.rrf_score, x.chunk_id))
    return fused_list[:top_k]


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
        
        # Expanded: paper-level sibling expansion with 50-candidate fetch
        exp_cands = hybrid_with_paper_expansion(conn, vector_service, keyword_service, q.query_text, top_k=50, pre_expand_k=50)
        exp_ids = {str(r.chunk_id) for r in exp_cands}
        e = sum(1 for c in rel if c in exp_ids)
        expanded_hit50 += e
        
        indicator = "[+]" if e > b else ("[-]" if e < b else "")
        if b != e or q.query_id in FAILED:
            print(f"{q.query_id:<50} {b:>8} {e:>8} {e-b:>+7}  {indicator}")
    
    print()
    print(f"=== SUMMARY ===")
    print(f"Baseline Candidate Recall@50:  {base_hit50/total_rel:.4f}  ({base_hit50}/{total_rel})")
    print(f"Paper-Expansion Recall@50:     {expanded_hit50/total_rel:.4f}  ({expanded_hit50}/{total_rel})")
    print(f"Delta:                         {(expanded_hit50 - base_hit50)/total_rel:+.4f}")
    print(f"Newly recovered queries:       {expanded_hit50 - base_hit50}")
    
    conn.close()


if __name__ == "__main__":
    run()
