"""
NL-to-SQL Generation & Execution Service for Phase 12.
Translates natural language metadata/database questions into validated read-only PostgreSQL SELECT queries.
"""

import time
import logging
import psycopg
from typing import Dict, List, Any, Optional
from utils.config import config
from generation.llm_service import LLMService
from generation.sql_security import SQLSecurityValidator, ALLOWED_TABLES

logger = logging.getLogger("generation.sql_service")

# Explicit, deterministic PostgreSQL Relational Schema Representation for Prompting
SCHEMA_PROMPT_REPRESENTATION = """
-- PostgreSQL Relational Database Schema for PaperQuery AI (PQAI)

-- 1. PAPERS: Main scientific papers table
TABLE papers (
    id UUID PRIMARY KEY,
    arxiv_id VARCHAR UNIQUE,
    title TEXT NOT NULL,
    abstract TEXT NOT NULL,
    published_date DATE,
    created_at TIMESTAMPTZ
);

-- 2. AUTHORS: Scientific paper authors
TABLE authors (
    id UUID PRIMARY KEY,
    name VARCHAR UNIQUE NOT NULL,
    created_at TIMESTAMPTZ
);

-- 3. PAPER_AUTHORS: Many-to-many link between papers and authors
TABLE paper_authors (
    paper_id UUID REFERENCES papers(id),
    author_id UUID REFERENCES authors(id),
    author_order INTEGER,
    PRIMARY KEY (paper_id, author_id)
);

-- 4. CATEGORIES: ArXiv domain categories (e.g. 'cs.AI', 'cs.CL')
TABLE categories (
    id VARCHAR PRIMARY KEY, -- Category code, e.g. 'cs.AI'
    description TEXT
);

-- 5. PAPER_CATEGORIES: Many-to-many link between papers and categories
TABLE paper_categories (
    paper_id UUID REFERENCES papers(id),
    category_id VARCHAR REFERENCES categories(id),
    is_primary BOOLEAN DEFAULT false,
    PRIMARY KEY (paper_id, category_id)
);

-- 6. CHUNKS: Document text chunks for papers
TABLE chunks (
    id UUID PRIMARY KEY,
    paper_id UUID REFERENCES papers(id),
    chunk_index INTEGER,
    content TEXT NOT NULL,
    token_count INTEGER,
    chunking_strategy VARCHAR,
    created_at TIMESTAMPTZ
);

-- 7. CHUNK_EMBEDDINGS: Dense vector embeddings metadata for chunks
TABLE chunk_embeddings (
    id UUID PRIMARY KEY,
    chunk_id UUID REFERENCES chunks(id),
    embedding_model VARCHAR NOT NULL,
    model_version VARCHAR NOT NULL,
    dimensions INTEGER NOT NULL,
    created_at TIMESTAMPTZ
);
""".strip()

SYSTEM_SQL_PROMPT = f"""You are a specialized PostgreSQL SQL expert for PaperQuery AI (PQAI).
Your task is to translate natural language metadata questions into a single valid, read-only PostgreSQL SELECT query.

{SCHEMA_PROMPT_REPRESENTATION}

RULES:
1. Generate ONLY a valid PostgreSQL SELECT query.
2. Return ONLY the raw SQL query inside a ```sql``` code block.
3. Do NOT include markdown explanations or commentary outside the ```sql``` code block.
4. Do NOT perform INSERT, UPDATE, DELETE, DROP, ALTER, or TRUNCATE operations.
5. Use proper JOINs between tables (e.g. JOIN paper_categories pc ON p.id = pc.paper_id JOIN categories c ON pc.category_id = c.id).
6. To filter by year or month from published_date, use EXTRACT(YEAR FROM published_date) = 2024 or published_date >= '2024-01-01'.
7. Use ILIKE for case-insensitive text matching when applicable.
8. Select specific relevant columns requested in the question (e.g. title, published_date for date queries; title, name for author queries; title, category_id/description for category queries) rather than selecting all columns (SELECT * or p.*).
9. For author joins, use JOIN paper_authors pa ON p.id = pa.paper_id JOIN authors a ON pa.author_id = a.id. For category joins, use JOIN paper_categories pc ON p.id = pc.paper_id JOIN categories c ON pc.category_id = c.id.
""".strip()


class NL2SQLService:
    """
    Orchestrates Natural Language to SQL translation, security validation, and PostgreSQL read-only execution.
    """
    def __init__(self, llm_service: LLMService, conn_pool=None):
        self.llm_service = llm_service
        self.conn_pool = conn_pool

    def generate_sql(self, question: str) -> str:
        """
        Translates a natural language question into a raw SQL query using the LLM.
        """
        if not question or not question.strip():
            raise ValueError("Question cannot be empty.")

        prompt = f"User Question: {question}\n\nGenerate the PostgreSQL SELECT query:"
        
        # Use existing LLMService infrastructure
        raw_response = self.llm_service.generate(prompt, context=SYSTEM_SQL_PROMPT)
        
        return raw_response

    def execute_nl_query(self, question: str, conn=None) -> Dict[str, Any]:
        """
        Translates, validates, and safely executes an NL query against PostgreSQL.
        Returns structured query metadata, columns, and rows.
        """
        start_time = time.time()

        # 1. LLM SQL Generation
        raw_sql = self.generate_sql(question)
        
        # 2. Security Validation
        validated_sql = SQLSecurityValidator.validate_sql(raw_sql, max_limit=config.sql_max_limit)
        
        # 3. Safe Read-Only Execution
        columns = []
        rows = []

        def _execute_on_conn(c):
            # Enforce read-only transaction semantics & query statement timeout
            timeout_ms = config.sql_statement_timeout_ms
            with c.transaction():
                with c.cursor() as cur:
                    cur.execute("SET TRANSACTION READ ONLY")
                    cur.execute(f"SET LOCAL statement_timeout = {int(timeout_ms)}")
                    cur.execute(validated_sql)
                    
                    if cur.description:
                        col_names = [desc[0] for desc in cur.description]
                        raw_rows = cur.fetchall()
                        # Convert complex types (like UUID/Date/DateTime) to string for JSON serialization
                        formatted_rows = []
                        for r in raw_rows:
                            formatted_rows.append([str(val) if val is not None else None for val in r])
                        return col_names, formatted_rows
                    return [], []

        if conn:
            columns, rows = _execute_on_conn(conn)
        elif self.conn_pool:
            with self.conn_pool.connection() as pool_conn:
                columns, rows = _execute_on_conn(pool_conn)
        else:
            from db.migrate import get_readonly_connection
            with get_readonly_connection() as direct_conn:
                columns, rows = _execute_on_conn(direct_conn)

        elapsed_ms = round((time.time() - start_time) * 1000.0, 2)

        return {
            "query": question,
            "generated_sql": validated_sql,
            "columns": columns,
            "rows": rows,
            "row_count": len(rows),
            "execution_time_ms": elapsed_ms
        }
