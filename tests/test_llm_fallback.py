import sys
import os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import unittest
from unittest.mock import patch, MagicMock, call

from generation.provider_errors import (
    classify_exception,
    TransientProviderError,
    PermanentProviderError,
)


# ---------------------------------------------------------------------------
# Error classification tests
# ---------------------------------------------------------------------------

class TestProviderErrorClassification(unittest.TestCase):

    def test_requests_timeout_is_transient(self):
        import requests
        exc = requests.exceptions.Timeout("timed out")
        result = classify_exception(exc)
        self.assertIsInstance(result, TransientProviderError)

    def test_requests_connection_error_is_transient(self):
        import requests
        exc = requests.exceptions.ConnectionError("connection refused")
        result = classify_exception(exc)
        self.assertIsInstance(result, TransientProviderError)

    def test_requests_http_429_is_transient(self):
        import requests
        resp = MagicMock()
        resp.status_code = 429
        exc = requests.exceptions.HTTPError(response=resp)
        result = classify_exception(exc)
        self.assertIsInstance(result, TransientProviderError)

    def test_requests_http_500_is_transient(self):
        import requests
        resp = MagicMock()
        resp.status_code = 500
        exc = requests.exceptions.HTTPError(response=resp)
        result = classify_exception(exc)
        self.assertIsInstance(result, TransientProviderError)

    def test_requests_http_503_is_transient(self):
        import requests
        resp = MagicMock()
        resp.status_code = 503
        exc = requests.exceptions.HTTPError(response=resp)
        result = classify_exception(exc)
        self.assertIsInstance(result, TransientProviderError)

    def test_requests_http_401_is_permanent(self):
        import requests
        resp = MagicMock()
        resp.status_code = 401
        exc = requests.exceptions.HTTPError(response=resp)
        result = classify_exception(exc)
        self.assertIsInstance(result, PermanentProviderError)

    def test_requests_http_403_is_permanent(self):
        import requests
        resp = MagicMock()
        resp.status_code = 403
        exc = requests.exceptions.HTTPError(response=resp)
        result = classify_exception(exc)
        self.assertIsInstance(result, PermanentProviderError)

    def test_requests_http_400_is_permanent(self):
        import requests
        resp = MagicMock()
        resp.status_code = 400
        exc = requests.exceptions.HTTPError(response=resp)
        result = classify_exception(exc)
        self.assertIsInstance(result, PermanentProviderError)

    def test_openai_timeout_is_transient(self):
        try:
            from openai import APITimeoutError
            exc = APITimeoutError(request=MagicMock())
            result = classify_exception(exc)
            self.assertIsInstance(result, TransientProviderError)
        except ImportError:
            self.skipTest("openai not installed")

    def test_openai_rate_limit_is_transient(self):
        try:
            from openai import RateLimitError
            exc = RateLimitError("rate limit", response=MagicMock(), body={})
            result = classify_exception(exc)
            self.assertIsInstance(result, TransientProviderError)
        except ImportError:
            self.skipTest("openai not installed")

    def test_openai_auth_error_is_permanent(self):
        try:
            from openai import AuthenticationError
            exc = AuthenticationError("unauthorized", response=MagicMock(), body={})
            result = classify_exception(exc)
            self.assertIsInstance(result, PermanentProviderError)
        except ImportError:
            self.skipTest("openai not installed")

    def test_openai_bad_request_is_permanent(self):
        try:
            from openai import BadRequestError
            exc = BadRequestError("bad request", response=MagicMock(), body={})
            result = classify_exception(exc)
            self.assertIsInstance(result, PermanentProviderError)
        except ImportError:
            self.skipTest("openai not installed")

    def test_unknown_exception_is_permanent(self):
        exc = ValueError("some unexpected error")
        result = classify_exception(exc)
        self.assertIsInstance(result, PermanentProviderError)

    def test_error_message_never_contains_api_key(self):
        exc = ValueError("sk-1234abcd key=OPENAI_API_KEY")
        result = classify_exception(exc)
        # The classified error message must not propagate the raw exception string
        self.assertNotIn("sk-1234", str(result))
        self.assertNotIn("OPENAI_API_KEY", str(result))


