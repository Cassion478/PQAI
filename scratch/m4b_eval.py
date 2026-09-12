"""
M4B Evaluation Script - Robust Version
Creates a fresh evaluator per phase to avoid DB connection timeouts.
"""
import sys, json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

DATASET_PATH = str(Path('evaluation/data/domain_queries.json').resolve())

def make_evaluator():
    from evaluation.domain_eval import DomainRetrievalEvaluator
    ev = DomainRetrievalEvaluator(DATASET_PATH)
    ev.embedding_service.embed_text("warmup")
    return ev

def get_ids(results):
    return [str(r.chunk_id) for r in results]

def recall_at_k(rel_set, ids, k):
    top_k = ids[:k]
    hits = sum(1 for r in rel_set if r in top_k)
    return hits / len(rel_set) if rel_set else 0.0

def precision_at_k(rel_set, ids, k):
    top_k = ids[:k]
    hits = sum(1 for r in top_k if r in rel_set)
    return hits / k

def mrr(rel_set, ids, limit=10):
    for i, cid in enumerate(ids[:limit]):
        if cid in rel_set:
            return 1.0 / (i + 1)
    return 0.0

def eval_query(ev, q, fetch_k=40):
    """Return ids for all strategies for one query."""
    rel = set(q.relevant_chunk_ids)
    vec_ids = get_ids(ev.vector_service.search(q.query_text, top_k=10))
    kw_ids = get_ids(ev.keyword_service.search(q.query_text, top_k=10))
    hyb_ids = get_ids(ev.hybrid_service.search(q.query_text, top_k=10))
    cands = ev.hybrid_service.search(q.query_text, top_k=fetch_k)
    m4_ids = get_ids(ev.reranker.rerank(q.query_text, cands, top_k=10))
    return {
        "query_id": q.query_id,
        "category": q.category,
        "difficulty": q.difficulty,
        "rel": rel,
        "vec": vec_ids,
        "kw": kw_ids,
        "hyb": hyb_ids,
        "m4": m4_ids,
    }

def compute_metrics(rows, key):
    n = len(rows)
    if n == 0:
        return {}
    r5 = sum(recall_at_k(r["rel"], r[key], 5) for r in rows) / n
    r10 = sum(recall_at_k(r["rel"], r[key], 10) for r in rows) / n
    p5 = sum(precision_at_k(r["rel"], r[key], 5) for r in rows) / n
    p10 = sum(precision_at_k(r["rel"], r[key], 10) for r in rows) / n
    mrr_ = sum(mrr(r["rel"], r[key]) for r in rows) / n
    return {"R@5": round(r5,4), "R@10": round(r10,4), "P@5": round(p5,4), "P@10": round(p10,4), "MRR": round(mrr_,4)}

print("=" * 70)
print("M4B COMPREHENSIVE EVALUATION")
print("=" * 70)

# ========================================================
# Phase 1: Per-query evaluation — reconnect in batches of 10
# ========================================================
print("Phase 1: Running per-query evaluation (batches of 10)")
all_rows = []
queries_snapshot = None

for batch_start in range(0, 60, 10):
    ev = make_evaluator()
    if queries_snapshot is None:
        queries_snapshot = list(ev.queries)
    batch = queries_snapshot[batch_start:batch_start+10]
    if not batch:
        ev.close()
        break
    print(f"  Batch {batch_start+1}-{batch_start+len(batch)} / {len(queries_snapshot)} ...", end=" ", flush=True)
    for q in batch:
        row = eval_query(ev, q)
        all_rows.append(row)
    ev.close()
    print("OK")

total_q = len(all_rows)
print(f"Completed {total_q} queries")

# ========================================================
# Phase 2: Aggregate metrics
# ========================================================
print("\n=== AGGREGATE METRICS ===")
for name, key in [("Vector", "vec"), ("Keyword", "kw"), ("Hybrid", "hyb"), ("Hybrid+CE", "m4")]:
    a = compute_metrics(all_rows, key)
    print(f"  {name:<15} R@5={a['R@5']}  R@10={a['R@10']}  P@5={a['P@5']}  P@10={a['P@10']}  MRR={a['MRR']}")

# ========================================================
# Phase 3: Per-query comparison Hybrid vs M4
# ========================================================
print("\n=== PER-QUERY: Hybrid vs Hybrid+CE ===")
print(f"  {'Query ID':<45} {'H_R@5':>6} {'M4_R@5':>7} {'DeltaR5':>8} {'H_MRR':>6} {'M4_MRR':>7}")
print("  " + "-" * 80)

