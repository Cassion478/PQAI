import json
import os
from collections import defaultdict

def run_failure_analysis():
    print("--- Phase 4 Failure Analysis ---")
    if not os.path.exists("evaluation/data/rag_eval_results.json"):
        print("No evaluation results found.")
        return

    with open("evaluation/data/rag_eval_results.json", "r", encoding="utf-8") as f:
        results = json.load(f)

    # Metrics
    metrics = {
        "LLM Only": defaultdict(list),
        "Standard RAG": defaultdict(list),
        "Full PQAI": defaultdict(list)
    }

    failures = []
    
    for qid, data in results.items():
        if data.get("status") != "COMPLETED":
            continue

        q = data
        # LLM Only
        eval_llm = q.get("eval_a", {})
        metrics["LLM Only"]["correctness"].append(eval_llm.get("correctness", 0))
        metrics["LLM Only"]["faithfulness"].append(eval_llm.get("faithfulness", 0))
        metrics["LLM Only"]["hallucination"].append(eval_llm.get("hallucination", False))
        metrics["LLM Only"]["abstention"].append(eval_llm.get("abstention_correct", False))

        # Standard RAG
        eval_std = q.get("eval_b", {})
        metrics["Standard RAG"]["correctness"].append(eval_std.get("correctness", 0))
        metrics["Standard RAG"]["faithfulness"].append(eval_std.get("faithfulness", 0))
        metrics["Standard RAG"]["hallucination"].append(eval_std.get("hallucination", False))
        metrics["Standard RAG"]["abstention"].append(eval_std.get("abstention_correct", False))

        # Full PQAI
        eval_full = q.get("eval_c", {})
        metrics["Full PQAI"]["correctness"].append(eval_full.get("correctness", 0))
        metrics["Full PQAI"]["faithfulness"].append(eval_full.get("faithfulness", 0))
        metrics["Full PQAI"]["hallucination"].append(eval_full.get("hallucination", False))
        metrics["Full PQAI"]["abstention"].append(eval_full.get("abstention_correct", False))

        # Failure capture
        if eval_full.get("correctness", 0) < 3 and q.get("answerable"):
            failures.append({
                "id": q["question_id"],
                "category": q["category"],
                "expected": q["expected_answer"],
                "generated": q.get("c_ans", ""),
                "reason": eval_full.get("reason", "")
            })

    print("\n--- Ablation Results ---")
    for pipeline, m in metrics.items():
        print(f"\n{pipeline}:")
        if not m['correctness']:
            print("  No completed evaluations.")
            continue
        print(f"  Avg Correctness: {sum(m['correctness'])/len(m['correctness']):.2f} / 4")
        print(f"  Avg Faithfulness: {sum(m['faithfulness'])/len(m['faithfulness']):.2f} / 4")
        print(f"  Hallucination Rate: {sum(m['hallucination'])/len(m['hallucination']):.2f}")
        print(f"  Abstention Rate: {sum(m['abstention'])/len(m['abstention']):.2f}")

    print(f"\n--- Failure Analysis ({len(failures)} major failures) ---")
    for f in failures[:5]:
        print(f"[{f['category']}] ID: {f['id']}")
        print(f"  Expected: {f['expected']}")
        print(f"  Generated: {f['generated']}")
        print(f"  Judge Reason: {f['reason']}\\n")

if __name__ == "__main__":
    run_failure_analysis()
