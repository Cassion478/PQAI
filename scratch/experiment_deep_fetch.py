import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evaluation.domain_eval import DomainRetrievalEvaluator
from retrieval.hybrid_search import HybridSearchService, HybridResult

class DeepFetchHybridSearchService(HybridSearchService):
    def search(self, query: str, top_k: int = 10, fetch_multiplier: int = 2):
        fetch_k = top_k * fetch_multiplier
        
        vector_results = self.vector_service.search(query, top_k=fetch_k)
        keyword_results = self.keyword_service.search(query, top_k=fetch_k)
        
        fused_map = {}
        for idx, v_res in enumerate(vector_results):
            rank = idx + 1
            fused_map[v_res.chunk_id] = HybridResult(
                chunk_id=v_res.chunk_id, paper_id=v_res.paper_id, content=v_res.content,
                rrf_score=1.0 / (self.rrf_k + rank), vector_rank=rank
            )
        for idx, k_res in enumerate(keyword_results):
            rank = idx + 1
            if k_res.chunk_id in fused_map:
                fused_map[k_res.chunk_id].keyword_rank = rank
                fused_map[k_res.chunk_id].rrf_score += 1.0 / (self.rrf_k + rank)
            else:
                fused_map[k_res.chunk_id] = HybridResult(
                    chunk_id=k_res.chunk_id, paper_id=k_res.paper_id, content=k_res.content,
                    rrf_score=1.0 / (self.rrf_k + rank), keyword_rank=rank
                )
                
        fused_list = list(fused_map.values())
        fused_list.sort(key=lambda x: (-x.rrf_score, x.chunk_id))
        return fused_list[:top_k]

def test_deep_fetch():
    ev = DomainRetrievalEvaluator(str(Path('evaluation/data/domain_queries.json').resolve()))
    ev.embedding_service.embed_text("warmup")
    
    for mult in [1, 2, 4, 10]:
        deep_hybrid = DeepFetchHybridSearchService(ev.vector_service, ev.keyword_service)
        total_rel = 0
        total_hit = 0
        for q in ev.queries:
            rel = set(q.relevant_chunk_ids)
            cands = deep_hybrid.search(q.query_text, top_k=50, fetch_multiplier=mult)
            cand_ids = set(str(r.chunk_id) for r in cands)
            total_rel += len(rel)
            total_hit += sum(1 for c in rel if c in cand_ids)
            
        print(f"Fetch Multiplier {mult:<2} (Vector/KW fetch {50*mult}) -> CandRecall@50 = {total_hit/total_rel:.4f}")

    ev.close()

if __name__ == "__main__":
    test_deep_fetch()