improved, worse, recovered, lost, unchanged = [], [], [], [], []
for r in all_rows:
    rel = r["rel"]
    h5 = recall_at_k(rel, r["hyb"], 5)
    m5 = recall_at_k(rel, r["m4"], 5)
    hmrr = mrr(rel, r["hyb"])
    mmrr = mrr(rel, r["m4"])
    delta = m5 - h5
    flag = " [+]" if delta > 0 else (" [-]" if delta < 0 else "")
    print(f"  {r['query_id']:<45} {h5:>6.2f} {m5:>7.2f} {delta:>+8.2f} {hmrr:>6.2f} {mmrr:>7.2f}{flag}")

    # Rank comparison for improvement analysis
    h10 = set(r["hyb"][:10])
    m5_ids = set(r["m4"][:5])
    h5_ids = set(r["hyb"][:5])

    any_improved = False
    any_worse = False
    any_recovered = False
    any_lost = False

    for cid in rel:
        h_rank = r["hyb"].index(cid) + 1 if cid in r["hyb"] else None
        m_rank = r["m4"].index(cid) + 1 if cid in r["m4"] else None

        if h_rank is None and m_rank is None:
            any_lost = True
        elif h_rank is not None and m_rank is not None:
            if m_rank < h_rank:
                any_improved = True
            elif m_rank > h_rank:
                any_worse = True
        if cid not in h5_ids and cid in m5_ids:
            any_recovered = True

    if any_lost:
        lost.append(r["query_id"])
    elif any_recovered:
        recovered.append(r["query_id"])
    elif any_improved:
        improved.append(r["query_id"])
    elif any_worse:
        worse.append(r["query_id"])
    else:
        unchanged.append(r["query_id"])

print(f"\n=== CE IMPACT SUMMARY ===")
print(f"  CE improved rank:         {len(improved)} {improved[:5]}{'...' if len(improved)>5 else ''}")
print(f"  CE worsened rank:         {len(worse)} {worse[:5]}{'...' if len(worse)>5 else ''}")
print(f"  CE recovered top-5 hit:   {len(recovered)} {recovered}")
print(f"  Relevant chunk not in pool:{len(lost)} {lost}")
print(f"  Unchanged:                {len(unchanged)}")

# ========================================================
# Phase 4: Candidate-depth experiment
# ========================================================
print("\n=== CANDIDATE DEPTH EXPERIMENT ===")
print(f"  {'Depth':<10} {'CandRecall':>12} {'CE_R@5':>8} {'CE_R@10':>8} {'CE_P@5':>8} {'CE_MRR':>8}")
print("  " + "-" * 60)

for fetch_k in [10, 20, 40, 50]:
    ev = make_evaluator()
    total_rel = 0
    total_hit = 0
    depth_rows = []
    for q in ev.queries:
        rel = set(q.relevant_chunk_ids)
        cands = ev.hybrid_service.search(q.query_text, top_k=fetch_k)
        cand_ids = set(str(r.chunk_id) for r in cands)
        total_rel += len(rel)
        total_hit += sum(1 for c in rel if c in cand_ids)
        ce_ids = get_ids(ev.reranker.rerank(q.query_text, cands, top_k=10))
        depth_rows.append({"rel": rel, "m4": ce_ids})
    ev.close()
    cand_r = total_hit / total_rel if total_rel else 0.0
    a = compute_metrics(depth_rows, "m4")
    print(f"  Hybrid@{fetch_k:<3}  CandRecall={cand_r:.4f}  R@5={a['R@5']:.4f}  R@10={a['R@10']:.4f}  P@5={a['P@5']:.4f}  MRR={a['MRR']:.4f}")

# Baseline Hybrid (no CE)
ev = make_evaluator()
base_rows = []
for q in ev.queries:
    ids = get_ids(ev.hybrid_service.search(q.query_text, top_k=10))
    base_rows.append({"rel": set(q.relevant_chunk_ids), "m4": ids})
ev.close()
a_base = compute_metrics(base_rows, "m4")
print(f"  Hybrid no-CE   {'N/A':>12}  R@5={a_base['R@5']:.4f}  R@10={a_base['R@10']:.4f}  P@5={a_base['P@5']:.4f}  MRR={a_base['MRR']:.4f}")

# ========================================================
# Phase 5: Hard queries only
# ========================================================
hard_rows = [r for r in all_rows if r.get("difficulty") == "hard"]
print(f"\n=== HARD QUERIES ONLY (n={len(hard_rows)}) ===")
if hard_rows:
    ah = compute_metrics(hard_rows, "hyb")
    am = compute_metrics(hard_rows, "m4")
    print(f"  Hybrid:    R@5={ah['R@5']}  R@10={ah['R@10']}  P@5={ah['P@5']}  MRR={ah['MRR']}")
    print(f"  Hybrid+CE: R@5={am['R@5']}  R@10={am['R@10']}  P@5={am['P@5']}  MRR={am['MRR']}")

    print(f"\n  {'Query ID':<45} {'H_R@5':>6} {'M4_R@5':>7} {'Delta':>7}")
    for r in hard_rows:
        rel = r["rel"]
        h5 = recall_at_k(rel, r["hyb"], 5)
        m5 = recall_at_k(rel, r["m4"], 5)
        delta = m5 - h5
        flag = " [+]" if delta > 0 else (" [-]" if delta < 0 else "")
        print(f"  {r['query_id']:<45} {h5:>6.2f} {m5:>7.2f} {delta:>+7.2f}{flag}")

    h_hard_imp = sum(1 for r in hard_rows if recall_at_k(r["rel"],r["m4"],5) > recall_at_k(r["rel"],r["hyb"],5))
    h_hard_worse = sum(1 for r in hard_rows if recall_at_k(r["rel"],r["m4"],5) < recall_at_k(r["rel"],r["hyb"],5))
    print(f"\n  Hard queries: CE improved R@5 in {h_hard_imp}, worsened in {h_hard_worse}, same in {len(hard_rows)-h_hard_imp-h_hard_worse}")
else:
    print("  No hard queries found — check difficulty labels in JSON.")

print("\nEvaluation complete.")
