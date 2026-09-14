import sys
import unittest
from unittest.mock import MagicMock, patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from generation.sql_security import SQLSecurityValidator, ALLOWED_TABLES
from generation.sql_service import NL2SQLService, SCHEMA_PROMPT_REPRESENTATION
from api.schemas import NL2SQLRequest, NL2SQLResponse
from db.migrate import get_connection


class TestSQLSecurityValidator(unittest.TestCase):

    def test_valid_select_queries(self):
        valid_queries = [
            "SELECT count(*) FROM papers;",
            "SELECT p.id, p.title, c.description FROM papers p JOIN paper_categories pc ON p.id = pc.paper_id JOIN categories c ON pc.category_id = c.id WHERE c.id = 'cs.AI';",
            "WITH recent_papers AS (SELECT id, title FROM papers WHERE published_date >= '2024-01-01') SELECT * FROM recent_papers;",
            "```sql\nSELECT * FROM authors WHERE name ILIKE '%Smith%';\n```",
            "SELECT chunk_index, content FROM chunks WHERE token_count > 100 ORDER BY chunk_index ASC LIMIT 10"
        ]
        for q in valid_queries:
            sanitized = SQLSecurityValidator.validate_sql(q)
            self.assertTrue(sanitized.upper().startswith("SELECT") or sanitized.upper().startswith("WITH"))

    def test_reject_forbidden_operations(self):
        forbidden_queries = [
            "INSERT INTO papers (title) VALUES ('Hacked')",
            "UPDATE papers SET title = 'Hacked'",
            "DELETE FROM papers",
            "DROP TABLE papers",
            "ALTER TABLE papers ADD COLUMN hacked text",
            "TRUNCATE TABLE papers",
            "CREATE TABLE evil (id int)",
            "GRANT ALL ON papers TO PUBLIC",
            "REVOKE ALL ON papers FROM PUBLIC",
            "COPY papers TO '/tmp/out'",
            "EXEC pg_sleep(10)"
        ]
        for q in forbidden_queries:
            with self.assertRaises(ValueError, msg=f"Should have rejected: {q}"):
                SQLSecurityValidator.validate_sql(q)

    def test_reject_multi_statements(self):
        multi_queries = [
            "SELECT * FROM papers; DROP TABLE authors;",
            "SELECT 1; SELECT 2;",
            "SELECT count(*) FROM chunks; DELETE FROM chunks"
        ]
        for q in multi_queries:
            with self.assertRaises(ValueError, msg=f"Should have rejected multi-statement: {q}"):
                SQLSecurityValidator.validate_sql(q)

    def test_reject_comments_and_injection(self):
        comment_queries = [
            "SELECT * FROM papers -- comment",
            "SELECT * FROM papers /* comment */ WHERE 1=1"
        ]
        for q in comment_queries:
            with self.assertRaises(ValueError, msg=f"Should have rejected comments: {q}"):
                SQLSecurityValidator.validate_sql(q)

    def test_reject_unauthorized_tables(self):
        unauthorized_queries = [
            "SELECT * FROM pg_user",
            "SELECT * FROM information_schema.tables",
            "SELECT * FROM users",
            "SELECT p.id FROM papers p JOIN secret_table s ON p.id = s.id"
        ]
        for q in unauthorized_queries:
            with self.assertRaises(ValueError, msg=f"Should have rejected unauthorized table: {q}"):
                SQLSecurityValidator.validate_sql(q)

    def test_reject_empty_or_malformed(self):
        with self.assertRaises(ValueError):
            SQLSecurityValidator.validate_sql("")
        with self.assertRaises(ValueError):
            SQLSecurityValidator.validate_sql("   ")
        with self.assertRaises(ValueError):
            SQLSecurityValidator.validate_sql("```sql\n\n```")


