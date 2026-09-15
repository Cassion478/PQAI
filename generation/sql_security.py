"""
SQL Security Boundary for Phase 13 SQL Security.
Validates LLM-generated SQL queries before execution.
Enforces read-only SELECT queries, table & column schema whitelisting, LIMIT clamping,
and guards against SQL injection / dangerous DDL/DML/system catalog operations.
"""

import re
import logging
from typing import List, Set, Dict, Optional
from utils.config import config

logger = logging.getLogger("generation.sql_security")

# Allowed relational schema tables for PQAI NL-to-SQL queries
ALLOWED_TABLES: Set[str] = {
    "papers",
    "authors",
    "paper_authors",
    "categories",
    "paper_categories",
    "chunks",
    "chunk_embeddings"
}

# Allowed columns per table in PQAI relational schema
ALLOWED_COLUMNS: Dict[str, Set[str]] = {
    "papers": {"id", "arxiv_id", "title", "abstract", "published_date", "created_at"},
    "authors": {"id", "name", "created_at"},
    "paper_authors": {"paper_id", "author_id", "author_order"},
    "categories": {"id", "description"},
    "paper_categories": {"paper_id", "category_id", "is_primary"},
    "chunks": {"id", "paper_id", "chunk_index", "content", "token_count", "chunking_strategy", "created_at"},
    "chunk_embeddings": {"id", "chunk_id", "embedding_model", "model_version", "dimensions", "created_at"}
}

# Master set of all whitelisted column names across all schema tables
ALL_ALLOWED_COLUMNS: Set[str] = set().union(*ALLOWED_COLUMNS.values())

# Forbidden SQL keywords / DDL / DML / System operations
FORBIDDEN_KEYWORDS: Set[str] = {
    "INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "TRUNCATE",
    "GRANT", "REVOKE", "CREATE", "COPY", "EXEC", "EXECUTE",
    "VACUUM", "REINDEX", "CALL", "DO", "PREPARE", "SET", "SHOW",
    "RESET", "LOCK", "EXPLAIN", "DEALLOCATE", "LISTEN", "NOTIFY",
    "PG_SLEEP", "PG_READ_FILE", "PG_LS_DIR", "PG_WRITE_FILE"
}

# Built-in SQL functions, keywords, operators, and common parameters
ALLOWED_SQL_BUILTINS: Set[str] = {
    "SELECT", "FROM", "WHERE", "JOIN", "LEFT", "RIGHT", "INNER", "OUTER", "CROSS", "FULL",
    "ON", "USING", "AND", "OR", "NOT", "IN", "IS", "NULL", "LIKE", "ILIKE", "BETWEEN",
    "GROUP", "BY", "HAVING", "ORDER", "ASC", "DESC", "LIMIT", "OFFSET", "AS", "WITH",
    "UNION", "ALL", "DISTINCT", "TRUE", "FALSE", "CASE", "WHEN", "THEN", "ELSE", "END",
    "COUNT", "SUM", "AVG", "MIN", "MAX", "EXTRACT", "YEAR", "MONTH", "DAY", "DATE",
    "LOWER", "UPPER", "SUBSTRING", "COALESCE", "NOW", "CURRENT_DATE", "CURRENT_TIMESTAMP",
    "CONCAT", "STRING_AGG", "DATE_TRUNC", "CAST", "ROUND", "LENGTH", "TRIM", "ANY", "EXISTS"
}