# ---------------------------------------------------------------------------
# LLMService fallback integration tests
# ---------------------------------------------------------------------------

class TestLLMServiceFallback(unittest.TestCase):

    def _env(self, provider="ollama", fb_enabled="false", fb_provider="",
             strict="true", role="GENERATOR"):
        return {
            f"{role}_PROVIDER": provider,
            f"{role}_MODEL": "test-model",
            "LLM_FALLBACK_ENABLED": fb_enabled,
            "LLM_FALLBACK_PROVIDER": fb_provider,
            "LLM_FALLBACK_MODEL": "fallback-model",
            "EVALUATION_STRICT_PROVIDER": strict,
            "OLLAMA_BASE_URL": "http://localhost:11434",
        }

    def test_primary_success_no_fallback_called(self):
        env = self._env(provider="ollama", fb_enabled="true", fb_provider="mock")
        with patch.dict(os.environ, env, clear=False):
            from generation.llm_service import LLMService, _call_generate
            svc = LLMService(role="generator")

            with patch("generation.llm_service._call_generate", return_value="primary result") as mock_call:
                result = svc.generate("q", "ctx")
                self.assertEqual(result, "primary result")
                # Only called once (no fallback)
                self.assertEqual(mock_call.call_count, 1)

    def test_primary_timeout_triggers_fallback(self):
        import requests
        env = self._env(provider="ollama", fb_enabled="true", fb_provider="mock")
        with patch.dict(os.environ, env, clear=False):
            from generation.llm_service import LLMService
            svc = LLMService(role="generator")

            call_count = [0]
            def side_effect(*args, **kwargs):
                call_count[0] += 1
                if call_count[0] == 1:
                    raise requests.exceptions.Timeout("timed out")
                return "fallback result"

            with patch("generation.llm_service._call_generate", side_effect=side_effect):
                result = svc.generate("q", "ctx")
                self.assertEqual(result, "fallback result")
                self.assertEqual(call_count[0], 2)  # primary + fallback

    def test_primary_429_triggers_fallback(self):
        import requests
        env = self._env(provider="ollama", fb_enabled="true", fb_provider="mock")
        with patch.dict(os.environ, env, clear=False):
            from generation.llm_service import LLMService
            svc = LLMService(role="generator")

            resp = MagicMock()
            resp.status_code = 429
            call_count = [0]
            def side_effect(*args, **kwargs):
                call_count[0] += 1
                if call_count[0] == 1:
                    raise requests.exceptions.HTTPError(response=resp)
                return "fallback result"

            with patch("generation.llm_service._call_generate", side_effect=side_effect):
                result = svc.generate("q", "ctx")
                self.assertEqual(result, "fallback result")

    def test_primary_503_triggers_fallback(self):
        import requests
        env = self._env(provider="ollama", fb_enabled="true", fb_provider="mock")
        with patch.dict(os.environ, env, clear=False):
            from generation.llm_service import LLMService
            svc = LLMService(role="generator")

            resp = MagicMock()
            resp.status_code = 503
            call_count = [0]
            def side_effect(*args, **kwargs):
                call_count[0] += 1
                if call_count[0] == 1:
                    raise requests.exceptions.HTTPError(response=resp)
                return "fallback result"

            with patch("generation.llm_service._call_generate", side_effect=side_effect):
                result = svc.generate("q", "ctx")
                self.assertEqual(result, "fallback result")

    def test_auth_failure_does_not_trigger_fallback(self):
        import requests
        env = self._env(provider="ollama", fb_enabled="true", fb_provider="mock")
        with patch.dict(os.environ, env, clear=False):
            from generation.llm_service import LLMService
            svc = LLMService(role="generator")

            resp = MagicMock()
            resp.status_code = 401
            call_count = [0]
            def side_effect(*args, **kwargs):
                call_count[0] += 1
                raise requests.exceptions.HTTPError(response=resp)

            with patch("generation.llm_service._call_generate", side_effect=side_effect):
                with self.assertRaises(RuntimeError) as ctx:
                    svc.generate("q", "ctx")
                # Only one call — no fallback on 401
                self.assertEqual(call_count[0], 1)
                self.assertNotIn("sk-", str(ctx.exception))
                self.assertNotIn("API_KEY", str(ctx.exception))

    def test_fallback_not_attempted_when_disabled(self):
        import requests
        env = self._env(provider="ollama", fb_enabled="false")
        with patch.dict(os.environ, env, clear=False):
            from generation.llm_service import LLMService
            svc = LLMService(role="generator")

            resp = MagicMock()
            resp.status_code = 503
            def side_effect(*args, **kwargs):
                raise requests.exceptions.HTTPError(response=resp)

            with patch("generation.llm_service._call_generate", side_effect=side_effect):
                with self.assertRaises(RuntimeError):
                    svc.generate("q", "ctx")

    def test_both_fail_raises_sanitized_error(self):
        import requests
        env = self._env(provider="ollama", fb_enabled="true", fb_provider="mock")
        with patch.dict(os.environ, env, clear=False):
            from generation.llm_service import LLMService
            svc = LLMService(role="generator")

            resp = MagicMock()
            resp.status_code = 503
            def side_effect(*args, **kwargs):
                raise requests.exceptions.HTTPError(response=resp)

            with patch("generation.llm_service._call_generate", side_effect=side_effect):
                with self.assertRaises(RuntimeError) as ctx:
                    svc.generate("q", "ctx")
                # Sanitized — no raw exception content
                self.assertNotIn("sk-", str(ctx.exception))
                self.assertNotIn("API_KEY", str(ctx.exception))
                self.assertNotIn("Authorization", str(ctx.exception))

    def test_no_retry_loop(self):
        """Primary -> fallback: exactly 2 calls total, not more."""
        import requests
        env = self._env(provider="ollama", fb_enabled="true", fb_provider="mock")
        with patch.dict(os.environ, env, clear=False):
            from generation.llm_service import LLMService
            svc = LLMService(role="generator")

            resp = MagicMock()
            resp.status_code = 503
            call_count = [0]
            def side_effect(*args, **kwargs):
                call_count[0] += 1
                raise requests.exceptions.HTTPError(response=resp)

            with patch("generation.llm_service._call_generate", side_effect=side_effect):
                with self.assertRaises(RuntimeError):
                    svc.generate("q", "ctx")
                # Exactly 2: primary + one fallback attempt, no loops
                self.assertEqual(call_count[0], 2)


