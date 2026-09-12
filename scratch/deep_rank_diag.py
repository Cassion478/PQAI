"""
Diagnostic: Verify that the missed chunks are actually retrievable by vector search
if we look deep enough. This will tell us the true nature of the failure.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from db.migrate import get_connection
from evaluation.domain_dataset import DomainDatasetLoader
from retrieval.vector_search import VectorSearchService
from retrieval.hybrid_search import HybridSearchService
from retrieval.keyword_search import KeywordSearchService

DATASET_PATH = str(Path('evaluation/data/domain_queries.json').resolve())
FAILED = [
    'eval_cv_2_vqa_relevance',
    'hard_cv_1_scene_graph_captioning',
    'hard_cv_4_contrastive_clip_clustering',
    'hard_cl_2_multimodal_one_shot',
    'hard_lg_2_self_supervised_mutual_info',
    'hard_ai_1_gdpr_ml_automation',
    'hard_cl_5_image_diff_generation',
    'hard_cv_5_referring_expression_shortcuts',
    'hard_stat_1_weight_space_sampling',
    'hard_ro_4_occupancy_high_speed',
]

loader = DomainDatasetLoader(DATASET_PATH)
queries = loader.load()

conn = get_connection()
vector_service = VectorSearchService()
vector_service.embedding_service.embed_text("warmup")
keyword_service = KeywordSearchService()
hybrid_service = HybridSearchService(vector_service, keyword_service)

print("=== DEEP RANK ANALYSIS (how far down ARE the missed chunks?) ===\n")
for q in queries:
    if q.query_id not in FAILED:
        continue
    
    print(f"\nQuery: {q.query_id}")
    print(f"  Text: {q.query_text[:80]}")
    
    # Search deep (max 100 for both)
    vec_res = vector_service.search(q.query_text, top_k=100)
    hyb_res = hybrid_service.search(q.query_text, top_k=100)
    
    vec_ids = [str(r.chunk_id) for r in vec_res]
    hyb_ids = [str(r.chunk_id) for r in hyb_res]
    
    for target_id in q.relevant_chunk_ids:
        v_rank = vec_ids.index(target_id) + 1 if target_id in vec_ids else ">100"
        h_rank = hyb_ids.index(target_id) + 1 if target_id in hyb_ids else ">100"
        v_score = next((r.similarity for r in vec_res if str(r.chunk_id) == target_id), None)
        print(f"  Target {target_id[:8]}: VecRank={v_rank}, HybRank={h_rank}, VecSim={v_score}")
        
    # Show top 3 for comparison
    print(f"  Top 3 vector results (for comparison):")
    for i, r in enumerate(vec_res[:3]):
        in_targets = str(r.chunk_id) in q.relevant_chunk_ids
        print(f"    {i+1}. {'*' if in_targets else ' '} sim={r.similarity:.4f} | {r.content[:70]}...")

conn.close()
