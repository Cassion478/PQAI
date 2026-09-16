import os
import logging
import time
import requests

from generation.provider_errors import classify_exception, TransientProviderError, PermanentProviderError

from utils.telemetry import get_tracer_span
from utils.metrics import pqai_llm_generation_seconds, OBSERVABILITY_ENABLED

logger = logging.getLogger(__name__)


def _build_client(provider: str, model_name: str):
    """
    Build (client, resolved_model_name) for a given provider string.
    Returns (client_object, model_name_string).
    Never logs API key values.
    """
    provider = provider.lower()

    if provider == "gemini":
        from google import genai
        gemini_key = os.getenv("GEMINI_API_KEY")
        client = genai.Client(api_key=gemini_key)
        return client, model_name or "gemini-3.5-flash"

    elif provider == "openai":
        from openai import OpenAI
        openai_key = os.getenv("OPENAI_API_KEY")
        client = OpenAI(api_key=openai_key)
        return client, model_name or "gpt-4o-mini"

    elif provider == "openrouter":
        from openai import OpenAI
        openrouter_key = os.getenv("OPENROUTER_API_KEY")
        client = OpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=openrouter_key,
        )
        return client, model_name or "openai/gpt-4o-mini"

    elif provider == "ollama":
        base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
        return ("ollama", base_url), model_name or "mistral:latest"

    else:
        return None, model_name or "mock-model"