# ---------------------------------------------------------------------------
# Evaluation strict mode tests
# ---------------------------------------------------------------------------

class TestEvaluationStrictMode(unittest.TestCase):

    def test_judge_never_uses_fallback_in_strict_mode(self):
        """When EVALUATION_STRICT_PROVIDER=true, judge failures raise instead of falling back."""
        import requests
        env = {
            "JUDGE_PROVIDER": "ollama",
            "JUDGE_MODEL": "test-model",
            "LLM_FALLBACK_ENABLED": "true",
            "LLM_FALLBACK_PROVIDER": "mock",
            "LLM_FALLBACK_MODEL": "fallback-model",
            "EVALUATION_STRICT_PROVIDER": "true",
            "OLLAMA_BASE_URL": "http://localhost:11434",
        }
        with patch.dict(os.environ, env, clear=False):
            from generation.llm_service import LLMService
            judge = LLMService(role="judge")
            # Judge should not have fallback enabled even if LLM_FALLBACK_ENABLED=true
            self.assertFalse(judge._fallback_enabled)

    def test_judge_provider_config_is_isolated(self):
        """Changing generator fallback config must not affect judge."""
        env = {
            "GENERATOR_PROVIDER": "openai",
            "GENERATOR_MODEL": "gpt-4",
            "JUDGE_PROVIDER": "ollama",
            "JUDGE_MODEL": "qwen",
            "LLM_FALLBACK_ENABLED": "true",
            "LLM_FALLBACK_PROVIDER": "mock",
            "OPENAI_API_KEY": "sk-fake",
            "OLLAMA_BASE_URL": "http://localhost:11434",
            "EVALUATION_STRICT_PROVIDER": "true",
        }
        with patch.dict(os.environ, env, clear=False):
            from generation.llm_service import LLMService
            gen = LLMService(role="generator")
            judge = LLMService(role="judge")

            self.assertEqual(gen.provider, "openai")
            self.assertEqual(judge.provider, "ollama")
            self.assertTrue(gen._fallback_enabled)
            self.assertFalse(judge._fallback_enabled)

    def test_generator_failure_cannot_swap_to_judge_provider(self):
        """Generator fallback path must never reference JUDGE_PROVIDER."""
        import requests
        env = {
            "GENERATOR_PROVIDER": "ollama",
            "JUDGE_PROVIDER": "openai",
            "JUDGE_MODEL": "gpt-4",
            "LLM_FALLBACK_ENABLED": "true",
            "LLM_FALLBACK_PROVIDER": "mock",
            "LLM_FALLBACK_MODEL": "fallback-model",
            "OPENAI_API_KEY": "sk-fake",
            "OLLAMA_BASE_URL": "http://localhost:11434",
        }
        with patch.dict(os.environ, env, clear=False):
            from generation.llm_service import LLMService
            gen = LLMService(role="generator")
            # Fallback provider must be "mock", not "openai" (the judge provider)
            self.assertEqual(gen._fallback_provider, "mock")
            self.assertNotEqual(gen._fallback_provider, "openai")


