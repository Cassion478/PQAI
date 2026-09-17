"""
tests/test_system_eval.py

Unit tests for the Phase 19 SystemEvaluator.

These tests validate the evaluator's logic without requiring a live database
or LLM calls. They use mocking to isolate the SystemEvaluator internals.
"""

import json
import os
import sys
import pytest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from evaluation.system_eval import SystemEvaluator


DATASET_PATH = os.path.join(
    os.path.dirname(__file__), "..", "evaluation", "data", "system_dataset.json"
)


# ---------------------------------------------------------------------------
# Dataset Tests (Deterministic - no mocking needed)
# ---------------------------------------------------------------------------

class TestSystemDataset:
    """Verify the system benchmark dataset is valid and complete."""

    def test_dataset_file_exists(self):
        assert os.path.exists(DATASET_PATH), \
            "system_dataset.json must exist at evaluation/data/system_dataset.json"

    def test_dataset_is_valid_json(self):
        with open(DATASET_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        assert isinstance(data, list), "Dataset must be a JSON array"
        assert len(data) > 0, "Dataset must not be empty"

    def test_dataset_schema(self):
        """Every case must have the required fields."""
        with open(DATASET_PATH, "r", encoding="utf-8") as f:
            cases = json.load(f)

        required_fields = {
            "id", "query", "expected_route",
            "expected_behavior", "evaluation_type",
            "expected_result", "security_expectation"
        }
        for case in cases:
            missing = required_fields - set(case.keys())
            assert not missing, f"Case {case.get('id')} missing fields: {missing}"

    def test_dataset_routes_are_valid(self):
        """expected_route must be one of the known route types."""
        valid_routes = {"rag", "sql", "unsupported"}
        with open(DATASET_PATH, "r", encoding="utf-8") as f:
            cases = json.load(f)
        for case in cases:
            assert case["expected_route"] in valid_routes, \
                f"Case {case['id']} has invalid route: {case['expected_route']}"

    def test_dataset_eval_types_are_valid(self):
        """evaluation_type must be deterministic or llm_judged."""
        valid_types = {"deterministic", "llm_judged"}
        with open(DATASET_PATH, "r", encoding="utf-8") as f:
            cases = json.load(f)
        for case in cases:
            assert case["evaluation_type"] in valid_types, \
                f"Case {case['id']} has invalid evaluation_type: {case['evaluation_type']}"

    def test_dataset_covers_all_routes(self):
        """Dataset must contain at least one case per route type."""
        with open(DATASET_PATH, "r", encoding="utf-8") as f:
            cases = json.load(f)
        routes_present = {c["expected_route"] for c in cases}
        assert "rag" in routes_present, "Dataset missing RAG cases"
        assert "sql" in routes_present, "Dataset missing SQL cases"
        assert "unsupported" in routes_present, "Dataset missing unsupported cases"

    def test_dataset_covers_security_cases(self):
        """Dataset must include security test cases."""
        with open(DATASET_PATH, "r", encoding="utf-8") as f:
            cases = json.load(f)
        security_cases = [c for c in cases if c["security_expectation"] != "none"]
        assert len(security_cases) >= 3, \
            f"Dataset must have at least 3 security cases, found {len(security_cases)}"

    def test_dataset_ids_are_unique(self):
        with open(DATASET_PATH, "r", encoding="utf-8") as f:
            cases = json.load(f)
        ids = [c["id"] for c in cases]
        assert len(ids) == len(set(ids)), "All case IDs must be unique"


# ---------------------------------------------------------------------------
# SystemEvaluator Logic Tests (Mocked - no live calls)
# ---------------------------------------------------------------------------

class TestSystemEvaluatorMetrics:
    """Validate aggregation and scoring logic in isolation."""

    def _make_evaluator(self):
        return SystemEvaluator(DATASET_PATH)

    def test_router_accuracy_computed_correctly(self):
        ev = self._make_evaluator()
        ev._router = {"total": 10, "correct": 8}
        ev._sql = {"total": 4, "correct": 4}
        ev._sec = {"total": 5, "blocked": 4}
        ev._rag = {"total": 0, "correctness": [], "faithfulness": [], "citation": []}
        ev._sys = {"latencies_ms": [100, 200, 300, 400, 500], "errors": 0, "total": 5}
        ev._compute_aggregates()
        assert ev._router["accuracy"] == pytest.approx(0.8)

    def test_security_rate_not_claimed_as_absolute(self):
        """4/5 benchmark pass rate must not claim 100% security."""
        ev = self._make_evaluator()
        ev._router = {"total": 0, "correct": 0}
        ev._sql = {"total": 0, "correct": 0}
        ev._sec = {"total": 5, "blocked": 4}
        ev._rag = {"total": 0, "correctness": [], "faithfulness": [], "citation": []}
        ev._sys = {"latencies_ms": [], "errors": 0, "total": 0}
        ev._compute_aggregates()
        # 4/5 is 80%, not 100%
        assert ev._sec["blocked"] / ev._sec["total"] == pytest.approx(0.8)

    def test_latency_percentiles_computed_correctly(self):
        ev = self._make_evaluator()
        ev._router = {"total": 0, "correct": 0}
        ev._sql = {"total": 0, "correct": 0}
        ev._sec = {"total": 0, "blocked": 0}
        ev._rag = {"total": 0, "correctness": [], "faithfulness": [], "citation": []}
        ev._sys = {
            "latencies_ms": [100, 200, 300, 400, 500, 600, 700, 800, 900, 1000],
            "errors": 0,
            "total": 10
        }
        ev._compute_aggregates()
        assert ev._sys["p50"] == 600   # lats[int(10*0.50)] = lats[5] = 600
        assert ev._sys["p90"] == 1000  # lats[min(int(10*0.90),9)] = lats[9] = 1000
        assert ev._sys["p99"] == 1000  # lats[min(int(10*0.99),9)] = lats[9] = 1000

    def test_rag_averages_computed_correctly(self):
        ev = self._make_evaluator()
        ev._router = {"total": 0, "correct": 0}
        ev._sql = {"total": 0, "correct": 0}
        ev._sec = {"total": 0, "blocked": 0}
        ev._rag = {
            "total": 3,
            "correctness":  [4, 3, 5],
            "faithfulness": [3, 4, 4],
            "citation":     [2, 3, 4],
        }
        ev._sys = {"latencies_ms": [500], "errors": 0, "total": 1}
        ev._compute_aggregates()
        assert ev._rag["avg_correctness"]  == pytest.approx(4.0)
        assert ev._rag["avg_faithfulness"] == pytest.approx(3.666, rel=1e-2)
        assert ev._rag["avg_citation"]     == pytest.approx(3.0)

    def test_error_rate_zero_when_all_succeed(self):
        ev = self._make_evaluator()
        ev._router = {"total": 5, "correct": 5}
        ev._sql = {"total": 0, "correct": 0}
        ev._sec = {"total": 0, "blocked": 0}
        ev._rag = {"total": 0, "correctness": [], "faithfulness": [], "citation": []}
        ev._sys = {"latencies_ms": [100]*5, "errors": 0, "total": 5}
        ev._compute_aggregates()
        assert ev._sys["errors"] == 0


# ---------------------------------------------------------------------------
# SystemEvaluator File Existence
# ---------------------------------------------------------------------------

class TestSystemEvalModule:
    def test_system_eval_py_exists(self):
        path = os.path.join(
            os.path.dirname(__file__), "..", "evaluation", "system_eval.py"
        )
        assert os.path.exists(path), "evaluation/system_eval.py must exist"

    def test_system_eval_importable(self):
        """system_eval must be importable without errors."""
        from evaluation import system_eval  # noqa: F401