def _call_generate(provider: str, client, model_name: str,
                   prompt: str, is_judge: bool = False) -> str:
    """
    Call the appropriate generate API for this provider.
    Raises the raw provider exception — caller is responsible for classification.
    """
    provider = provider.lower()
    start_time = time.perf_counter()

    with get_tracer_span("llm.generate") as span:
        span.set_attribute("pqai.llm.provider", provider)
        span.set_attribute("pqai.llm.model", model_name)
        span.set_attribute("pqai.llm.is_judge", is_judge)

        try:
            if provider == "gemini":
                time.sleep(4)  # Respect free tier rate limits (15 RPM)
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt
                )
                res = response.text

            elif provider in ("openai", "openrouter"):
                response = client.chat.completions.create(
                    model=model_name,
                    messages=[
                        {"role": "system", "content": "You are a helpful research assistant."},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.0
                )
                res = response.choices[0].message.content or ""

            elif provider == "ollama":
                client_tuple, base_url = client
                url = f"{base_url}/api/generate"
                payload = {
                    "model": model_name,
                    "prompt": prompt,
                    "stream": False
                }
                if is_judge:
                    payload["format"] = "json"
                response = requests.post(url, json=payload, timeout=120)
                response.raise_for_status()
                res = response.json().get("response", "")

            else:
                res = f"This is a mock response. I would have answered: {prompt[:50]}"

            return res
        finally:
            if OBSERVABILITY_ENABLED:
                duration = time.perf_counter() - start_time
                pqai_llm_generation_seconds.labels(
                    provider=provider, model=model_name
                ).observe(duration)



def _call_generate_stream(provider: str, client, model_name: str, prompt: str):
    """
    Generator that yields string tokens from the provider.
    Raises the raw provider exception for the caller to handle.
    """
    import json as _json
    provider = provider.lower()

    if provider == "gemini":
        response = client.models.generate_content_stream(
            model=model_name,
            contents=prompt
        )
        for chunk in response:
            if chunk.text:
                yield chunk.text

    elif provider in ("openai", "openrouter"):
        response = client.chat.completions.create(
            model=model_name,
            messages=[
                {"role": "system", "content": "You are a helpful research assistant."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.0,
            stream=True
        )
        for chunk in response:
            if chunk.choices and chunk.choices[0].delta and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    elif provider == "ollama":
        client_tuple, base_url = client
        url = f"{base_url}/api/generate"
        payload = {
            "model": model_name,
            "prompt": prompt,
            "stream": True
        }
        response = requests.post(url, json=payload, stream=True, timeout=120)
        response.raise_for_status()
        for line in response.iter_lines():
            if line:
                data = _json.loads(line)
                if "response" in data:
                    yield data["response"]

    else:
        yield "This is a mock streamed response."


class LLMService:
    """
    LLM generation service with explicit provider fallback support.

    Architecture:
      - Primary provider = configured via GENERATOR_PROVIDER / JUDGE_PROVIDER
      - Fallback provider = configured via LLM_FALLBACK_PROVIDER (generator only)
      - Evaluation judge uses JUDGE_PROVIDER and respects EVALUATION_STRICT_PROVIDER
      - Fallback is never silently injected into judge calls
    """

    def __init__(self, role: str = "generator"):
        self.role = role.upper()  # "GENERATOR" or "JUDGE"

        # Resolve primary provider/model (role-specific then general)
        self.provider = (
            os.getenv(f"{self.role}_PROVIDER")
            or os.getenv("LLM_PROVIDER")
        )
        self.model_name = (
            os.getenv(f"{self.role}_MODEL")
            or os.getenv("LLM_MODEL")
        )

        # Autodetect if not set
        if not self.provider:
            gemini_key = os.getenv("GEMINI_API_KEY")
            openai_key = os.getenv("OPENAI_API_KEY")
            if gemini_key:
                self.provider = "gemini"
            elif openai_key:
                self.provider = "openai"
            else:
                self.provider = "mock"

        self.provider = self.provider.lower()
        self.client, self.model_name = _build_client(self.provider, self.model_name)

        # --- Fallback setup (generator only) ---
        # Judges must never silently inherit generator fallback configuration.
        self._fallback_provider = None
        self._fallback_model = None
        self._fallback_client = None
        self._fallback_enabled = False
        self._evaluation_strict = os.getenv("EVALUATION_STRICT_PROVIDER", "true").lower() == "true"

        if self.role == "GENERATOR":
            fb_enabled = os.getenv("LLM_FALLBACK_ENABLED", "false").lower() == "true"
            fb_provider = os.getenv("LLM_FALLBACK_PROVIDER", "").lower()
            fb_model = os.getenv("LLM_FALLBACK_MODEL", "")

            if fb_enabled and fb_provider and fb_provider != self.provider:
                self._fallback_enabled = True
                self._fallback_provider = fb_provider
                self._fallback_client, self._fallback_model = _build_client(fb_provider, fb_model or None)

    def _build_prompt(self, query: str, context: str, is_judge: bool) -> str:
        if is_judge:
            return f"{query}\n\n{context}"
        return (
            f"You are a scientific research assistant.\n"
            f"Use the following retrieved context to answer the question.\n"
            f"If the context does not contain the answer, politely state that you do not have enough information.\n\n"
            f"CRITICAL INSTRUCTION FOR CITATIONS:\n"
            f"You MUST cite your factual claims using the exact source numbers provided in brackets, e.g., [1] or [2].\n"
            f"Only use source numbers that actually exist in the context.\n"
            f"Never invent source IDs. Do not fabricate papers, authors, titles, or findings.\n"
            f"Do not use multiple incompatible citation formats. Use ONLY [N].\n\n"
            f"Context:\n{context}\n\n"
            f"Question:\n{query}"
        )

    def generate(self, query: str, context: str, is_judge: bool = False,
                 span=None) -> str:
        """
        Generate a response using the primary provider with optional fallback.

        Rules:
          - is_judge=True: fallback is NEVER used (evaluation strict isolation)
          - Fallback only fires for TransientProviderError
          - No retry loops: primary -> (optionally) fallback -> done
        """
        if not self.client:
            return f"This is a mock response because no valid provider was found. I would have answered: {query}"

        prompt = self._build_prompt(query, context, is_judge)

        # Attempt primary
        try:
            result = _call_generate(self.provider, self.client, self.model_name,
                                    prompt, is_judge=is_judge)
            if span:
                span.provider = self.provider
                span.model = self.model_name
                span.fallback_used = False
            return result

        except Exception as exc:
            classified = classify_exception(exc)

            # Evaluation strict mode: never fallback for judge calls
            if is_judge and self._evaluation_strict:
                logger.error(
                    f"Judge provider '{self.provider}' failed. "
                    f"Strict evaluation mode is ON — fallback will NOT be used."
                )
                raise RuntimeError("Evaluation judge provider failed. Strict mode prevents fallback.") from None

            # Non-transient errors: don't attempt fallback
            if isinstance(classified, PermanentProviderError):
                logger.error(
                    f"Primary provider '{self.provider}' failed with permanent error. "
                    f"Fallback will NOT be attempted."
                )
                raise RuntimeError("LLM provider failed with a non-retryable error.") from None

            # Transient error: attempt fallback if configured
            logger.warning(
                f"Primary provider '{self.provider}' failed transiently. "
                f"{'Attempting fallback.' if self._fallback_enabled else 'No fallback configured.'}"
            )

            if not self._fallback_enabled:
                raise RuntimeError("LLM provider failed. No fallback is configured.") from None

            try:
                result = _call_generate(
                    self._fallback_provider, self._fallback_client,
                    self._fallback_model, prompt, is_judge=False
                )
                logger.info(f"Fallback provider '{self._fallback_provider}' succeeded.")
                if span:
                    span.provider = self.provider
                    span.model = self.model_name
                    span.fallback_used = True
                    span.fallback_provider = self._fallback_provider
                return result
            except Exception as fallback_exc:
                logger.error(
                    f"Fallback provider '{self._fallback_provider}' also failed. "
                    f"Both providers unavailable."
                )
                raise RuntimeError("Both primary and fallback providers failed.") from None

    def generate_stream(self, query: str, context: str, span=None):
        """
        Stream tokens using the primary provider.

        Fallback rules for streaming:
          - Fallback is attempted ONLY if primary fails BEFORE yielding any tokens.
          - If primary fails AFTER yielding tokens, fallback is NOT attempted
            (would produce a duplicate/corrupted answer).
          - In the post-token failure case, the caller (rag_service) handles the error.
        """
        if not self.client:
            yield "This is a mock streamed response."
            return

        prompt = self._build_prompt(query, context, is_judge=False)

        # Try primary
        tokens_emitted = 0
        try:
            for token in _call_generate_stream(self.provider, self.client, self.model_name, prompt):
                tokens_emitted += 1
                if span and tokens_emitted == 1:
                    span.provider = self.provider
                    span.model = self.model_name
                    span.fallback_used = False
                yield token
            return  # Primary completed successfully

        except Exception as exc:
            classified = classify_exception(exc)

            # If we've already emitted tokens, we cannot safely fallback
            if tokens_emitted > 0:
                logger.error(
                    f"Primary provider '{self.provider}' failed after {tokens_emitted} token(s). "
                    f"Fallback NOT attempted to prevent duplicate output."
                )
                # Re-raise so rag_service.stream_answer can emit an SSE error event
                raise RuntimeError("Provider failed mid-stream.") from None

            # Before first token: check if fallback is applicable
            if isinstance(classified, PermanentProviderError):
                logger.error(
                    f"Primary provider '{self.provider}' failed with permanent error "
                    f"before streaming. Fallback will NOT be attempted."
                )
                raise RuntimeError("LLM provider failed with a non-retryable error.") from None

            logger.warning(
                f"Primary provider '{self.provider}' failed before first token. "
                f"{'Attempting streaming fallback.' if self._fallback_enabled else 'No fallback configured.'}"
            )

            if not self._fallback_enabled:
                raise RuntimeError("LLM provider failed. No fallback configured.") from None

            # Attempt fallback stream
            try:
                for token in _call_generate_stream(
                    self._fallback_provider, self._fallback_client,
                    self._fallback_model, prompt
                ):
                    if span and tokens_emitted == 0:
                        span.provider = self.provider
                        span.model = self.model_name
                        span.fallback_used = True
                        span.fallback_provider = self._fallback_provider
                    tokens_emitted += 1
                    yield token
            except Exception:
                logger.error(
                    f"Fallback provider '{self._fallback_provider}' also failed during streaming."
                )
                raise RuntimeError("Both primary and fallback streaming providers failed.") from None
