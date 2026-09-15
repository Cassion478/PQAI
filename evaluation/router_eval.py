"""
Router Benchmark Evaluation Framework for Phase 15.
Evaluates QueryRouter accuracy, per-route Precision/Recall/F1, deterministic vs LLM fallback rates,
latency metrics, and failure taxonomy across the fixed 30-case router dataset.
"""

import os
import sys
import json
import time
import logging
from typing import Dict, List, Any

# Ensure project root is in sys.path
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from generation.router import QueryRouter, RouteType
from generation.llm_service import LLMService

logger = logging.getLogger("evaluation.router")


class RouterEvaluator:
    """
    Evaluator for QueryRouter over fixed router_dataset.json.
    """

    def __init__(self, dataset_path: str = None, llm_service: LLMService = None):
        if dataset_path is None:
            dataset_path = os.path.join(project_root, "evaluation", "data", "router_dataset.json")

        self.dataset_path = dataset_path
        self.dataset = self._load_dataset()
        self.llm_service = llm_service or LLMService()
        self.router = QueryRouter(self.llm_service)

    def _load_dataset(self) -> List[Dict[str, Any]]:
        if not os.path.exists(self.dataset_path):
            raise FileNotFoundError(f"Router evaluation dataset not found at {self.dataset_path}")
        with open(self.dataset_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list) or len(data) == 0:
            raise ValueError("Router dataset must be a non-empty list of test cases")
        return data

    def calculate_metrics(self, cases_results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Computes overall accuracy, precision, recall, F1 per route, fallback rates, and latencies.
        """
        total = len(cases_results)
        correct = sum(1 for c in cases_results if c["is_correct"])
        accuracy_pct = round((correct / total) * 100.0, 2) if total > 0 else 0.0

        # Route-level confusion matrix stats
        routes = ["sql", "rag", "unsupported"]
        route_stats = {r: {"tp": 0, "fp": 0, "fn": 0} for r in routes}
        
        det_count = 0
        llm_count = 0
        llm_error_count = 0
        latencies = []

        for c in cases_results:
            exp = c["expected_route"]
            act = c["actual_route"]
            source = c["classification_source"]
            latencies.append(c["latency_ms"])

            if source == "deterministic":
                det_count += 1
            elif source == "llm_fallback":
                llm_count += 1
            elif source == "llm_fallback_error":
                llm_error_count += 1

            if exp == act:
                route_stats[exp]["tp"] += 1
            else:
                route_stats[act]["fp"] += 1
                route_stats[exp]["fn"] += 1

        route_metrics = {}
        for r in routes:
            tp = route_stats[r]["tp"]
            fp = route_stats[r]["fp"]
            fn = route_stats[r]["fn"]

            precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
            recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
            f1 = (2 * precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0

            route_metrics[r] = {
                "precision": round(precision, 4),
                "recall": round(recall, 4),
                "f1": round(f1, 4),
                "true_positives": tp,
                "false_positives": fp,
                "false_negatives": fn
            }

        avg_latency_ms = round(sum(latencies) / total, 2) if total > 0 else 0.0

        return {
            "total_cases": total,
            "correct_cases": correct,
            "incorrect_cases": total - correct,
            "overall_accuracy_pct": accuracy_pct,
            "deterministic_count": det_count,
            "deterministic_rate_pct": round((det_count / total) * 100.0, 2),
            "llm_fallback_count": llm_count,
            "llm_fallback_rate_pct": round((llm_count / total) * 100.0, 2),
            "llm_error_count": llm_error_count,
            "avg_latency_ms": avg_latency_ms,
            "route_metrics": route_metrics
        }

    def evaluate(self) -> Dict[str, Any]:
        """
        Runs evaluation across all 30 router dataset test cases.
        """
        cases_results = []

        for item in self.dataset:
            case_id = item["id"]
            question = item["question"]
            exp_route = item["expected_route"]
            difficulty = item["difficulty"]

            t0 = time.time()
            decision = self.router.classify(question)
            t1 = time.time()
            latency_ms = round((t1 - t0) * 1000.0, 2)

            act_route = decision.route.value
            is_correct = (act_route == exp_route)

            cases_results.append({
                "id": case_id,
                "question": question,
                "expected_route": exp_route,
                "actual_route": act_route,
                "is_correct": is_correct,
                "confidence": decision.confidence,
                "reasoning": decision.reasoning,
                "intent": decision.intent,
                "classification_source": decision.classification_source,
                "difficulty": difficulty,
                "latency_ms": latency_ms
            })

        metrics = self.calculate_metrics(cases_results)
        metrics["cases"] = cases_results
        return metrics


if __name__ == "__main__":
    evaluator = RouterEvaluator()
    summary = evaluator.evaluate()
    print("=" * 60)
    print("PQAI Phase 15 Router Evaluation Summary")
    print("=" * 60)
    print(f"Total Cases: {summary['total_cases']}")
    print(f"Correct Cases: {summary['correct_cases']}")
    print(f"Incorrect Cases: {summary['incorrect_cases']}")
    print(f"Overall Accuracy: {summary['overall_accuracy_pct']}%")
    print(f"Deterministic Classification Rate: {summary['deterministic_rate_pct']}% ({summary['deterministic_count']}/{summary['total_cases']})")
    print(f"LLM Fallback Rate: {summary['llm_fallback_rate_pct']}% ({summary['llm_fallback_count']}/{summary['total_cases']})")
    print(f"LLM Error Count: {summary['llm_error_count']}")
    print(f"Average Latency: {summary['avg_latency_ms']} ms")
    print("-" * 60)
    print("Per-Route Metrics:")
    for route, m in summary["route_metrics"].items():
        print(f"  [{route.upper()}] P: {m['precision']} | R: {m['recall']} | F1: {m['f1']} (TP:{m['true_positives']}, FP:{m['false_positives']}, FN:{m['false_negatives']})")
    print("=" * 60)
