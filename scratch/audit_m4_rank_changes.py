import sys
from pathlib import Path
import json
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evaluation.domain_dataset import DomainDatasetLoader, DomainEvalQuery

def patched_load(self):
    with open(self.file_path, 'r', encoding='utf-8') as f:
        content = f.read().replace('\x00', '')
        data = json.loads(content)
        return [DomainEvalQuery(query_id=i['query_id'], query_text=i['query_text'], relevant_chunk_ids=i['relevant_chunk_ids']) for i in data]

DomainDatasetLoader.load = patched_load

from evaluation.domain_eval import DomainRetrievalEvaluator

dataset_path = str(Path('evaluation/data/domain_queries.json').resolve())
evaluator = DomainRetrievalEvaluator(dataset_path)
evaluator.embedding_service.embed_text('warmup')

top_5_changed = 0
top_10_changed = 0
moved_up = 0
moved_down = 0
unchanged = 0
total_rank_change = 0
total_relevant_chunks = 0

top_k = 10
fetch_k = top_k * 4

for q in evaluator.queries:
    hybrid_res = evaluator.hybrid_service.search(q.query_text, top_k=fetch_k)
    hybrid_10_chunks = [str(r.chunk_id) for r in hybrid_res[:top_k]]
    hybrid_5_chunks = hybrid_10_chunks[:5]
    
    m4_res = evaluator.reranker.rerank(q.query_text, hybrid_res, top_k=top_k)
    m4_10_chunks = [str(r.chunk_id) for r in m4_res[:10]]
    m4_5_chunks = m4_10_chunks[:5]
    
    if hybrid_5_chunks != m4_5_chunks:
        top_5_changed += 1
    if hybrid_10_chunks != m4_10_chunks:
        top_10_changed += 1
        
    rel = [str(c) for c in q.relevant_chunk_ids]
    
    for c in rel:
        total_relevant_chunks += 1
        h_idx = hybrid_10_chunks.index(c) if c in hybrid_10_chunks else 100
        m4_idx = m4_10_chunks.index(c) if c in m4_10_chunks else 100
        
        if h_idx == 100 and m4_idx == 100:
            unchanged += 1
        elif h_idx > m4_idx:
            moved_up += 1
            if h_idx != 100:
                total_rank_change += (h_idx - m4_idx)
        elif m4_idx > h_idx:
            moved_down += 1
            if m4_idx != 100:
                total_rank_change -= (m4_idx - h_idx)
        else:
            unchanged += 1

print('=== RANK CHANGES ===')
print(f'Top-5 changed: {top_5_changed}')
print(f'Top-10 changed: {top_10_changed}')
print(f'Relevant chunks moved up: {moved_up}')
print(f'Relevant chunks moved down: {moved_down}')
print(f'Relevant chunks unchanged: {unchanged}')

if (moved_up + moved_down) > 0:
    print(f'Average rank change (for those in top 10): {total_rank_change / (moved_up + moved_down):.2f}')

evaluator.close()