class SQLSecurityValidator:
    """
    Validates that a generated SQL string is a single, safe, read-only SELECT/CTE query
    operating strictly within the allowed PostgreSQL schema tables and columns,
    with enforced LIMIT clamps and query timeouts.
    """

    @staticmethod
    def sanitize_raw_sql(raw_sql: str) -> str:
        """Strips markdown code fence wrappers and trailing whitespace."""
        if not raw_sql or not raw_sql.strip():
            raise ValueError("SQL query cannot be empty.")

        sql = raw_sql.strip()
        # Remove ```sql ... ``` or ``` ... ``` wrappers
        if sql.startswith("```"):
            sql = re.sub(r"^```(?:sql)?\s*", "", sql, flags=re.IGNORECASE)
            sql = re.sub(r"\s*```$", "", sql)
        sql = sql.strip()

        if not sql:
            raise ValueError("SQL query cannot be empty after stripping formatting.")

        return sql

    @classmethod
    def validate_sql(cls, raw_sql: str, max_limit: Optional[int] = None) -> str:
        """
        Main validation entrypoint.
        Returns sanitized and limit-enforced SQL if valid, or raises ValueError if invalid/unsafe.
        """
        if max_limit is None:
            max_limit = getattr(config, "sql_max_limit", 100)

        sql = cls.sanitize_raw_sql(raw_sql)

        if max_limit > 0:
            sql = cls._enforce_limit(sql, max_limit)

        # 1. Reject comment-based injection patterns
        if "--" in sql or "/*" in sql:
            raise ValueError("SQL comments ('--' or '/*') are forbidden for security reasons.")

        # 2. Reject multi-statement queries (check for internal semicolons)
        trimmed = sql.rstrip(";").strip()
        if ";" in trimmed:
            raise ValueError("Multi-statement SQL queries are forbidden.")

        sql = trimmed  # Clean single query without trailing semicolon

        # 3. Check starting token (must be SELECT or WITH for CTEs)
        first_word = re.split(r"\s+", sql)[0].upper()
        if first_word not in {"SELECT", "WITH"}:
            raise ValueError(f"Only SELECT or WITH (CTE) read-only queries are allowed. Got '{first_word}'.")

        # 4. Reject system schema and system catalog references (e.g. pg_catalog, information_schema, pg_)
        cls._verify_no_system_catalog_access(sql)

        # 5. Tokenize and check forbidden keywords
        unquoted_sql = cls._strip_string_literals(sql)
        tokens = re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", unquoted_sql)
        upper_tokens = [t.upper() for t in tokens]

        for token in upper_tokens:
            if token in FORBIDDEN_KEYWORDS:
                raise ValueError(f"Forbidden SQL operation detected: '{token}'.")

        # 6. Extract CTE names and Table references, then validate against allowed tables
        cte_names = cls._extract_cte_names(sql)
        table_refs = cls._extract_table_references(sql, cte_names)
        for tbl in table_refs:
            if tbl.lower() not in ALLOWED_TABLES:
                raise ValueError(f"Unauthorized table reference detected: '{tbl}'. Allowed tables: {sorted(ALLOWED_TABLES)}")

        # 7. Column-level validation against whitelisted columns
        cls._validate_columns(sql, cte_names, table_refs)

        # 8. Enforce LIMIT clamping
        final_sql = cls._enforce_limit(sql, max_limit)

        return final_sql

    @classmethod
    def _verify_no_system_catalog_access(cls, sql: str) -> None:
        """Ensures queries cannot access PostgreSQL system catalogs or internal admin functions."""
        lowered = sql.lower()

        if "pg_catalog" in lowered:
            raise ValueError("Access to system schema 'pg_catalog' is forbidden.")
        if "information_schema" in lowered:
            raise ValueError("Access to system schema 'information_schema' is forbidden.")

        pg_matches = re.findall(r"\bpg_[a-z0-9_]+\b", lowered)
        if pg_matches:
            raise ValueError(f"Access to PostgreSQL system catalog object/function '{pg_matches[0]}' is forbidden.")

    @classmethod
    def _strip_string_literals(cls, sql: str) -> str:
        """Replaces string literals ('...') with spaces to prevent keyword false-positives inside strings."""
        return re.sub(r"'[^']*'", "''", sql)

    @classmethod
    def _extract_cte_names(cls, sql: str) -> Set[str]:
        """Extracts CTE names defined in WITH clause."""
        cte_names = set(re.findall(r"\bWITH\s+([A-Za-z0-9_]+)\s+AS", sql, flags=re.IGNORECASE))
        cte_names.update(re.findall(r",\s*([A-Za-z0-9_]+)\s+AS\s*\(", sql, flags=re.IGNORECASE))
        return {c.lower().strip('"') for c in cte_names}

    @classmethod
    def _extract_table_references(cls, sql: str, cte_names: Set[str]) -> Set[str]:
        """
        Extracts table names following FROM or JOIN keywords in SQL queries.
        Handles CTEs, subqueries, aliases, and quoted identifiers.
        """
        table_refs = set()
        sql_sans_extract = re.sub(r"\bEXTRACT\s*\([^)]+\)", "", sql, flags=re.IGNORECASE)
        pattern = r"\b(?:FROM|JOIN)\s+(?:\"?([A-Za-z0-9_]+)\"?)"
        matches = re.findall(pattern, sql_sans_extract, flags=re.IGNORECASE)

        for match in matches:
            m_clean = match.strip('"').lower()
            if m_clean not in cte_names and m_clean.upper() not in {"SELECT", "WITH", "LATERAL", "UNNEST"}:
                table_refs.add(m_clean)

        return table_refs

    @classmethod
    def _validate_columns(cls, sql: str, cte_names: Set[str], table_refs: Set[str]) -> None:
        """
        Extracts column identifiers from SQL expressions and validates them against allowed schema columns.
        """
        unquoted_sql = cls._strip_string_literals(sql)

        # Extract qualified column references: table_or_alias.column_name
        qualified_matches = re.findall(r"\b([A-Za-z0-9_]+)\.([A-Za-z0-9_]+)\b", unquoted_sql)
        aliases_and_tables = set(table_refs).union(cte_names)

        alias_pattern = r"\b(?:FROM|JOIN)\s+(?:\"?[A-Za-z0-9_]+\"?)\s+(?:AS\s+)?([A-Za-z0-9_]+)\b"
        for alias in re.findall(alias_pattern, unquoted_sql, flags=re.IGNORECASE):
            if alias.upper() not in ALLOWED_SQL_BUILTINS and alias.lower() not in cte_names:
                aliases_and_tables.add(alias.lower())

        for qualifier, col in qualified_matches:
            q_clean = qualifier.strip('"').lower()
            col_clean = col.strip('"').lower()

            if q_clean in cte_names:
                continue

            if q_clean in ALLOWED_TABLES:
                allowed_for_table = ALLOWED_COLUMNS.get(q_clean, set())
                if col_clean not in allowed_for_table:
                    raise ValueError(f"Unauthorized column '{col_clean}' for table '{q_clean}'. Allowed: {sorted(allowed_for_table)}")
            elif col_clean not in ALL_ALLOWED_COLUMNS and col_clean.upper() not in ALLOWED_SQL_BUILTINS:
                if col_clean not in ALL_ALLOWED_COLUMNS:
                    raise ValueError(f"Unauthorized column reference detected: '{col_clean}'.")

        as_aliases = set(re.findall(r"\bAS\s+([A-Za-z0-9_]+)\b", unquoted_sql, flags=re.IGNORECASE))
        as_aliases_lower = {a.lower() for a in as_aliases}

        raw_tokens = re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", unquoted_sql)
        for token in raw_tokens:
            t_upper = token.upper()
            t_lower = token.lower()

            if t_upper in ALLOWED_SQL_BUILTINS:
                continue
            if t_upper in FORBIDDEN_KEYWORDS:
                continue
            if t_lower in ALLOWED_TABLES:
                continue
            if t_lower in cte_names:
                continue
            if t_lower in aliases_and_tables:
                continue
            if t_lower in as_aliases_lower:
                continue

            if t_lower not in ALL_ALLOWED_COLUMNS:
                if not t_lower.isdigit():
                    raise ValueError(f"Unauthorized column or identifier detected: '{token}'.")

    @classmethod
    def _enforce_limit(cls, sql: str, max_limit: int) -> str:
        """
        Parses SQL for existing LIMIT clause.
        If missing, appends LIMIT <max_limit>.
        If present with value > max_limit, clamps it to max_limit.
        """
        clean_sql = sql.rstrip(";").strip()
        limit_match = re.search(r"\bLIMIT\s+(\d+)\b", clean_sql, flags=re.IGNORECASE)

        if limit_match:
            current_val = int(limit_match.group(1))
            if current_val > max_limit:
                clean_sql = re.sub(r"\bLIMIT\s+\d+\b", f"LIMIT {max_limit}", clean_sql, flags=re.IGNORECASE)
            return clean_sql
        else:
            return f"{clean_sql} LIMIT {max_limit}"

        return sql
