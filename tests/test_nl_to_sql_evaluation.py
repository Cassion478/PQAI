"""
Unit & Integration Tests for Phase 14 NL-to-SQL Evaluation Framework.
Tests dataset loading, result set normalization, result equivalence comparison,
failure taxonomy categorization, accuracy calculation, and gold query safety.
"""

import os
import pytest
from unittest.mock import MagicMock
from evaluation.sql_eval import (
    SQLEvaluator,
    TAXONOMY_SYNTAX_ERROR,
    TAXONOMY_SECURITY_REJECTION,
    TAXONOMY_UNAUTHORIZED_SCHEMA,
    TAXONOMY_EXECUTION_TIMEOUT,
    TAXONOMY_INCORRECT_RESULT,
    TAXONOMY_LLM_PROVIDER_ERROR,
)
from generation.sql_security import SQLSecurityValidator
from db.migrate import get_connection

class TestSQLEvaluatorDataset:

    def test_dataset_exists_and_loads(self):
        evaluator = SQLEvaluator()
        assert len(evaluator.dataset) >= 30

    def test_dataset_schema_integrity(self):
        evaluator = SQLEvaluator()
        valid_categories = {"single_table", "multi_table_join", "aggregation", "date_filter", "category_filter"}
        valid_difficulties = {"easy", "medium", "hard"}
        seen_ids = set()

        for item in evaluator.dataset:
            assert "eval_id" in item
            assert "question" in item
            assert "reference_sql" in item
            assert "query_category" in item
            assert "difficulty" in item

            assert item["eval_id"] not in seen_ids
            seen_ids.add(item["eval_id"])

            assert item["query_category"] in valid_categories
            assert item["difficulty"] in valid_difficulties
            assert len(item["question"].strip()) > 0
            assert len(item["reference_sql"].strip()) > 0

    def test_gold_queries_pass_security_and_execute(self):
        evaluator = SQLEvaluator()
        with get_connection() as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute("SET TRANSACTION READ ONLY")
                    for item in evaluator.dataset:
                        gold_sql = item["reference_sql"]
                        # 1. Must pass Phase 13 security boundary
                        validated_sql = SQLSecurityValidator.validate_sql(gold_sql)
                        assert isinstance(validated_sql, str)

                        # 2. Must execute without SQL errors
                        cur.execute(validated_sql)
                        cur.fetchall()

class TestSQLEvaluatorNormalizationAndComparison:

    @pytest.fixture
    def evaluator(self):
        return SQLEvaluator(epsilon=1e-5)

    def test_normalize_values(self, evaluator):
        assert evaluator.normalize_value(None) is None
        assert evaluator.normalize_value("  hello  ") == "hello"
        assert evaluator.normalize_value(10.123456) == 10.12346
        assert evaluator.normalize_value("10.123456") == 10.12346

    def test_row_order_insensitive_comparison(self, evaluator):
        cols1 = ["id", "title"]
        rows1 = [["1", "Paper A"], ["2", "Paper B"]]

        cols2 = ["id", "title"]
        rows2 = [["2", "Paper B"], ["1", "Paper A"]]

        is_eq, reason = evaluator.compare_results(cols1, rows1, cols2, rows2, is_order_sensitive=False)
        assert is_eq is True
        assert reason is None

    def test_row_count_mismatch(self, evaluator):
        cols1 = ["id"]
        rows1 = [["1"], ["2"]]
        cols2 = ["id"]
        rows2 = [["1"]]

        is_eq, reason = evaluator.compare_results(cols1, rows1, cols2, rows2)
        assert is_eq is False
        assert "Row count mismatch" in reason

    def test_float_epsilon_tolerance(self, evaluator):
        cols1 = ["avg"]
        rows1 = [[10.000001]]
        cols2 = ["avg"]
        rows2 = [[10.000002]]

        is_eq, reason = evaluator.compare_results(cols1, rows1, cols2, rows2)
        assert is_eq is True
"""
Unit & Integration Tests for Phase 14 NL-to-SQL Evaluation Framework.
Tests dataset loading, result set normalization, result equivalence comparison,
failure taxonomy categorization, accuracy calculation, and gold query safety.
"""

import os
import pytest
from unittest.mock import MagicMock
from evaluation.sql_eval import (
    SQLEvaluator,
    TAXONOMY_SYNTAX_ERROR,
    TAXONOMY_SECURITY_REJECTION,
    TAXONOMY_UNAUTHORIZED_SCHEMA,
    TAXONOMY_EXECUTION_TIMEOUT,
    TAXONOMY_INCORRECT_RESULT,
    TAXONOMY_LLM_PROVIDER_ERROR,
)
from generation.sql_security import SQLSecurityValidator
from db.migrate import get_connection

class TestSQLEvaluatorDataset:

    def test_dataset_exists_and_loads(self):
        evaluator = SQLEvaluator()
        assert len(evaluator.dataset) >= 30

    def test_dataset_schema_integrity(self):
        evaluator = SQLEvaluator()
        valid_categories = {"single_table", "multi_table_join", "aggregation", "date_filter", "category_filter"}
        valid_difficulties = {"easy", "medium", "hard"}
        seen_ids = set()

        for item in evaluator.dataset:
            assert "eval_id" in item
            assert "question" in item
            assert "reference_sql" in item
            assert "query_category" in item
            assert "difficulty" in item

            assert item["eval_id"] not in seen_ids
            seen_ids.add(item["eval_id"])

            assert item["query_category"] in valid_categories
            assert item["difficulty"] in valid_difficulties
            assert len(item["question"].strip()) > 0
            assert len(item["reference_sql"].strip()) > 0

    def test_gold_queries_pass_security_and_execute(self):
        evaluator = SQLEvaluator()
        with get_connection() as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute("SET TRANSACTION READ ONLY")
                    for item in evaluator.dataset:
                        gold_sql = item["reference_sql"]
                        # 1. Must pass Phase 13 security boundary
                        validated_sql = SQLSecurityValidator.validate_sql(gold_sql)
                        assert isinstance(validated_sql, str)

                        # 2. Must execute without SQL errors
                        cur.execute(validated_sql)
                        cur.fetchall()

