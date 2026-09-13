import unittest
import os
from unittest.mock import patch
from pydantic import ValidationError

# We import get_config and AppConfig from utils.config, but we need to mock os.environ before
class TestConfig(unittest.TestCase):
    
    def setUp(self):
        self.env_patcher = patch.dict(os.environ, clear=True)
        self.mock_env = self.env_patcher.start()

    def tearDown(self):
        self.env_patcher.stop()

    def test_valid_openrouter_configuration(self):
        os.environ["LLM_PROVIDER"] = "openrouter"
        os.environ["OPENROUTER_API_KEY"] = "sk-or-123"
        from utils.config import AppConfig
        cfg = AppConfig()
        self.assertEqual(cfg.llm_provider, "openrouter")
        self.assertEqual(cfg.openrouter_api_key, "sk-or-123")

    def test_valid_openai_configuration(self):
        os.environ["LLM_PROVIDER"] = "openai"
        os.environ["OPENAI_API_KEY"] = "sk-123"
        from utils.config import AppConfig
        cfg = AppConfig()
        self.assertEqual(cfg.llm_provider, "openai")
        self.assertEqual(cfg.openai_api_key, "sk-123")

    def test_valid_gemini_configuration(self):
        os.environ["LLM_PROVIDER"] = "gemini"
        os.environ["GEMINI_API_KEY"] = "AIza-123"
        from utils.config import AppConfig
        cfg = AppConfig()
        self.assertEqual(cfg.llm_provider, "gemini")
        self.assertEqual(cfg.gemini_api_key, "AIza-123")

    def test_valid_ollama_configuration(self):
        os.environ["LLM_PROVIDER"] = "ollama"
        # No API key required for ollama
        from utils.config import AppConfig
        cfg = AppConfig()
        self.assertEqual(cfg.llm_provider, "ollama")

    def test_missing_api_key_for_active_provider(self):
        os.environ["LLM_PROVIDER"] = "openai"
        from utils.config import AppConfig
        with self.assertRaises(ValidationError) as context:
            AppConfig()
        self.assertIn("OpenAI API key is required", str(context.exception))

    def test_api_key_not_required_for_inactive_providers(self):
        os.environ["LLM_PROVIDER"] = "ollama"
        # We don't have OPENAI_API_KEY, but openai is not active, so it should not fail
        from utils.config import AppConfig
        cfg = AppConfig()
        self.assertEqual(cfg.llm_provider, "ollama")

    def test_invalid_provider(self):
        os.environ["LLM_PROVIDER"] = "magic_ai"
        from utils.config import AppConfig
        with self.assertRaises(ValidationError) as context:
            AppConfig()
        self.assertIn("Invalid provider: magic_ai", str(context.exception))

    def test_invalid_boolean(self):
        os.environ["CACHE_ENABLED"] = "not_a_bool"
        # wait, the default factory does `.lower() == "true"` so it just evaluates to False
        from utils.config import AppConfig
        cfg = AppConfig()
        self.assertFalse(cfg.cache_enabled)

    def test_invalid_integer(self):
        os.environ["RETRIEVAL_CACHE_MAX_ENTRIES"] = "not_an_int"
        from utils.config import AppConfig
        with self.assertRaises(ValidationError) as context:
            AppConfig()
        self.assertIn("Input should be a valid integer", str(context.exception))

    def test_invalid_negative_cache_size(self):
        os.environ["RETRIEVAL_CACHE_MAX_ENTRIES"] = "-10"
        from utils.config import AppConfig
        with self.assertRaises(ValidationError) as context:
            AppConfig()
        self.assertIn("Value must be non-negative", str(context.exception))

    def test_invalid_token_limit(self):
        os.environ["TOKEN_BUDGET"] = "-5"
        from utils.config import AppConfig
        with self.assertRaises(ValidationError) as context:
            AppConfig()
        self.assertIn("Value must be non-negative", str(context.exception))

    def test_invalid_timeout(self):
        os.environ["LLM_TIMEOUT"] = "-1"
        from utils.config import AppConfig
        with self.assertRaises(ValidationError) as context:
            AppConfig()
        self.assertIn("Value must be non-negative", str(context.exception))

    def test_valid_fallback_configuration(self):
        os.environ["LLM_PROVIDER"] = "openai"
        os.environ["OPENAI_API_KEY"] = "sk-123"
        os.environ["LLM_FALLBACK_ENABLED"] = "true"
        os.environ["LLM_FALLBACK_PROVIDER"] = "ollama"
        from utils.config import AppConfig
        cfg = AppConfig()
        self.assertTrue(cfg.llm_fallback_enabled)
        self.assertEqual(cfg.llm_fallback_provider, "ollama")

    def test_invalid_fallback_provider(self):
        os.environ["LLM_PROVIDER"] = "openai"
        os.environ["OPENAI_API_KEY"] = "sk-123"
        os.environ["LLM_FALLBACK_ENABLED"] = "true"
        os.environ["LLM_FALLBACK_PROVIDER"] = "unsupported_ai"
        from utils.config import AppConfig
        with self.assertRaises(ValidationError) as context:
            AppConfig()
        self.assertIn("Invalid provider: unsupported_ai", str(context.exception))

    def test_primary_and_fallback_cannot_be_identical(self):
        os.environ["LLM_PROVIDER"] = "ollama"
        os.environ["LLM_FALLBACK_ENABLED"] = "true"
        os.environ["LLM_FALLBACK_PROVIDER"] = "ollama"
        from utils.config import AppConfig
        with self.assertRaises(ValidationError) as context:
            AppConfig()
        self.assertIn("Primary generator provider and fallback provider cannot be identical", str(context.exception))

    def test_evaluation_strict_provider_configuration(self):
        os.environ["EVALUATION_STRICT_PROVIDER"] = "false"
        from utils.config import AppConfig
        cfg = AppConfig()
        self.assertFalse(cfg.evaluation_strict_provider)

    def test_secret_values_never_appear_in_sanitized_errors(self):
        os.environ["LLM_PROVIDER"] = "openai"
        os.environ["OPENAI_API_KEY"] = ""  # Missing key
        
        from utils.config import get_config
        with self.assertRaises(RuntimeError) as context:
            get_config()
            
        # The raw ValidationError dumps the dict, but get_config catches and sanitizes it
        error_msg = str(context.exception)
        self.assertNotIn("OPENAI_API_KEY", error_msg)
        self.assertIn("Required API key missing", error_msg)

if __name__ == "__main__":
    unittest.main()