# ---------------------------------------------------------------------------
# Streaming fallback tests
# ---------------------------------------------------------------------------

class TestStreamingFallback(unittest.TestCase):

    def _make_service(self, fb_enabled="false", fb_provider="mock"):
        env = {
            "GENERATOR_PROVIDER": "ollama",
            "GENERATOR_MODEL": "test",
            "LLM_FALLBACK_ENABLED": fb_enabled,
            "LLM_FALLBACK_PROVIDER": fb_provider,
            "LLM_FALLBACK_MODEL": "fallback-model",
            "OLLAMA_BASE_URL": "http://localhost:11434",
        }
        with patch.dict(os.environ, env, clear=False):
            from generation.llm_service import LLMService
            return LLMService(role="generator")

    def test_streaming_primary_success_no_fallback(self):
        """Primary streams successfully — fallback is never touched."""
        env = {
            "GENERATOR_PROVIDER": "ollama",
            "GENERATOR_MODEL": "test",
            "LLM_FALLBACK_ENABLED": "true",
            "LLM_FALLBACK_PROVIDER": "mock",
            "LLM_FALLBACK_MODEL": "fallback-model",
            "OLLAMA_BASE_URL": "http://localhost:11434",
        }
        with patch.dict(os.environ, env, clear=False):
            from generation.llm_service import LLMService
            svc = LLMService(role="generator")

            call_count = [0]
            def fake_stream(*args, **kwargs):
                call_count[0] += 1
                yield "token1"
                yield " token2"

            with patch("generation.llm_service._call_generate_stream", side_effect=fake_stream):
                tokens = list(svc.generate_stream("q", "ctx"))
            self.assertEqual(tokens, ["token1", " token2"])
            self.assertEqual(call_count[0], 1)  # Only primary called

    def test_streaming_failure_before_first_token_triggers_fallback(self):
        """Primary fails before yielding any tokens → fallback is attempted."""
        import requests
        env = {
            "GENERATOR_PROVIDER": "ollama",
            "GENERATOR_MODEL": "test",
            "LLM_FALLBACK_ENABLED": "true",
            "LLM_FALLBACK_PROVIDER": "mock",
            "LLM_FALLBACK_MODEL": "fallback-model",
            "OLLAMA_BASE_URL": "http://localhost:11434",
        }
        with patch.dict(os.environ, env, clear=False):
            from generation.llm_service import LLMService
            svc = LLMService(role="generator")

            resp = MagicMock()
            resp.status_code = 503
            call_count = [0]

            def fake_stream(*args, **kwargs):
                call_count[0] += 1
                if call_count[0] == 1:
                    raise requests.exceptions.HTTPError(response=resp)
                yield "fallback_token"

            with patch("generation.llm_service._call_generate_stream", side_effect=fake_stream):
                tokens = list(svc.generate_stream("q", "ctx"))

            self.assertEqual(tokens, ["fallback_token"])
            self.assertEqual(call_count[0], 2)  # primary failed + fallback succeeded

    def test_streaming_failure_after_tokens_does_not_fallback(self):
        """Primary emits tokens then fails — fallback MUST NOT be attempted."""
        import requests
        env = {
            "GENERATOR_PROVIDER": "ollama",
            "GENERATOR_MODEL": "test",
            "LLM_FALLBACK_ENABLED": "true",
            "LLM_FALLBACK_PROVIDER": "mock",
            "LLM_FALLBACK_MODEL": "fallback-model",
            "OLLAMA_BASE_URL": "http://localhost:11434",
        }
        with patch.dict(os.environ, env, clear=False):
            from generation.llm_service import LLMService
            svc = LLMService(role="generator")

            resp = MagicMock()
            resp.status_code = 503
            call_count = [0]

            def fake_stream(*args, **kwargs):
                call_count[0] += 1
                yield "token1"  # First token emitted
                raise requests.exceptions.HTTPError(response=resp)  # Then fails

            with patch("generation.llm_service._call_generate_stream", side_effect=fake_stream):
                gen = svc.generate_stream("q", "ctx")
                first = next(gen)
                self.assertEqual(first, "token1")
                # The next call must raise RuntimeError, not silently fallback
                with self.assertRaises(RuntimeError):
                    next(gen)

            # Only ONE call — no fallback was attempted
            self.assertEqual(call_count[0], 1)


