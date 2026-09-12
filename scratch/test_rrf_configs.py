import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evaluation.domain_eval import DomainRetrievalEvaluator

DATASET_PATH = str(Path('evaluation/data/domain_queries.json').resolve())

def test_rrf():
    ev = DomainRetrievalEvaluator(DATASET_PATH)
    ev.embedding_service.embed_text("warmup")
    
    print(f"Loaded {len(ev.queries)} queries.")
    print("Testing different RRF configurations for Candidate Recall@50...")
    
    for rrf_k in [10, 20, 40, 60, 100]:
        ev.hybrid_service.rrf_k = rrf_k
        
        total_rel = 0
        total_hit = 0
        for q in ev.queries:
            rel = set(q.relevant_chunk_ids)
            cands = ev.hybrid_service.search(q.query_text, top_k=50)
            cand_ids = set(str(r.chunk_id) for r in cands)
            total_rel += len(rel)
            total_hit += sum(1 for c in rel if c in cand_ids)
            
        cand_recall = total_hit / total_rel if total_rel else 0.0
        print(f"RRF k={rrf_k:<3} | Candidate Recall@50 = {cand_recall:.4f}")

    ev.close()

if __name__ == "__main__":
    test_rrf()