class TestSQLEvaluatorNormalizationAndComparison:

    @pytest.fixture
    def evaluator(self):
        return SQLEvaluator(epsilon=1e-5)

    def test_normalize_values(self, evaluator):
        assert evaluator.normalize_value(None) is None
        assert evaluator.normalize_value("  hello  ") == "hello"
        assert evaluator.normalize_value(10.123456) == 10.12346
        assert evaluator.normalize_value("10.123456") == 10.12346

    def test_row_order_insensitive_comparison(self, evaluator):
        cols1 = ["id", "title"]
        rows1 = [["1", "Paper A"], ["2", "Paper B"]]

        cols2 = ["id", "title"]
        rows2 = [["2", "Paper B"], ["1", "Paper A"]]

        is_eq, reason = evaluator.compare_results(cols1, rows1, cols2, rows2, is_order_sensitive=False)
        assert is_eq is True
        assert reason is None

    def test_row_count_mismatch(self, evaluator):
        cols1 = ["id"]
        rows1 = [["1"], ["2"]]
        cols2 = ["id"]
        rows2 = [["1"]]

        is_eq, reason = evaluator.compare_results(cols1, rows1, cols2, rows2)
        assert is_eq is False
        assert "Row count mismatch" in reason

    def test_float_epsilon_tolerance(self, evaluator):
        cols1 = ["avg"]
        rows1 = [[10.000001]]
        cols2 = ["avg"]
        rows2 = [[10.000002]]

        is_eq, reason = evaluator.compare_results(cols1, rows1, cols2, rows2)
        assert is_eq is True

        # Outside epsilon
        rows3 = [[10.05]]
        is_eq, reason = evaluator.compare_results(cols1, rows3, cols2, rows2)
        assert is_eq is False

class TestSQLEvaluatorFailureTaxonomy:

    @pytest.fixture
    def evaluator(self):
        return SQLEvaluator()

    def test_classify_timeout(self, evaluator):
        cat = evaluator.classify_failure("canceling statement due to statement_timeout")
        assert cat == TAXONOMY_EXECUTION_TIMEOUT

    def test_classify_security_rejection(self, evaluator):
        cat = evaluator.classify_failure("SQL comments ('--' or '/*') are forbidden for security reasons.")
        assert cat == TAXONOMY_SECURITY_REJECTION

    def test_classify_unauthorized_schema(self, evaluator):
        cat = evaluator.classify_failure("Unauthorized table reference detected: 'users'.")
        assert cat == TAXONOMY_UNAUTHORIZED_SCHEMA

    def test_classify_syntax_error(self, evaluator):
        cat = evaluator.classify_failure("Only SELECT or WITH (CTE) read-only queries are allowed. Got 'DROP'.")
        assert cat == TAXONOMY_SYNTAX_ERROR

class TestSQLEvaluatorIntegration:

    def test_evaluate_perfect_mock(self):
        evaluator = SQLEvaluator()
        mock_service = MagicMock()

        def mock_gen_sql(question):
            for item in evaluator.dataset:
                if item["question"] == question:
                    return item["reference_sql"]
            raise ValueError("Unknown question")

        mock_service.generate_sql.side_effect = mock_gen_sql

        with get_connection() as conn:
            summary = evaluator.evaluate(mock_service, conn=conn)
            assert summary["total_queries"] == len(evaluator.dataset)
            assert summary["correct_queries"] == len(evaluator.dataset)
            assert summary["execution_accuracy_pct"] == 100.0

class TestSQLEvaluatorRegressionCases:

    @pytest.fixture
    def evaluator(self):
        return SQLEvaluator()

    def test_column_selection_precision_rejection(self, evaluator):
        """Verify that extra unrequested columns cause an intentional failure."""
        gold_cols = ["title", "published_date"]
        gold_rows = [["Paper A", "2024-01-01"]]

        gen_cols = ["id", "title", "published_date"]
        gen_rows = [["uuid-123", "Paper A", "2024-01-01"]]

        is_eq, reason = evaluator.compare_results(gen_cols, gen_rows, gold_cols, gold_rows)
        assert is_eq is False
        assert "Column count mismatch" in reason

    def test_order_sensitive_metric_mismatch(self, evaluator):
        """Verify that order-sensitive comparison enforces metric sequence matching for ranked results."""
        cols = ["author", "count"]
        gold_rows = [["Author A", 5], ["Author B", 4], ["Author C", 3]]
        gen_rows = [["Author A", 5], ["Author C", 2], ["Author B", 1]]

        is_eq, reason = evaluator.compare_results(cols, gen_rows, cols, gold_rows, is_order_sensitive=True)
        assert is_eq is False
        assert "Value mismatch" in reason or "Float mismatch" in reason

    def test_null_value_handling_in_result_sets(self, evaluator):
        """Verify that NULL values match when both are None and fail when one is string/number."""
        cols = ["id", "val"]
        rows_null1 = [["1", None]]
        rows_null2 = [["1", None]]
        rows_val = [["1", "0"]]

        is_eq1, _ = evaluator.compare_results(cols, rows_null1, cols, rows_null2)
        assert is_eq1 is True

        is_eq2, reason2 = evaluator.compare_results(cols, rows_null1, cols, rows_val)
        assert is_eq2 is False
        assert "Value mismatch" in reason2
