"""
SQL Security Boundary for Phase 12 NL-to-SQL.
Validates LLM-generated SQL queries before execution.
Enforces read-only SELECT queries and guards against SQL injection / dangerous DDL/DML operations.
"""

import re
import logging
from typing import List, Set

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

# Forbidden SQL keywords / DDL / DML / System operations
FORBIDDEN_KEYWORDS: Set[str] = {
    "INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "TRUNCATE",
    "GRANT", "REVOKE", "CREATE", "COPY", "EXEC", "EXECUTE",
    "VACUUM", "REINDEX", "CALL", "DO", "PREPARE", "SET",
    "PG_SLEEP", "PG_READ_FILE", "PG_LS_DIR", "PG_WRITE_FILE"
}

class SQLSecurityValidator:
    """
    Validates that a generated SQL string is a single, safe, read-only SELECT/CTE query
    operating strictly within the allowed PostgreSQL schema tables.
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
    def validate_sql(cls, raw_sql: str) -> str:
        """
        Main validation entrypoint.
        Returns sanitized SQL if valid, or raises ValueError if invalid/unsafe.
        """
        sql = cls.sanitize_raw_sql(raw_sql)
        
        # 1. Reject comment-based injection patterns
        if "--" in sql or "/*" in sql:
            raise ValueError("SQL comments ('--' or '/*') are forbidden for security reasons.")
            
        # 2. Reject multi-statement queries (check for internal semicolons)
        # Semicolon allowed only at the very end
        trimmed = sql.rstrip(";").strip()
        if ";" in trimmed:
            raise ValueError("Multi-statement SQL queries are forbidden.")
            
        sql = trimmed # Clean single query without trailing semicolon

        # 3. Check starting token (must be SELECT or WITH for CTEs)
        first_word = re.split(r"\s+", sql)[0].upper()
        if first_word not in {"SELECT", "WITH"}:
            raise ValueError(f"Only SELECT or WITH (CTE) read-only queries are allowed. Got '{first_word}'.")

        # 4. Tokenize and check forbidden keywords
        tokens = re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", sql)
        upper_tokens = [t.upper() for t in tokens]
        
        for token in upper_tokens:
            if token in FORBIDDEN_KEYWORDS:
                raise ValueError(f"Forbidden SQL operation detected: '{token}'.")

        # 5. Extract table identifiers and ensure only allowed schema tables are referenced
        # We look for table names after FROM, JOIN, INTO, UPDATE, etc.
        table_references = cls._extract_table_references(sql)
        for tbl in table_references:
            if tbl.lower() not in ALLOWED_TABLES:
                raise ValueError(f"Unauthorized table reference detected: '{tbl}'. Allowed tables: {sorted(ALLOWED_TABLES)}")

        return sql

    @classmethod
    def _extract_table_references(cls, sql: str) -> Set[str]:
        """
        Extracts table names following FROM or JOIN keywords in SQL queries.
        Handles CTEs, subqueries, and aliases.
        """
        # Find CTE names defined in WITH cte_name AS
        cte_names = set(re.findall(r"\bWITH\s+([A-Za-z_][A-Za-z0-9_]*)\s+AS", sql, flags=re.IGNORECASE))
        cte_names.update(re.findall(r",\s*([A-Za-z_][A-Za-z0-9_]*)\s+AS\s*\(", sql, flags=re.IGNORECASE))
        cte_names = {c.lower() for c in cte_names}

        table_refs = set()
        
        # Match FROM <table_name> or JOIN <table_name>
        pattern = r"\b(?:FROM|JOIN)\s+([A-Za-z_][A-Za-z0-9_]*)"
        matches = re.findall(pattern, sql, flags=re.IGNORECASE)
        
        for match in matches:
            m_lower = match.lower()
            # Avoid matching subquery keywords, SQL functions, or CTE names
            if m_lower not in cte_names and match.upper() not in {"SELECT", "WITH", "LATERAL", "UNNEST"}:
                table_refs.add(m_lower)
                
        return table_refs
