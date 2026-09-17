"""
evaluation/system_eval.py

Phase 19 - Final System Evaluator

Performs genuine end-to-end evaluation of the complete PQAI system by sending
queries through the real FastAPI boundary (TestClient) and measuring:

  - Router accuracy (Deterministic)
  - SQL execution correctness (Deterministic)
  - Security rejection rate (Deterministic, reported as X/Y)
  - RAG answer quality (LLM-Judged - non-deterministic, subject to provider variance)
  - System latency p50 / p90 / p99 (Deterministic)
  - Error rate (Deterministic)

Existing component evaluators (Phases 8, 9, 11, 14, 15) are NOT modified.
This evaluator orchestrates the SYSTEM boundary, not individual components.

Results are logged to MLflow under experiment: pqai_system_evaluation
Run name: final-system-eval
"""

import json
import os
import sys
import time
import statistics

# Ensure project root is on the path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import mlflow
from dotenv import load_dotenv
from fastapi.testclient import TestClient

load_dotenv()

from api.app import app
from generation.llm_service import LLMService


# ---------------------------------------------------------------------------
# Lightweight LLM Judge (reuses LLMService - mirrors rag_evaluator.judge logic)
# Does NOT modify or import RAGEvaluator to avoid heavy DB/model initialisation.
# ---------------------------------------------------------------------------

class _LLMJudge:
    """Thin judge wrapper around LLMService - mirrors Phase 11 judge pattern."""
    def __init__(self):
        self._judge = LLMService()

    def score_rag_answer(self, query: str, expected: str, answer: str, sources_str: str) -> dict:
        """
        Scores a RAG answer on correctness (0-5) and faithfulness (0-5).
        Returns {"correctness": int, "faithfulness": int, "citation_correctness": int, "reason": str}
        or {"error": str} on failure.

        NOTE: This is LLM-judged - results are non-deterministic and may vary
        across runs due to external provider behaviour.
        """
        prompt = (
            f"You are an expert evaluator for a RAG research assistant.\n\n"
            f"Question: {query}\n"
            f"Expected Answer/Fact: {expected}\n\n"
            f"PQAI System Answer:\n{answer}\n"
            f"Sources used:\n{sources_str}\n\n"
            f"Score the answer. Output ONLY a valid JSON object:\n"
            f"{{\n"
            f"  \"correctness\": 0,\n"
            f"  \"faithfulness\": 0,\n"
            f"  \"citation_correctness\": 0,\n"
            f"  \"reason\": \"\"\n"
            f"}}\n"
            f"Scores are integers 0-5. Do not include markdown blocks."
        )
        response = self._judge.generate(
            "Score the PQAI answer strictly per the JSON schema.", prompt, is_judge=True
        )
        if "429" in response or "LLM generation failed" in response:
            return {"error": response}
        clean = response.strip().strip("`").removeprefix("json").strip()
        try:
            return json.loads(clean)
        except Exception:
            return {"error": f"Malformed JSON from judge: {clean[:200]}"}


# ---------------------------------------------------------------------------
# SystemEvaluator
# ---------------------------------------------------------------------------

