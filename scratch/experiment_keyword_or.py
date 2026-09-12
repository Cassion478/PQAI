import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evaluation.domain_eval import DomainRetrievalEvaluator
from retrieval.keyword_search import KeywordResult

def test_or_keyword():
    ev = DomainRetrievalEvaluator(str(Path('evaluation/data/domain_queries.json').resolve()))
    
    def search_or_keyword(query, top_k=50):
        results = []
        with ev.conn.cursor() as cur:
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

    total_rel = 0
    hit_and = 0
    hit_or = 0
    
    for q in ev.queries:
        rel = set(q.relevant_chunk_ids)
        total_rel += len(rel)
        
        # original keyword (AND)
        and_res = ev.keyword_service.search(q.query_text, top_k=50)
        hit_and += sum(1 for c in rel if c in [r.chunk_id for r in and_res])
        
        # OR keyword
        or_res = search_or_keyword(q.query_text, top_k=50)
        hit_or += sum(1 for c in rel if c in [r.chunk_id for r in or_res])

    print(f"Keyword (AND) Recall@50 = {hit_and / total_rel:.4f}")
    print(f"Keyword (OR) Recall@50  = {hit_or / total_rel:.4f}")

    ev.close()

if __name__ == "__main__":
    test_or_keyword()
