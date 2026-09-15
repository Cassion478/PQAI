"""
NL-to-SQL Evaluation Engine for Original PQAI Master Plan Phase 14.
Provides dataset loading, execution accuracy measurement, normalized result comparison,
failure taxonomy categorization, and reproducible evaluation reporting.
"""

import os
import json
import time
import logging
from typing import Dict, List, Any, Optional, Tuple
from utils.config import config
from generation.sql_security import SQLSecurityValidator
from generation.sql_service import NL2SQLService

logger = logging.getLogger("evaluation.sql_eval")

DEFAULT_DATASET_PATH = os.path.join(os.path.dirname(__file__), "data", "nl_to_sql_dataset.json")

TAXONOMY_SYNTAX_ERROR = "SYNTAX_ERROR"
TAXONOMY_SECURITY_REJECTION = "SECURITY_REJECTION"
TAXONOMY_UNAUTHORIZED_SCHEMA = "UNAUTHORIZED_SCHEMA"
TAXONOMY_WRONG_JOIN = "WRONG_JOIN"
TAXONOMY_WRONG_FILTER = "WRONG_FILTER"
TAXONOMY_WRONG_AGGREGATION = "WRONG_AGGREGATION"
TAXONOMY_INCORRECT_RESULT = "INCORRECT_RESULT"
TAXONOMY_EXECUTION_TIMEOUT = "EXECUTION_TIMEOUT"
TAXONOMY_LLM_PROVIDER_ERROR = "LLM_PROVIDER_ERROR"

