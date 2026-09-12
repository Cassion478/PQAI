import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evaluation.domain_eval import DomainRetrievalEvaluator
from retrieval.keyword_search import KeywordSearchService, KeywordResult
from retrieval.hybrid_search import HybridSearchService, HybridResult

class ORKeywordSearchService(KeywordSearchService):
    def search(self, query: str, top_k: int = 10):
        results = []
        with self.repository.conn.cursor() as cur:
            cur.execute("""
                WITH search_query AS (
                    SELECT replace(plainto_tsquery('english', %s)::text, '&', '|')::tsquery AS q
                )
                SELECT c.id, c.paper_id, c.content, 
                       ts_rank_cd(c.content_tsvector, sq.q) as rank
                FROM chunks c, search_query sq
                WHERE c.content_tsvector @@ sq.q
                ORDER BY rank DESC
                LIMIT %s
            """, (query, top_k))
            for row in cur.fetchall():
                results.append(KeywordResult(
                    chunk_id=str(row[0]), paper_id=str(row[1]), content=str(row[2]), fts_rank=float(row[3])
                ))
        return results

class UltimateHybridSearchService(HybridSearchService):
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

def test_ultimate():
    ev = DomainRetrievalEvaluator(str(Path('evaluation/data/domain_queries.json').resolve()))
    ev.embedding_service.embed_text("warmup")
    
    or_kw = ORKeywordSearchService(ev.keyword_repo)
    ult = UltimateHybridSearchService(ev.vector_service, or_kw)
    
    total_rel = 0
    total_hit = 0
    
    for q in ev.queries:
        rel = set(q.relevant_chunk_ids)
        cands = ult.search(q.query_text, top_k=50, fetch_multiplier=4)  # Fetch 200 from each
        cand_ids = set(str(r.chunk_id) for r in cands)
        total_rel += len(rel)
        total_hit += sum(1 for c in rel if c in cand_ids)
        
    print(f"Ultimate Hybrid (OR + Deep Fetch x4) -> CandRecall@50 = {total_hit/total_rel:.4f}")
    ev.close()

if __name__ == "__main__":
    test_ultimate()
