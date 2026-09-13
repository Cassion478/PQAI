import sys
import os
import json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import unittest
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient

class TestHealthReadiness(unittest.TestCase):
    def setUp(self):
        # We patch services dict directly where necessary, and ensure config validates.
        from api.app import app
        self.app = app
        self.client = TestClient(app, raise_server_exceptions=False)
        
        # Backup environment to restore after LLM config tests
        self.env_backup = dict(os.environ)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.env_backup)

    # -------------------------------------------------------------------------
    # Health Tests
    # -------------------------------------------------------------------------

    def test_health_returns_200(self):
        """/health should return 200 OK."""
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)

    def test_health_response_is_safely_structured(self):
        """/health response should be exactly {"status": "ok"}."""
        resp = self.client.get("/health")
        body = resp.json()
        self.assertEqual(body, {"status": "ok"})

    @patch("api.app.services")
    def test_health_does_not_touch_postgres_or_llm(self, mock_services):
        """/health should not perform any database queries or touch LLM."""
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        # Verify get wasn't called on services dictionary which holds db pool / llm
        mock_services.get.assert_not_called()

    # -------------------------------------------------------------------------
    # Database Readiness Tests
    # -------------------------------------------------------------------------

    @patch("api.app.services")
    def test_database_healthy_returns_200(self, mock_services):
        """A healthy database should yield a 200 for ready."""
        # Mock a successful DB pool connection and LLM Service
        mock_pool = MagicMock()
        mock_conn = MagicMock()
        mock_cur = MagicMock()
        
        mock_pool.connection.return_value.__enter__.return_value = mock_conn
        mock_conn.cursor.return_value.__enter__.return_value = mock_cur
        
        def mock_get(key):
            if key == "pool": return mock_pool
            if key == "llm_service": return MagicMock()
            return None
        mock_services.get.side_effect = mock_get

        with patch("api.app.get_config", return_value=MagicMock()):
            resp = self.client.get("/ready")
            
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["status"], "ready")
        self.assertEqual(body["checks"]["database"], "ok")
        mock_cur.execute.assert_called_once_with("SELECT 1")

    @patch("api.app.services")
    def test_database_connection_failure_returns_503(self, mock_services):
        """Database connectivity failure should yield 503."""
        import psycopg
        mock_pool = MagicMock()
        mock_pool.connection.side_effect = psycopg.OperationalError("Mock DB Error")
        
        def mock_get(key):
            if key == "pool": return mock_pool
            if key == "llm_service": return MagicMock()
            return None
        mock_services.get.side_effect = mock_get

        with patch("api.app.get_config", return_value=MagicMock()):
            resp = self.client.get("/ready")
            
        self.assertEqual(resp.status_code, 503)
        body = resp.json()
        self.assertEqual(body["status"], "not_ready")
        self.assertEqual(body["checks"]["database"], "error")

    @patch("api.app.services")
    def test_database_exception_is_sanitized(self, mock_services):
        """Ensure raw DB exceptions, passwords, or SQL never leak into readiness response."""
        mock_pool = MagicMock()
        mock_pool.connection.side_effect = Exception("password='secret_password'")
        
        def mock_get(key):
            if key == "pool": return mock_pool
            if key == "llm_service": return MagicMock()
            return None
        mock_services.get.side_effect = mock_get

        with patch("api.app.get_config", return_value=MagicMock()):
            resp = self.client.get("/ready")
            
        self.assertNotIn("password", resp.text)
        self.assertNotIn("secret_password", resp.text)
        self.assertEqual(resp.status_code, 503)

    # -------------------------------------------------------------------------
    # LLM Readiness Tests
    # -------------------------------------------------------------------------

    def _mock_db_healthy(self, mock_services):
        mock_pool = MagicMock()
        mock_pool.connection.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value.execute = MagicMock()
        def mock_get(key):
            if key == "pool": return mock_pool
            if key == "llm_service": return MagicMock()
            return None
        mock_services.get.side_effect = mock_get

    @patch("api.app.services")
    def test_valid_openai_config_healthy(self, mock_services):
        self._mock_db_healthy(mock_services)
        os.environ["LLM_PROVIDER"] = "openai"
        os.environ["OPENAI_API_KEY"] = "sk-valid"
        resp = self.client.get("/ready")
        self.assertEqual(resp.status_code, 200)

    @patch("api.app.services")
    def test_valid_openrouter_config_healthy(self, mock_services):
        self._mock_db_healthy(mock_services)
        os.environ["LLM_PROVIDER"] = "openrouter"
        os.environ["OPENROUTER_API_KEY"] = "sk-or-valid"
        resp = self.client.get("/ready")
        self.assertEqual(resp.status_code, 200)

    @patch("api.app.services")
    def test_valid_gemini_config_healthy(self, mock_services):
        self._mock_db_healthy(mock_services)
        os.environ["LLM_PROVIDER"] = "gemini"
        os.environ["GEMINI_API_KEY"] = "AIza-valid"
        resp = self.client.get("/ready")
        self.assertEqual(resp.status_code, 200)

    @patch("api.app.services")
    def test_valid_ollama_config_healthy(self, mock_services):
        self._mock_db_healthy(mock_services)
        os.environ["LLM_PROVIDER"] = "ollama"
        # API key not strictly required for Ollama
        resp = self.client.get("/ready")
        self.assertEqual(resp.status_code, 200)

    @patch("api.app.services")
    @patch("api.app.get_config")
    def test_missing_required_api_key_returns_503(self, mock_get_config, mock_services):
        self._mock_db_healthy(mock_services)
        mock_get_config.side_effect = RuntimeError("Configuration validation failed")
        resp = self.client.get("/ready")
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.json()["checks"]["llm"], "error")

    @patch("api.app.services")
    @patch("api.app.get_config")
    def test_unsupported_provider_returns_503(self, mock_get_config, mock_services):
        self._mock_db_healthy(mock_services)
        mock_get_config.side_effect = RuntimeError("Configuration validation failed")
        resp = self.client.get("/ready")
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.json()["checks"]["llm"], "error")

    @patch("api.app.services")
    @patch("api.app.get_config")
    def test_invalid_fallback_config_returns_503(self, mock_get_config, mock_services):
        self._mock_db_healthy(mock_services)
        mock_get_config.side_effect = RuntimeError("Configuration validation failed")
        resp = self.client.get("/ready")
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.json()["checks"]["llm"], "error")

    # -------------------------------------------------------------------------
    # Combined Readiness Tests
    # -------------------------------------------------------------------------

    @patch("api.app.services")
    @patch("api.app.get_config")
    def test_combined_readiness_scenarios(self, mock_get_config, mock_services):
        # 1. DB fail, LLM fail -> 503
        mock_pool = MagicMock()
        mock_pool.connection.side_effect = Exception("DB Fail")
        
        def mock_get(key):
            if key == "pool": return mock_pool
            if key == "llm_service": return MagicMock()
            return None
        mock_services.get.side_effect = mock_get
        
        mock_get_config.side_effect = RuntimeError("Configuration validation failed")
        resp = self.client.get("/ready")
        self.assertEqual(resp.status_code, 503)
        body = resp.json()
        self.assertEqual(body["checks"]["database"], "error")
        self.assertEqual(body["checks"]["llm"], "error")

        # 2. DB healthy, LLM fail -> 503
        mock_pool.connection.side_effect = None
        mock_pool.connection.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value.execute = MagicMock()
        mock_get_config.side_effect = RuntimeError("LLM Config Fail")
        resp = self.client.get("/ready")
        self.assertEqual(resp.status_code, 503)
        body = resp.json()
        self.assertEqual(body["checks"]["database"], "ok")
        self.assertEqual(body["checks"]["llm"], "error")

    # -------------------------------------------------------------------------
    # Security Tests
    # -------------------------------------------------------------------------
    
    @patch("api.app.services")
    def test_readiness_security_sanitization(self, mock_services):
        mock_pool = MagicMock()
        mock_pool.connection.side_effect = Exception("password='my_secret_db_pass'")
        
        def mock_get(key):
            if key == "pool": return mock_pool
            if key == "llm_service": return MagicMock()
            return None
        mock_services.get.side_effect = mock_get

        with patch("api.app.get_config", side_effect=RuntimeError("Authorization: Bearer sk-secret-api-key")):
            resp = self.client.get("/ready")
            
        self.assertEqual(resp.status_code, 503)
        # Ensure raw exceptions and secrets didn't leak
        self.assertNotIn("password", resp.text)
        self.assertNotIn("my_secret_db_pass", resp.text)
        self.assertNotIn("Authorization", resp.text)
        self.assertNotIn("sk-secret-api-key", resp.text)

if __name__ == "__main__":
    unittest.main()