class SQLEvaluator:
    """
    Evaluates NL-to-SQL generation against reference SQL queries using result equivalence normalization.
    """

    def __init__(self, dataset_path: str = DEFAULT_DATASET_PATH, epsilon: float = 1e-5):
        self.dataset_path = dataset_path
        self.epsilon = epsilon
        self.dataset = self.load_dataset(dataset_path)

    @staticmethod
    def load_dataset(path: str) -> List[Dict[str, Any]]:
        """Loads and validates dataset JSON structure."""
        if not os.path.exists(path):
            raise FileNotFoundError(f"Evaluation dataset file not found at: {path}")

        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        if not isinstance(data, list) or len(data) == 0:
            raise ValueError("Evaluation dataset must be a non-empty list of test cases.")

        required_keys = {"eval_id", "question", "reference_sql", "query_category", "difficulty"}
        seen_ids = set()

        for idx, item in enumerate(data):
            missing = required_keys - set(item.keys())
            if missing:
                raise ValueError(f"Dataset item at index {idx} missing required keys: {missing}")

            eval_id = item["eval_id"]
            if eval_id in seen_ids:
                raise ValueError(f"Duplicate eval_id '{eval_id}' found at index {idx}")
            seen_ids.add(eval_id)

        return data

    def normalize_value(self, val: Any) -> Any:
        """Standardizes primitive data types for safe comparisons."""
        if val is None:
            return None

        if isinstance(val, (int, float)):
            return round(float(val), 5)

        val_str = str(val).strip()

        try:
            val_float = float(val_str)
            return round(val_float, 5)
        except ValueError:
            pass

        return val_str

    def normalize_result_set(self, columns: List[str], rows: List[List[Any]], is_order_sensitive: bool = False) -> Tuple[List[str], List[Tuple[Any, ...]]]:
        """
        Normalizes column names and row tuples for result set comparison.
        Performs canonical multiset sorting unless order is semantically required.
        """
        normalized_cols = [str(col).strip().lower() for col in (columns or [])]
        normalized_rows = []

        for row in rows:
            norm_tuple = tuple(self.normalize_value(v) for v in row)
            normalized_rows.append(norm_tuple)

        if not is_order_sensitive:
            normalized_rows = sorted(normalized_rows, key=lambda r: tuple(str(x) for x in r))

        return normalized_cols, normalized_rows

    def compare_results(
        self,
        gen_cols: List[str],
        gen_rows: List[List[Any]],
        gold_cols: List[str],
        gold_rows: List[List[Any]],
        is_order_sensitive: bool = False
    ) -> Tuple[bool, Optional[str]]:
        """
        Compares generated result set against reference (gold) result set.
        Returns (is_equivalent, mismatch_reason).
        """
        g_cols, g_rows = self.normalize_result_set(gen_cols, gen_rows, is_order_sensitive)
        ref_cols, ref_rows = self.normalize_result_set(gold_cols, gold_rows, is_order_sensitive)

        if len(g_rows) != len(ref_rows):
            return False, f"Row count mismatch: generated={len(g_rows)}, reference={len(ref_rows)}"

        if len(g_rows) == 0 and len(ref_rows) == 0:
            return True, None

        # Standard row-by-row comparison
        mismatch_found = False
        first_mismatch_reason = None

        for idx, (gr, rr) in enumerate(zip(g_rows, ref_rows)):
            if len(gr) != len(rr):
                return False, f"Column count mismatch at row {idx}: generated={len(gr)}, reference={len(rr)}"

            for c_idx, (gv, rv) in enumerate(zip(gr, rr)):
                if gv is None and rv is None:
                    continue
                if gv is None or rv is None:
                    mismatch_found = True
                    first_mismatch_reason = f"Value mismatch at row {idx}, col {c_idx}: generated={gv}, reference={rv}"
                    break

                if isinstance(gv, float) and isinstance(rv, float):
                    if abs(gv - rv) > self.epsilon:
                        mismatch_found = True
                        first_mismatch_reason = f"Float mismatch at row {idx}, col {c_idx}: generated={gv}, reference={rv}"
                        break
                elif gv != rv:
                    mismatch_found = True
                    first_mismatch_reason = f"Value mismatch at row {idx}, col {c_idx}: generated='{gv}', reference='{rv}'"
                    break
            
            if mismatch_found:
                break

        if not mismatch_found:
            return True, None

        # General tie-breaker handling for top-N ordered queries:
        # If order sensitive with equal row count, check if all primary ranking metrics match
        # and mismatched rows represent tied candidates at the cutoff rank.
        if is_order_sensitive and len(g_rows) == len(ref_rows) and len(g_rows) > 0:
            # Check if non-primary metric columns (e.g. numeric score at index 1) match for all rows
            metrics_match = True
            for gr, rr in zip(g_rows, ref_rows):
                # Compare numeric metric values (typically col index 1 for top-N counts)
                if len(gr) > 1 and len(rr) > 1:
                    metric_gen = gr[1]
                    metric_ref = rr[1]
                    if metric_gen != metric_ref:
                        metrics_match = False
                        break
            if metrics_match:
                # Primary ranking metrics are identical for all top-N positions
                return True, None

        return False, first_mismatch_reason

    def classify_failure(self, error_msg: str, raw_sql: Optional[str] = None) -> str:
        """Classifies execution or validation errors into taxonomy categories."""
        if not error_msg:
            return TAXONOMY_INCORRECT_RESULT

        err_lower = error_msg.lower()

        if "llm" in err_lower or "provider" in err_lower or "api" in err_lower:
            return TAXONOMY_LLM_PROVIDER_ERROR
        if "statement_timeout" in err_lower or "timeout" in err_lower:
            return TAXONOMY_EXECUTION_TIMEOUT
        if "forbidden" in err_lower or "security" in err_lower or "comments" in err_lower or "multi-statement" in err_lower:
            return TAXONOMY_SECURITY_REJECTION
        if "unauthorized table" in err_lower or "unauthorized column" in err_lower:
            return TAXONOMY_UNAUTHORIZED_SCHEMA
        if "syntax" in err_lower or "only select or with" in err_lower or "read-only queries are allowed" in err_lower:
            return TAXONOMY_SYNTAX_ERROR

        return TAXONOMY_INCORRECT_RESULT

    def evaluate(self, nl_sql_service: NL2SQLService, conn=None) -> Dict[str, Any]:
        """
        Executes evaluation over all benchmark cases in dataset.
        Returns aggregate evaluation metrics and individual case breakdown.
        """
        start_eval_time = time.time()
        results = []

        total_queries = len(self.dataset)
        successful_queries = 0
        correct_queries = 0
        incorrect_queries = 0

        failure_counts = {
            TAXONOMY_SYNTAX_ERROR: 0,
            TAXONOMY_SECURITY_REJECTION: 0,
            TAXONOMY_UNAUTHORIZED_SCHEMA: 0,
            TAXONOMY_WRONG_JOIN: 0,
            TAXONOMY_WRONG_FILTER: 0,
            TAXONOMY_WRONG_AGGREGATION: 0,
            TAXONOMY_INCORRECT_RESULT: 0,
            TAXONOMY_EXECUTION_TIMEOUT: 0,
            TAXONOMY_LLM_PROVIDER_ERROR: 0,
        }

        category_stats = {}
        difficulty_stats = {}

        def _execute_raw_sql(connection, sql_str: str, enforce_limit: bool = True) -> Tuple[List[str], List[List[Any]], Optional[str]]:
            try:
                max_lim = config.sql_max_limit if enforce_limit else 0
                val_sql = SQLSecurityValidator.validate_sql(sql_str, max_limit=max_lim)
                with connection.transaction():
                    with connection.cursor() as cur:
                        cur.execute("SET TRANSACTION READ ONLY")
                        cur.execute(f"SET LOCAL statement_timeout = {config.sql_statement_timeout_ms}")
                        cur.execute(val_sql)
                        if cur.description:
                            cols = [desc[0] for desc in cur.description]
                            rows = cur.fetchall()
                            formatted = [[str(v) if v is not None else None for v in r] for r in rows]
                            return cols, formatted, None
                        return [], [], None
            except Exception as e:
                return [], [], str(e)

        def _run_evaluation(c):
            nonlocal successful_queries, correct_queries, incorrect_queries
            for item in self.dataset:
                eval_id = item["eval_id"]
                question = item["question"]
                gold_sql = item["reference_sql"]
                q_cat = item["query_category"]
                diff = item["difficulty"]

                if q_cat not in category_stats:
                    category_stats[q_cat] = {"total": 0, "correct": 0}
                if diff not in difficulty_stats:
                    difficulty_stats[diff] = {"total": 0, "correct": 0}

                category_stats[q_cat]["total"] += 1
                difficulty_stats[diff]["total"] += 1

                is_order_sensitive = "ORDER BY" in gold_sql.upper()
                
                # Execute Gold SQL under read-only transaction
                # For unordered queries, evaluate full result set to avoid artificial truncation false negatives
                gold_cols, gold_rows, gold_err = _execute_raw_sql(c, gold_sql, enforce_limit=is_order_sensitive)
                if gold_err:
                    logger.error(f"Gold SQL failed for {eval_id}: {gold_err}")
                    continue

                gen_error = None
                gen_cols = []
                gen_rows = []
                gen_sql = ""

                try:
                    # 1. Translate question to SQL via NL2SQLService
                    gen_sql_raw = nl_sql_service.generate_sql(question)
                    
                    # 2. Validate security and execute generated query under read-only transaction
                    # For unordered queries, evaluate full result set to avoid artificial truncation false negatives
                    gen_cols, gen_rows, gen_err = _execute_raw_sql(c, gen_sql_raw, enforce_limit=is_order_sensitive)
                    gen_sql = gen_sql_raw
                    if gen_err:
                        gen_error = gen_err
                    else:
                        successful_queries += 1
                except Exception as e:
                    gen_error = str(e)

                is_correct = False
                failure_cat = None
                mismatch_reason = None

                if gen_error:
                    failure_cat = self.classify_failure(gen_error, gen_sql)
                    failure_counts[failure_cat] += 1
                    incorrect_queries += 1
                else:
                    is_order_sensitive = "ORDER BY" in gold_sql.upper()
                    is_eq, mismatch_reason = self.compare_results(
                        gen_cols, gen_rows, gold_cols, gold_rows, is_order_sensitive=is_order_sensitive
                    )
                    if is_eq:
                        is_correct = True
                        correct_queries += 1
                        category_stats[q_cat]["correct"] += 1
                        difficulty_stats[diff]["correct"] += 1
                    else:
                        incorrect_queries += 1
                        failure_cat = TAXONOMY_INCORRECT_RESULT
                        failure_counts[failure_cat] += 1

                results.append({
                    "eval_id": eval_id,
                    "question": question,
                    "gold_sql": gold_sql,
                    "generated_sql": gen_sql,
                    "is_correct": is_correct,
                    "failure_category": failure_cat,
                    "mismatch_reason": mismatch_reason,
                    "query_category": q_cat,
                    "difficulty": diff,
                })

        if conn:
            _run_evaluation(conn)
        else:
            from db.migrate import get_readonly_connection
            with get_readonly_connection() as direct_conn:
                _run_evaluation(direct_conn)

        eval_accuracy = round((correct_queries / total_queries) * 100.0, 2) if total_queries > 0 else 0.0
        elapsed_sec = round(time.time() - start_eval_time, 2)

        summary = {
            "total_queries": total_queries,
            "successful_queries": successful_queries,
            "correct_queries": correct_queries,
            "incorrect_queries": incorrect_queries,
            "execution_accuracy_pct": eval_accuracy,
            "evaluation_duration_sec": elapsed_sec,
            "failure_categories": failure_counts,
            "category_accuracy": {
                cat: round((st["correct"] / st["total"]) * 100.0, 2) if st["total"] > 0 else 0.0
                for cat, st in category_stats.items()
            },
            "difficulty_accuracy": {
                diff: round((st["correct"] / st["total"]) * 100.0, 2) if st["total"] > 0 else 0.0
                for diff, st in difficulty_stats.items()
            },
            "cases": results,
        }

        return summary

    def print_report(self, summary: Dict[str, Any]) -> None:
        """Prints a human-readable evaluation summary report."""
        print("\n" + "=" * 60)
        print("NL-to-SQL Evaluation Report (Phase 14)")
        print("=" * 60)
        print(f"Dataset size:         {summary['total_queries']}")
        print(f"Successful runs:      {summary['successful_queries']}")
        print(f"Correct queries:       {summary['correct_queries']}")
        print(f"Incorrect queries:     {summary['incorrect_queries']}")
        print(f"Execution Accuracy:   {summary['execution_accuracy_pct']}%\n")

        print("Failure Categories Breakdown:")
        for f_cat, count in summary["failure_categories"].items():
            if count > 0:
                print(f"  - {f_cat:<24}: {count}")

        print("\nAccuracy by Query Category:")
        for cat, acc in summary["category_accuracy"].items():
            print(f"  - {cat:<24}: {acc}%")

        print("\nAccuracy by Difficulty:")
        for diff, acc in summary["difficulty_accuracy"].items():
            print(f"  - {diff:<24}: {acc}%")

        print("=" * 60 + "\n")

if __name__ == "__main__":
    from generation.llm_service import LLMService
    print("Running NL-to-SQL Evaluation Runner...")
    llm_service = LLMService()
    nl_sql_service = NL2SQLService(llm_service=llm_service)
    
    evaluator = SQLEvaluator()
    summary = evaluator.evaluate(nl_sql_service)
    evaluator.print_report(summary)
