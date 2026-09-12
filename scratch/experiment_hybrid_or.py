import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evaluation.domain_eval import DomainRetrievalEvaluator
from retrieval.keyword_search import KeywordResult, KeywordSearchService
from retrieval.hybrid_search import HybridSearchService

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

def test_hybrid_with_or():
    ev = DomainRetrievalEvaluator(str(Path('evaluation/data/domain_queries.json').resolve()))
    
    or_kw_service = ORKeywordSearchService(ev.keyword_repo)
    new_hybrid = HybridSearchService(ev.vector_service, or_kw_service)
    
    total_rel = 0
    hit_old = 0
    hit_new = 0
    
    for q in ev.queries:
        rel = set(q.relevant_chunk_ids)
        total_rel += len(rel)
        
        # old hybrid
        old_res = ev.hybrid_service.search(q.query_text, top_k=50)
        hit_old += sum(1 for c in rel if c in [str(r.chunk_id) for r in old_res])
        
        # new hybrid
        new_res = new_hybrid.search(q.query_text, top_k=50)
        hit_new += sum(1 for c in rel if c in [str(r.chunk_id) for r in new_res])

    print(f"Hybrid (AND Keyword) CandRecall@50 = {hit_old / total_rel:.4f}")
    print(f"Hybrid (OR Keyword) CandRecall@50  = {hit_new / total_rel:.4f}")

    ev.close()

if __name__ == "__main__":
    test_hybrid_with_or()
