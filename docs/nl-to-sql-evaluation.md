# Phase 14 — NL-to-SQL Evaluation Documentation

## 1. Purpose & Core Objective
Phase 14 establishes an objective evaluation framework to measure whether PaperQuery AI's (PQAI) Natural Language to SQL pipeline generates queries that yield correct results.

The primary correctness criterion is **Result Equivalence**:

$$\text{Result}(\text{Generated SQL}) \equiv \text{Result}(\text{Reference SQL})$$

Raw string matching (`SQL1 == SQL2`) is **not** used as the primary correctness metric because two valid SQL queries may differ in casing, aliases, join order, whitespace, or predicate formatting while producing identical semantic results.

---

## 2. Distinction Between Phase 13 and Phase 14
- **Phase 13 (SQL Security)**: Ensures that generated SQL queries are safe to execute (read-only `SELECT`, whitelisted tables/columns, clamped `LIMIT 100`, 5000ms `statement_timeout`, no system catalog access).
- **Phase 14 (NL-to-SQL Evaluation)**: Measures whether the safely validated SQL produces the **correct, expected result set**.

---

## 3. Dataset Structure (`evaluation/data/nl_to_sql_dataset.json`)
The evaluation dataset contains 30 benchmark cases covering the production PostgreSQL schema (`papers`, `authors`, `paper_authors`, `categories`, `paper_categories`, `chunks`, `chunk_embeddings`).

Every item includes:
```json
{
  "eval_id": "sql_001",
  "question": "How many papers are in the database?",
  "reference_sql": "SELECT COUNT(*) AS paper_count FROM papers;",
  "query_category": "aggregation",
  "difficulty": "easy"
}
```

### Query Categories Represented:
- `single_table`: Metadata & title retrieval across single schema tables.
- `multi_table_join`: Inter-table joins (`papers` ⟷ `authors`, `papers` ⟷ `categories`).
- `aggregation`: Groupings (`GROUP BY`), counts (`COUNT`), sums (`SUM`), and having clauses (`HAVING`).
- `date_filter`: Publication date range and year filtering (`EXTRACT`, `<=`, `>=`).
- `category_filter`: Primary and domain category filtering.

---

## 4. Result Set Normalization Rules
To ensure fair comparison, both Generated SQL and Reference SQL result sets are normalized before comparison:
1. **Row-Order Insensitivity**: Result rows are treated as unordered multisets and sorted canonically prior to comparison unless an explicit `ORDER BY` clause is present in the query intent.
2. **Column Position Normalization**: Values are compared by column position and primitive type.
3. **Floating Point Tolerance**: Numeric float values are compared using epsilon tolerance $\epsilon = 10^{-5}$ (`abs(v1 - v2) <= 1e-5`).
4. **Type Coercion**: PostgreSQL types (UUIDs, dates, floats, integers) are standard-coerced for JSON representation and value comparison.
5. **LIMIT Clamping Consistency**: Both reference SQL and generated SQL undergo identical Phase 13 `LIMIT 100` clamping.

---

## 5. Failure Taxonomy
When a query fails or returns a non-equivalent result, the evaluation engine categorizes the failure into one of nine taxonomy classifications:

| Taxonomy Code | Cause & Description |
|---------------|---------------------|
| `SYNTAX_ERROR` | SQL syntax parsing failure or invalid initial token. |
| `SECURITY_REJECTION` | Blocked by Phase 13 security boundary (comments, multi-statements, forbidden operation). |
| `UNAUTHORIZED_SCHEMA` | Reference to non-whitelisted table or column. |
| `WRONG_JOIN` | Mismatched or missing join predicates. |
| `WRONG_FILTER` | Incorrect `WHERE` clause condition or parameter value. |
| `WRONG_AGGREGATION` | Incorrect `GROUP BY` grouping or aggregate function. |
| `INCORRECT_RESULT` | Executable SQL produced mismatched row values or row counts against Gold SQL. |
| `EXECUTION_TIMEOUT` | Query execution exceeded the 5000ms `statement_timeout`. |
| `LLM_PROVIDER_ERROR` | LLM API network error or empty response. |

---

## 6. How to Run Evaluation
To execute the evaluation runner and generate the aggregate evaluation report:

```bash
python -m evaluation.sql_eval
```

### Example Evaluation Output:
```text
============================================================
NL-to-SQL Evaluation Report (Phase 14)
============================================================
Dataset size:         30
Successful runs:      30
Correct queries:       24
Incorrect queries:     6
Execution Accuracy:   80.0%

Failure Categories Breakdown:
  - INCORRECT_RESULT        : 4
  - SECURITY_REJECTION      : 1
  - SYNTAX_ERROR            : 1

Accuracy by Query Category:
  - single_table            : 90.0%
  - multi_table_join        : 75.0%
  - aggregation             : 75.0%
  - date_filter             : 80.0%
  - category_filter         : 80.0%

Accuracy by Difficulty:
  - easy                    : 91.67%
  - medium                  : 76.92%
  - hard                    : 60.0%
============================================================
```

---

## 7. Gold SQL Validation & Safety
Every reference (gold) SQL query in `nl_to_sql_dataset.json`:
1. Passes Phase 13 `SQLSecurityValidator.validate_sql` without warnings.
2. Executes cleanly against read-only PostgreSQL connections (`SET TRANSACTION READ ONLY`).
3. Preserves database state without performing any write operations.
