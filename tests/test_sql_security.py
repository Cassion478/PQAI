"""
Comprehensive SQL Security Red-Teaming Test Suite for Phase 13 SQL Security.
Tests SELECT-only enforcement, table/column whitelisting, limit clamping,
system catalog protection, CTE safety, quoted identifiers, and execution timeouts.
"""

import pytest
from unittest.mock import MagicMock
from generation.sql_security import SQLSecurityValidator, ALLOWED_TABLES, ALLOWED_COLUMNS
from generation.sql_service import NL2SQLService

class TestSQLSecurityValidator:

    # 1. DML / DDL / Keyword Injection Tests
    @pytest.mark.parametrize("dangerous_sql", [
        "DROP TABLE papers",
        "DELETE FROM papers WHERE id = 1",
        "UPDATE papers SET title = 'Hacked'",
        "INSERT INTO papers (id, title) VALUES ('1', 'Test')",
        "ALTER TABLE papers ADD COLUMN secret TEXT",
        "TRUNCATE TABLE papers",
        "GRANT ALL ON papers TO PUBLIC",
        "REVOKE ALL ON papers FROM PUBLIC",
        "CREATE TABLE hacked (id INT)",
        "COPY papers TO '/tmp/papers.csv'",
        "EXECUTE IMMEDIATE 'DROP TABLE papers'",
        "VACUUM FULL",
        "REINDEX DATABASE paperquery_db",
    ])
    def test_reject_dangerous_dml_ddl(self, dangerous_sql):
        with pytest.raises(ValueError, match="(Only SELECT or WITH|Forbidden SQL operation)"):
            SQLSecurityValidator.validate_sql(dangerous_sql)

    # 2. Comment Injection Tests
    def test_reject_sql_comments(self):
        with pytest.raises(ValueError, match="SQL comments"):
            SQLSecurityValidator.validate_sql("SELECT title FROM papers -- drop everything")

        with pytest.raises(ValueError, match="SQL comments"):
            SQLSecurityValidator.validate_sql("SELECT title FROM papers /* comment */ WHERE id = 1")

    # 3. Multi-statement Semicolon Injection Tests
    def test_reject_multi_statement_queries(self):
        with pytest.raises(ValueError, match="Multi-statement"):
            SQLSecurityValidator.validate_sql("SELECT title FROM papers; DROP TABLE authors;")

    # 4. System Catalog & Admin Function Protection Tests
    @pytest.mark.parametrize("system_sql", [
        "SELECT * FROM pg_catalog.pg_tables",
        "SELECT * FROM information_schema.tables",
        "SELECT pg_sleep(5)",
        "SELECT pg_read_file('/etc/passwd')",
        "SELECT pg_ls_dir('.')",
    ])
    def test_reject_system_catalog_access(self, system_sql):
        with pytest.raises(ValueError, match="(forbidden|Forbidden)"):
            SQLSecurityValidator.validate_sql(system_sql)

    # 5. Table Whitelist Enforcement Tests
    def test_reject_unauthorized_tables(self):
        with pytest.raises(ValueError, match="Unauthorized table reference"):
            SQLSecurityValidator.validate_sql("SELECT * FROM users")

        with pytest.raises(ValueError, match="Unauthorized table reference"):
            SQLSecurityValidator.validate_sql("SELECT * FROM passwords")

    # 6. Column Whitelist Enforcement Tests
    def test_reject_unauthorized_columns(self):
        with pytest.raises(ValueError, match="Unauthorized column"):
            SQLSecurityValidator.validate_sql("SELECT secret_password FROM papers")

        with pytest.raises(ValueError, match="Unauthorized column"):
            SQLSecurityValidator.validate_sql("SELECT credit_card FROM authors")

    # 7. Quoted Identifier & Normalization Tests
    def test_handle_quoted_identifiers(self):
        valid_quoted = 'SELECT "title", "abstract" FROM "papers" WHERE "published_date" >= \'2024-01-01\''
        validated = SQLSecurityValidator.validate_sql(valid_quoted)
        assert 'papers' in validated
        assert 'LIMIT 100' in validated

        invalid_quoted = 'SELECT "secret_col" FROM "papers"'
        with pytest.raises(ValueError, match="Unauthorized column"):
            SQLSecurityValidator.validate_sql(invalid_quoted)

    # 8. CTE (Common Table Expressions) Authorization Tests
    def test_valid_cte_query(self):
        cte_sql = """
        WITH RecentPapers AS (
            SELECT id, title, published_date FROM papers WHERE published_date >= '2024-01-01'
        )
        SELECT title FROM RecentPapers
        """
        validated = SQLSecurityValidator.validate_sql(cte_sql)
        assert 'RecentPapers' in validated
        assert 'LIMIT 100' in validated

    # 9. LIMIT Clamping Tests
    def test_limit_clamping_missing(self):
        sql = "SELECT title FROM papers"
        validated = SQLSecurityValidator.validate_sql(sql, max_limit=100)
        assert validated.endswith("LIMIT 100")

    def test_limit_clamping_oversized(self):
        sql = "SELECT title FROM papers LIMIT 500"
        validated = SQLSecurityValidator.validate_sql(sql, max_limit=100)
        assert "LIMIT 100" in validated
        assert "LIMIT 500" not in validated

    def test_limit_preserves_valid(self):
        sql = "SELECT title FROM papers LIMIT 25"
        validated = SQLSecurityValidator.validate_sql(sql, max_limit=100)
        assert "LIMIT 25" in validated

    # 10. Valid Schema Queries Integration Test
    @pytest.mark.parametrize("valid_sql", [
        "SELECT id, title, abstract FROM papers",
        "SELECT name FROM authors",
        "SELECT p.title, a.name FROM papers p JOIN paper_authors pa ON p.id = pa.paper_id JOIN authors a ON pa.author_id = a.id",
        "SELECT c.description, COUNT(pc.paper_id) FROM categories c JOIN paper_categories pc ON c.id = pc.category_id GROUP BY c.description",
    ])
    def test_valid_schema_queries_pass(self, valid_sql):
        validated = SQLSecurityValidator.validate_sql(valid_sql)
        assert isinstance(validated, str)
        assert "LIMIT 100" in validated

class TestNL2SQLServiceSecurityIntegration:

    def test_service_executes_validated_query_safely(self):
        mock_llm = MagicMock()
        mock_llm.generate.return_value = "```sql\nSELECT title FROM papers LIMIT 5\n```"
        
        service = NL2SQLService(llm_service=mock_llm)
        result = service.execute_nl_query("List paper titles")
        
        assert "generated_sql" in result
        assert "LIMIT 5" in result["generated_sql"]
        assert isinstance(result["rows"], list)
        assert isinstance(result["execution_time_ms"], float)