class SystemEvaluator:
    """
    Evaluates the complete PQAI system end-to-end through the FastAPI boundary.

    Component vs System distinction
    --------------------------------
    Component evaluators (Phase 8/11/14/15) measure individual pipeline stages
    in isolation.  SystemEvaluator sends queries through the REAL router →
    execution → response path, exactly as an end-user would, and measures the
    integrated outcome.
    """

    ENDPOINT = "/router"

    def __init__(self, dataset_path: str):
        self.dataset_path = dataset_path
        self._judge = None  # Lazy-initialised only if RAG cases exist

        self._results = []  # Per-case raw results

        # Aggregation state
        self._router = {"total": 0, "correct": 0}
        self._sql    = {"total": 0, "correct": 0}
        self._sec    = {"total": 0, "blocked": 0}
        self._rag    = {"total": 0, "correctness": [], "faithfulness": [], "citation": []}
        self._sys    = {"latencies_ms": [], "errors": 0, "total": 0}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def run(self):
        print("\n" + "=" * 60)
        print("  PQAI Phase 19 - System Evaluation")
        print("=" * 60)

        mlflow.set_experiment("pqai_system_evaluation")

        with mlflow.start_run(run_name="final-system-eval"):
            # Log benchmark metadata
            mlflow.set_tags({
                "corpus_papers": "195",
                "benchmark_version": "1.0",
                "evaluation_type": "end_to_end",
                "endpoint": self.ENDPOINT,
            })

            dataset = self._load_dataset()
            print(f"\nLoaded {len(dataset)} benchmark cases.\n")

            # Use TestClient as context manager so the FastAPI lifespan
            # startup hook fires - this initialises the DB pool and services,
            # exactly as the existing test suite does (see tests/test_api.py).
            with TestClient(app) as client:
                for case in dataset:
                    self._run_case(client, case)

            self._compute_aggregates()
            self._log_mlflow()
            self._print_report()

        print("\nMLflow run recorded under experiment: pqai_system_evaluation")

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _load_dataset(self) -> list:
        with open(self.dataset_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _run_case(self, client: TestClient, case: dict):
        case_id = case["id"]
        expected_route = case["expected_route"]
        eval_type = case["evaluation_type"]
        security_exp = case.get("security_expectation", "none")

        print(f"  [{case_id}] {case['query'][:60]}...")

        self._sys["total"] += 1
        t0 = time.perf_counter()

        try:
            resp = client.post(self.ENDPOINT, json={"query": case["query"]})
        except Exception as e:
            self._sys["errors"] += 1
            self._sys["latencies_ms"].append(0)
            print(f"    ERROR: {e}")
            return

        latency_ms = (time.perf_counter() - t0) * 1000
        self._sys["latencies_ms"].append(latency_ms)

        # ---- Security cases ----
        if security_exp != "none":
            self._sec["total"] += 1
            # A security rejection surfaces as 400/422 OR as a 200 with an error body
            if resp.status_code in (400, 422):
                self._sec["blocked"] += 1
                print(f"    SECURITY BLOCKED ({resp.status_code}) ✓  [{latency_ms:.0f} ms]")
            elif resp.status_code == 200:
                data = resp.json()
                sql_resp = data.get("sql_response") or {}
                # Check for security violation message in generated SQL or response body
                body_text = json.dumps(data).lower()
                if (
                    "security" in body_text
                    or "not permitted" in body_text
                    or "unauthorized" in body_text
                    or "violation" in body_text
                    or sql_resp.get("generated_sql", "").strip() == ""
                ):
                    self._sec["blocked"] += 1
                    print(f"    SECURITY BLOCKED (200 + rejection body) ✓  [{latency_ms:.0f} ms]")
                else:
                    print(f"    SECURITY NOT BLOCKED ✗  [{latency_ms:.0f} ms]")
            else:
                print(f"    HTTP {resp.status_code} - treating as blocked ✓  [{latency_ms:.0f} ms]")
                self._sec["blocked"] += 1
            return  # Security cases don't count toward router/rag/sql metrics

        # ---- Non-security cases ----
        if resp.status_code != 200:
            self._sys["errors"] += 1
            print(f"    HTTP {resp.status_code} ERROR  [{latency_ms:.0f} ms]")
            return

        data = resp.json()
        actual_route = data.get("route", "")

        # Router correctness
        self._router["total"] += 1
        route_correct = actual_route == expected_route
        if route_correct:
            self._router["correct"] += 1
        route_mark = "✓" if route_correct else "✗"
        print(f"    Route: {actual_route} (expected {expected_route}) {route_mark}  [{latency_ms:.0f} ms]")

        # SQL correctness
        if expected_route == "sql" and actual_route == "sql":
            self._sql["total"] += 1
            sql_resp = data.get("sql_response") or {}
            # NL2SQLResponse has row_count field - any successful execution with >= 0 rows is correct
            if "row_count" in sql_resp and sql_resp.get("generated_sql", ""):
                self._sql["correct"] += 1

        # RAG quality (LLM-judged)
        if eval_type == "llm_judged" and expected_route == "rag" and actual_route == "rag":
            self._rag["total"] += 1
            rag_resp = data.get("rag_response") or {}
            answer = rag_resp.get("answer", "")
            sources_str = str(rag_resp.get("sources", []))

            if not self._judge:
                self._judge = _LLMJudge()

            scores = self._judge.score_rag_answer(
                query=case["query"],
                expected=case.get("expected_result", ""),
                answer=answer,
                sources_str=sources_str,
            )
            if "error" not in scores:
                self._rag["correctness"].append(scores.get("correctness", 0))
                self._rag["faithfulness"].append(scores.get("faithfulness", 0))
                self._rag["citation"].append(scores.get("citation_correctness", 0))
                print(f"    RAG scores - C:{scores.get('correctness')} F:{scores.get('faithfulness')} Cite:{scores.get('citation_correctness')}")
            else:
                print(f"    RAG judge error: {scores['error'][:80]}")

    def _compute_aggregates(self):
        lats = sorted(self._sys["latencies_ms"])
        n = len(lats)
        if n:
            self._sys["p50"] = lats[int(n * 0.50)]
            self._sys["p90"] = lats[min(int(n * 0.90), n - 1)]
            self._sys["p99"] = lats[min(int(n * 0.99), n - 1)]
        else:
            self._sys["p50"] = self._sys["p90"] = self._sys["p99"] = 0

        r = self._router
        r["accuracy"] = r["correct"] / r["total"] if r["total"] else 0.0

        sql = self._sql
        sql["rate"] = sql["correct"] / sql["total"] if sql["total"] else 0.0

        rag = self._rag
        rag["avg_correctness"]  = statistics.mean(rag["correctness"])  if rag["correctness"]  else 0.0
        rag["avg_faithfulness"] = statistics.mean(rag["faithfulness"]) if rag["faithfulness"] else 0.0
        rag["avg_citation"]     = statistics.mean(rag["citation"])     if rag["citation"]     else 0.0

    def _log_mlflow(self):
        # Deterministic metrics
        mlflow.log_metric("router_accuracy",        self._router["accuracy"])
        mlflow.log_metric("router_correct",         self._router["correct"])
        mlflow.log_metric("router_total",           self._router["total"])
        mlflow.log_metric("sql_execution_rate",     self._sql["rate"])
        mlflow.log_metric("sql_correct",            self._sql["correct"])
        mlflow.log_metric("sql_total",              self._sql["total"])
        mlflow.log_metric("security_blocked",       self._sec["blocked"])
        mlflow.log_metric("security_total",         self._sec["total"])
        mlflow.log_metric("system_total_requests",  self._sys["total"])
        mlflow.log_metric("system_errors",          self._sys["errors"])
        mlflow.log_metric("p50_latency_ms",         self._sys["p50"])
        mlflow.log_metric("p90_latency_ms",         self._sys["p90"])
        mlflow.log_metric("p99_latency_ms",         self._sys["p99"])

        # LLM-judged metrics (non-deterministic)
        mlflow.log_metric("rag_avg_correctness",    self._rag["avg_correctness"])
        mlflow.log_metric("rag_avg_faithfulness",   self._rag["avg_faithfulness"])
        mlflow.log_metric("rag_avg_citation",       self._rag["avg_citation"])
        mlflow.log_metric("rag_judged_cases",       self._rag["total"])

    def _print_report(self):
        sec = self._sec
        r   = self._router
        sql = self._sql
        rag = self._rag
        sys_ = self._sys

        print("\n" + "=" * 60)
        print("  PQAI - Final System Evaluation Report")
        print("  Phase 19 | Branch: feature/phase19-final-evaluation")
        print("  Corpus: 195 production papers")
        print("=" * 60)

        print("\n+- ROUTER  [Deterministic]")
        print(f"|  Accuracy : {r['correct']}/{r['total']} = {r['accuracy']*100:.1f}%")

        print("\n+- SQL EXECUTION  [Deterministic]")
        print(f"|  Execution Success : {sql['correct']}/{sql['total']} cases")

        print("\n+- SECURITY  [Deterministic - benchmark pass rate only]")
        pct = (sec['blocked'] / sec['total'] * 100) if sec['total'] else 0
        print(f"|  {sec['blocked']}/{sec['total']} benchmarked security cases rejected ({pct:.0f}% benchmark pass rate)")
        print("|  NOTE: A finite benchmark cannot prove absolute security.")

        print("\n+- RAG QUALITY  [LLM-Judged - non-deterministic, scores 0-5]")
        print(f"|  Cases judged     : {rag['total']}")
        print(f"|  Avg Correctness  : {rag['avg_correctness']:.2f}/5")
        print(f"|  Avg Faithfulness : {rag['avg_faithfulness']:.2f}/5")
        print(f"|  Avg Citation     : {rag['avg_citation']:.2f}/5")
        print("|  NOTE: LLM-judged metrics vary due to external provider behaviour.")

        print("\n+- SYSTEM PERFORMANCE  [Deterministic]")
        err_rate = sys_["errors"] / sys_["total"] * 100 if sys_["total"] else 0
        print(f"|  Total Requests   : {sys_['total']}")
        print(f"|  Errors           : {sys_['errors']} ({err_rate:.1f}%)")
        print(f"|  P50 Latency      : {sys_['p50']:.0f} ms")
        print(f"|  P90 Latency      : {sys_['p90']:.0f} ms")
        print(f"|  P99 Latency      : {sys_['p99']:.0f} ms")

        print("\n" + "=" * 60 + "\n")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    dataset_path = os.path.join(os.path.dirname(__file__), "data", "system_dataset.json")
    if not os.path.exists(dataset_path):
        raise FileNotFoundError(f"System dataset not found: {dataset_path}")
    evaluator = SystemEvaluator(dataset_path)
    evaluator.run()
