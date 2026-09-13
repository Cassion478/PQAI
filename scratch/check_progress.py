import json
with open('evaluation/data/rag_eval_results.json', 'r', encoding='utf-8') as f:
    d = json.load(f)
c = sum(1 for v in d.values() if v.get('status') == 'COMPLETED')
p = sum(1 for v in d.values() if v.get('status') == 'PENDING')
f_ = sum(1 for v in d.values() if v.get('status') == 'FAILED')
print(f"COMPLETED: {c}, PENDING: {p}, FAILED: {f_}")
