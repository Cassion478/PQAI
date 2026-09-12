import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evaluation.domain_eval import DomainRetrievalEvaluator

DATASET_PATH = str(Path('evaluation/data/domain_queries.json').resolve())

def analyze_failures():
    failed_query_ids = [
        'eval_cv_2_vqa_relevance', 'hard_cv_1_scene_graph_captioning', 
        'hard_cv_4_contrastive_clip_clustering', 'hard_cl_2_multimodal_one_shot', 
        'hard_lg_2_self_supervised_mutual_info', 'hard_ai_1_gdpr_ml_automation', 
        'hard_cl_5_image_diff_generation', 'hard_cv_5_referring_expression_shortcuts', 
        'hard_stat_1_weight_space_sampling', 'hard_ro_4_occupancy_high_speed'
    ]

    ev = DomainRetrievalEvaluator(DATASET_PATH)
    ev.embedding_service.embed_text("warmup")
    
    for q in ev.queries:
        if q.query_id not in failed_query_ids:
            continue
            
        print(f"\n========================================================")
        print(f"QUERY ID: {q.query_id}")
        print(f"TEXT:     {q.query_text}")
        print(f"TARGETS:  {q.relevant_chunk_ids}")
        
        # Get deep rankings
        vec_res = ev.vector_service.search(q.query_text, top_k=100)
        kw_res = ev.keyword_service.search(q.query_text, top_k=100)
        hyb_res = ev.hybrid_service.search(q.query_text, top_k=100)

        
        vec_ids = [str(r.chunk_id) for r in vec_res]
        kw_ids = [str(r.chunk_id) for r in kw_res]
        hyb_ids = [str(r.chunk_id) for r in hyb_res]
        
        for t_id in q.relevant_chunk_ids:
            v_rank = vec_ids.index(t_id) + 1 if t_id in vec_ids else ">200"
            k_rank = kw_ids.index(t_id) + 1 if t_id in kw_ids else ">200"
            h_rank = hyb_ids.index(t_id) + 1 if t_id in hyb_ids else ">200"
            
            v_score = next((r.similarity for r in vec_res if str(r.chunk_id) == t_id), None)
            k_score = next((r.fts_rank for r in kw_res if str(r.chunk_id) == t_id), None)
            h_score = next((r.rrf_score for r in hyb_res if str(r.chunk_id) == t_id), None)
            
            print(f"\nTarget Chunk: {t_id}")
            print(f"  Vector Rank:  {v_rank} (score: {v_score})")
            print(f"  Keyword Rank: {k_rank} (score: {k_score})")
            print(f"  Hybrid Rank:  {h_rank} (score: {h_score})")
            
            # Print the top 3 vector chunks for context
            print(f"  Top 3 Vector Competitors:")
            for i, r in enumerate(vec_res[:3]):
                print(f"    {i+1}. {r.chunk_id} | score {r.similarity} | {r.content[:80]}...")
            
    ev.close()

if __name__ == "__main__":
    analyze_failures()
