# Phase 12: NL-to-SQL Architecture & Audit Report

## 1. Executive Summary
Phase 12 of the Original PQAI Master Plan implements the **Natural Language to SQL (NL-to-SQL)** pipeline. 
This allows users to query relational scientific literature metadata in natural language, which is translated into schema-aware, read-only PostgreSQL SELECT queries, validated against an explicit security boundary, and executed against the database.

## 2. Architecture & Pipeline

```text
Natural Language Question
          ↓
Schema-Aware Prompt (SCHEMA_PROMPT_REPRESENTATION)
          ↓
LLM SQL Generation (NL2SQLService.generate_sql)
          ↓
Security & Syntax Validation (SQLSecurityValidator.validate_sql)
          ↓
Read-Only PostgreSQL Execution (SET TRANSACTION READ ONLY)
          ↓
Structured Result ({query, generated_sql, columns, rows, row_count, execution_time_ms})
          ↓
FastAPI Endpoint (POST /sql)
```

## 3. Schema-Aware Prompt Representation
Defined in `generation/sql_service.py`:
Exposes the 7 core relational tables (`papers`, `authors`, `paper_authors`, `categories`, `paper_categories`, `chunks`, `chunk_embeddings`) with explicit foreign key relationships and types to guide LLM query generation.

## 4. SQL Security Boundary (`generation/sql_security.py`)
Phase 12 enforces strict read-only safety gates before any query reaches PostgreSQL:
1. **Formatting Sanitization**: Strips markdown wrappers (````sql ... ````).
2. **Comment Injection Prevention**: Rejects queries containing `--` or `/*` comments.
3. **Multi-Statement Guard**: Rejects queries containing internal semicolons `;`.
4. **Read-Only Operator Enforcement**: Query must start with `SELECT` or `WITH` (CTE). Rejects `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `TRUNCATE`, `GRANT`, `REVOKE`, `CREATE`, `COPY`, `EXEC`, `VACUUM`, `REINDEX`, etc.
5. **Table Whitelisting**: Extracts table references (ignoring CTE aliases) and rejects queries targeting unapproved tables outside the 7 allowed schema tables.

## 5. Explicit Boundary: Phase 12 vs Phase 13
* **Phase 12 Scope (Current)**: Schema-aware generation, single-statement SELECT validation, table whitelisting, read-only transaction execution, `POST /sql` API endpoint, and 13 unit tests.
* **Phase 13 Scope (Future)**: Deep SQL Security hardening (fine-grained AST validation, strict column-level authorization, row-level security constraints, rate limits, and dedicated SQL injection red-teaming).

## 6. Software Deliverables
* `generation/sql_security.py`: `SQLSecurityValidator` security boundary.
* `generation/sql_service.py`: `NL2SQLService` schema prompt & execution orchestrator.
* `api/schemas.py`: Added `NL2SQLRequest` and `NL2SQLResponse`.
* `api/app.py`: Added `POST /sql` endpoint.
* `tests/test_nl_to_sql.py`: 13 unit tests covering schema, generation, validation, execution, and API endpoints.
* `docs/phase12-audit-report.md`: Audit and architecture documentation.

## 7. Verification & Safety Audit
* **Total Tests**: `235 / 235` passing (222 previous + 13 new Phase 12 tests).
* **`pip check`**: Passed (`No broken requirements found.`).
* **`git diff --check`**: Clean.
* **Database Integrity**: 197 papers, 354 chunks. Read-only execution verified.