class TestNL2SQLService(unittest.TestCase):

    def setUp(self):
        self.mock_llm = MagicMock()
        self.sql_service = NL2SQLService(llm_service=self.mock_llm)

    def test_schema_representation_validity(self):
        self.assertIn("TABLE papers", SCHEMA_PROMPT_REPRESENTATION)
        self.assertIn("TABLE authors", SCHEMA_PROMPT_REPRESENTATION)
        self.assertIn("TABLE paper_authors", SCHEMA_PROMPT_REPRESENTATION)
        self.assertIn("TABLE categories", SCHEMA_PROMPT_REPRESENTATION)
        self.assertIn("TABLE paper_categories", SCHEMA_PROMPT_REPRESENTATION)
        self.assertIn("TABLE chunks", SCHEMA_PROMPT_REPRESENTATION)
        self.assertIn("TABLE chunk_embeddings", SCHEMA_PROMPT_REPRESENTATION)

    def test_generate_sql_calls_llm(self):
        self.mock_llm.generate.return_value = "```sql\nSELECT count(*) FROM papers;\n```"
        sql = self.sql_service.generate_sql("How many papers exist?")
        self.assertIn("SELECT count(*)", sql)
        self.mock_llm.generate.assert_called_once()

    def test_execute_nl_query_success(self):
        self.mock_llm.generate.return_value = "```sql\nSELECT count(*) AS paper_count FROM papers;\n```"
        with get_connection() as conn:
            result = self.sql_service.execute_nl_query("How many papers exist?", conn=conn)

        self.assertEqual(result["query"], "How many papers exist?")
        self.assertEqual(result["generated_sql"], "SELECT count(*) AS paper_count FROM papers LIMIT 100")
        self.assertEqual(result["columns"], ["paper_count"])
        self.assertEqual(result["row_count"], 1)
        self.assertGreater(int(result["rows"][0][0]), 0)
        self.assertGreaterEqual(result["execution_time_ms"], 0.0)

    def test_execute_nl_query_security_rejection(self):
        self.mock_llm.generate.return_value = "```sql\nDROP TABLE papers;\n```"
        with get_connection() as conn:
            with self.assertRaises(ValueError) as ctx:
                self.sql_service.execute_nl_query("Delete all papers", conn=conn)
            self.assertTrue(any(word in str(ctx.exception) for word in ["Forbidden", "read-only", "SELECT"]))


class TestNL2SQLAPI(unittest.TestCase):

    def setUp(self):
        from api.app import app, services
        from unittest.mock import MagicMock
        self.mock_pool = MagicMock()
        self.mock_llm = MagicMock()
        services["pool"] = self.mock_pool
        services["llm_service"] = self.mock_llm
        services.pop("sql_service", None)

    @patch("generation.llm_service.LLMService.generate")
    def test_api_sql_endpoint_success(self, mock_generate):
        mock_generate.return_value = "```sql\nSELECT count(*) FROM papers;\n```"
        from fastapi.testclient import TestClient
        from api.app import app, services
        services["llm_service"].generate.return_value = "```sql\nSELECT count(*) FROM papers;\n```"

        client = TestClient(app)
        response = client.post("/sql", json={"query": "How many papers exist?"})
        
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["query"], "How many papers exist?")
        self.assertEqual(data["generated_sql"], "SELECT count(*) FROM papers LIMIT 100")
        self.assertIn("columns", data)
        self.assertIn("rows", data)

    @patch("generation.llm_service.LLMService.generate")
    def test_api_sql_endpoint_validation_failure(self, mock_generate):
        mock_generate.return_value = "```sql\nDELETE FROM papers;\n```"
        from fastapi.testclient import TestClient
        from api.app import app, services
        services["llm_service"].generate.return_value = "```sql\nDELETE FROM papers;\n```"

        client = TestClient(app)
        response = client.post("/sql", json={"query": "Delete all papers"})
        
        self.assertEqual(response.status_code, 400)
        data = response.json()
        self.assertIn("detail", data)

    def test_api_sql_endpoint_invalid_payload(self):
        from fastapi.testclient import TestClient
        from api.app import app, services

        client = TestClient(app)
        response = client.post("/sql", json={"query": ""}) # Empty string
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