# ---------------------------------------------------------------------------
# Telemetry fallback fields
# ---------------------------------------------------------------------------

class TestFallbackTelemetry(unittest.TestCase):

    def test_fallback_not_used_when_primary_succeeds(self):
        from utils.telemetry import new_span
        span = new_span()
        span.fallback_used = False
        span.end()

        import json
        import logging
        with self.assertLogs("pqai.telemetry", level="INFO") as captured:
            span.emit()
        payload = json.loads(captured.output[0].split("INFO:pqai.telemetry:")[1])
        self.assertFalse(payload["fallback_used"])
        self.assertNotIn("fallback_provider", payload)

    def test_fallback_recorded_when_used(self):
        from utils.telemetry import new_span
        import json
        span = new_span()
        span.fallback_used = True
        span.fallback_provider = "ollama"
        span.end()

        with self.assertLogs("pqai.telemetry", level="INFO") as captured:
            span.emit()
        payload = json.loads(captured.output[0].split("INFO:pqai.telemetry:")[1])
        self.assertTrue(payload["fallback_used"])
        self.assertEqual(payload["fallback_provider"], "ollama")

    def test_no_secrets_in_telemetry(self):
        from utils.telemetry import new_span
        span = new_span()
        span.provider = "openrouter"
        span.fallback_provider = "ollama"
        span.fallback_used = True
        span.end()

        with self.assertLogs("pqai.telemetry", level="INFO") as captured:
            span.emit()
        output = captured.output[0]
        self.assertNotIn("sk-", output)
        self.assertNotIn("API_KEY", output)
        self.assertNotIn("Authorization", output)


if __name__ == "__main__":
    unittest.main()
