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
5. Column Selection Precision:
   - Select ONLY the precise columns requested or naturally implied by the user question.
   - Do NOT select internal primary key UUIDs (like `p.id`), surrogate keys, or extra metadata columns unless explicitly requested.
   - For general paper listings ("List papers..." / "Find papers..."):
     * If filtering by date, select `title, published_date`.
     * If filtering by category or author, select `title` (do not select `pc.category_id` as an extra column).
   - For link-table queries (e.g. "how many text chunks for each paper" or "papers with more than one category"):
     * Select `paper_id` (or `c.paper_id` / `pc.paper_id`) and the count column, querying the target/link table directly unless paper title is explicitly requested.
6. Category & Join Relational Semantics:
   - If filtering by a category ID code (e.g. 'cs.AI', 'cs.CL'), filter directly on `paper_categories.category_id` and select `p.title`.
   - When joining `papers` and `categories` for paper descriptions, filter `WHERE pc.is_primary = true` and select `p.title, c.description`.
7. Aggregation & GROUP BY Semantics:
   - When counting items per group (e.g. 'how many papers in each category' or 'how many chunks for each paper'), select the group identifier column and the aggregate count column (e.g. `category_id, COUNT(paper_id)` or `paper_id, COUNT(id)`).
   - When identifying entities with multiple associations (e.g. 'papers with more than one category'), group at the entity level `paper_id` and select `paper_id, COUNT(category_id) AS cat_count` with `HAVING COUNT(category_id) > 1`.
   - When listing groups meeting a threshold (e.g. 'categories with at least 5 papers'), select `category_id, COUNT(paper_id)` and filter `HAVING COUNT(paper_id) >= 5`.
   - For status/flag counts (e.g. 'primary vs non-primary'), use vertical `GROUP BY is_primary` returning `(is_primary, count)` rows.
8. Deterministic Ranking & Tie-Breaking:
   - For top-N ranked queries (e.g. 'top 5 authors by paper count'), ORDER BY the aggregate metric in DESC order and add a secondary deterministic tie-breaking column (e.g. `ORDER BY paper_count DESC, a.name ASC`).
9. DISTINCT Queries:
   - When the question asks what distinct types, models, or strategies are recorded/stored (e.g. 'What embedding models are stored...', 'What chunking strategies are recorded...'), use `SELECT DISTINCT column_name` to return unique values rather than returning duplicate rows or extra metadata columns.
10. Date & String Filters:
   - Use standard PostgreSQL operators (`>=`, `<=`, `<`) or `EXTRACT(YEAR FROM published_date)`. Use ILIKE for case-insensitive matching.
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
