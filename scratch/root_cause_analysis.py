import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import psycopg
from db.migrate import get_conn_info
from evaluation.domain_dataset import DomainDatasetLoader

DATASET_PATH = str(Path('evaluation/data/domain_queries.json').resolve())
loader = DomainDatasetLoader(DATASET_PATH)
queries = loader.load()

conn = psycopg.connect(get_conn_info())
cur = conn.cursor()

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

print("=== Root-Cause Analysis of 10 Missed Targets ===\n")
for q in queries:
    if q.query_id not in FAILED:
        continue
    print(f"\nQuery: {q.query_id}")
    for cid in q.relevant_chunk_ids:
        cur.execute("""
            SELECT c.id, c.chunk_index, c.token_count, p.title, p.abstract, c.content
            FROM chunks c
            JOIN papers p ON c.paper_id = p.id
            WHERE c.id = %s
        """, (cid,))
        row = cur.fetchone()
        if not row:
            print(f"  chunk {cid}: NOT FOUND IN DB")
            continue
        _, idx, tokens, title, abstract, content = row
        
        # Check if this paper also has a chunk_index=0 that's different
        cur.execute("SELECT id, chunk_index FROM chunks WHERE paper_id = (SELECT paper_id FROM chunks WHERE id=%s) ORDER BY chunk_index", (cid,))
        siblings = cur.fetchall()
        
        print(f"  Chunk {cid}: index={idx}, tokens={tokens}")
        print(f"  Paper: {title}")
        print(f"  Total sibling chunks: {[f'idx={r[1]}({str(r[0])[:8]}...)' for r in siblings]}")
        print(f"  Content preview: {content[:100]}")

conn.close()
