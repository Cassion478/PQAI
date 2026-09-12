from evaluation.domain_dataset import DomainDatasetLoader, DomainEvalQuery
import json

def patched_load(self):
    with open(self.dataset_path, 'r', encoding='utf-8') as f:
        content = f.read().replace('\x00', '')
        data = json.loads(content)
        return [DomainEvalQuery(query_id=i['query_id'], query_text=i['query_text'], relevant_chunk_ids=i['relevant_chunk_ids']) for i in data]

DomainDatasetLoader.load = patched_load

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evaluation.domain_eval import DomainRetrievalEvaluator
from evaluation.metrics import recall_at_k, precision_at_k, reciprocal_rank
import json

def get_rank(chunks, rel):
    for i, c in enumerate(chunks):
        if c in rel: return i + 1
    return -1

if __name__ == '__main__':
    dataset_path = str(Path('evaluation/data/domain_queries.json').resolve())
    evaluator = DomainRetrievalEvaluator(dataset_path)
    evaluator.embedding_service.embed_text("warmup")
    
    improved = []
    identical = []
    worse = []
    recovered = []
    lost = []
    
    top_k = 10
    fetch_k = top_k * 4
    
    total_q = len(evaluator.queries)
    
    print("=== PER-QUERY COMPARISON ===")
    
    for q in evaluator.queries:
        # Retrieve Candidates (Hybrid)
        hybrid_res = evaluator.hybrid_service.search(q.query_text, top_k=fetch_k)
        
        # Hybrid Top-10
        hybrid_10_chunks = [str(r.chunk_id) for r in hybrid_res[:top_k]]
        hybrid_40_chunks = [str(r.chunk_id) for r in hybrid_res]
        
        # Reranked Top-10
        m4_res = evaluator.reranker.rerank(q.query_text, hybrid_res, top_k=top_k)
        m4_chunks = [str(r.chunk_id) for r in m4_res]
        
        rel = [str(c) for c in q.relevant_chunk_ids]
        
        h_rank = get_rank(hybrid_10_chunks, rel)
        m4_rank = get_rank(m4_chunks, rel)
        
        c_recall_40 = recall_at_k(hybrid_40_chunks, rel, 40)
        h_rec_5 = recall_at_k(hybrid_10_chunks, rel, 5)
        m4_rec_5 = recall_at_k(m4_chunks, rel, 5)
        
        h_rec_10 = recall_at_k(hybrid_10_chunks, rel, 10)
        m4_rec_10 = recall_at_k(m4_chunks, rel, 10)
        
        h_mrr = reciprocal_rank(hybrid_10_chunks, rel)
        m4_mrr = reciprocal_rank(m4_chunks, rel)
        
        if c_recall_40 == 0:
            lost.append(q.query_id)
        else:
            if h_rank == -1 and m4_rank != -1:
                recovered.append(q.query_id)
                improved.append(q.query_id)
            elif h_rank != -1 and m4_rank == -1:
                worse.append(q.query_id)
            elif h_rank == m4_rank:
                identical.append(q.query_id)
            elif h_rank != -1 and m4_rank != -1:
                if m4_rank < h_rank:
                    improved.append(q.query_id)
                else:
                    worse.append(q.query_id)

        print(f"\nQuery: {q.query_id}")
        print(f"  Hybrid: Rank={h_rank if h_rank != -1 else 'N/A'}, R@5={h_rec_5:.2f}, R@10={h_rec_10:.2f}, MRR={h_mrr:.2f}")
        print(f"  M4+CE : Rank={m4_rank if m4_rank != -1 else 'N/A'}, R@5={m4_rec_5:.2f}, R@10={m4_rec_10:.2f}, MRR={m4_mrr:.2f}")
        print(f"  Cand Pool (40): Retrieved {int(c_recall_40 * len(rel))}/{len(rel)} relevant chunks")

    print("\n=== SUMMARY ===")
    print(f"Improved: {len(improved)} {improved}")
    print(f"Identical: {len(identical)} {identical}")
    print(f"Worse: {len(worse)} {worse}")
    print(f"Recovered: {len(recovered)} {recovered}")
    print(f"Lost (never in top 40): {len(lost)} {lost}")
    
    # Run standard evaluator for aggregate numbers
    print("\n=== AGGREGATE METRICS ===")
    results = evaluator.run_all()
    for strat, metrics in results.items():
        print(f"\n{strat}:")
        for k, v in metrics.items():
            print(f"  {k}: {v:.4f}")

    evaluator.close()
