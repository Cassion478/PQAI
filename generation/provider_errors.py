"""
generation/provider_errors.py

Safe, provider-independent error classification for LLM provider failures.

IMPORTANT:
- Never include raw exception messages in user-facing error text
- Never include API keys, auth headers, or provider credentials
- Only classify based on known safe error patterns
"""


class ProviderError(Exception):
    """Base class for classified provider errors."""
    pass


class TransientProviderError(ProviderError):
    """
    Eligible for fallback. Indicates a temporary upstream failure:
      - HTTP 429 (rate limit)
      - HTTP 500, 502, 503, 504 (server errors)
      - Connection timeout
      - Network connection failure
    """
    pass


class PermanentProviderError(ProviderError):
    """
    NOT eligible for fallback. Indicates a configuration or client error:
      - HTTP 401 / 403 (invalid API key, unauthorized)
      - HTTP 400 (bad request / invalid model / malformed prompt)
      - HTTP 404 (model not found)
      - Programming/schema errors
    """
    pass


# HTTP status codes that are transient (eligible for fallback)
TRANSIENT_HTTP_CODES = {429, 500, 502, 503, 504}

# HTTP status codes that are permanent (NOT eligible for fallback)
PERMANENT_HTTP_CODES = {400, 401, 403, 404, 422}


def classify_exception(exc: Exception) -> ProviderError:
    """
    Classify a raw provider exception into TransientProviderError or
    PermanentProviderError without exposing credentials or raw messages.

    Returns the appropriate ProviderError subclass to raise.
    """
    exc_str = str(type(exc).__name__).lower()
    exc_msg = str(exc)

    # --- requests library errors (used by Ollama) ---
    try:
        import requests
        if isinstance(exc, requests.exceptions.Timeout):
            return TransientProviderError("Provider request timed out.")
        if isinstance(exc, requests.exceptions.ConnectionError):
            return TransientProviderError("Provider connection failed.")
        if isinstance(exc, requests.exceptions.HTTPError):
            status = exc.response.status_code if exc.response is not None else None
            if status in TRANSIENT_HTTP_CODES:
                return TransientProviderError(f"Provider returned HTTP {status}.")
            if status in PERMANENT_HTTP_CODES:
                return PermanentProviderError(f"Provider returned HTTP {status} (non-retryable).")
            # Unknown HTTP error — treat as permanent to avoid accidental loops
            return PermanentProviderError("Provider returned an unexpected HTTP error.")
    except ImportError:
        pass

    # --- openai SDK errors (used by OpenAI, OpenRouter) ---
    try:
        from openai import (
            APITimeoutError,
            APIConnectionError,
            RateLimitError,
            InternalServerError,
            APIStatusError,
            AuthenticationError,
            BadRequestError,
        )
        if isinstance(exc, (APITimeoutError, APIConnectionError)):
            return TransientProviderError("Provider connection timed out.")
        if isinstance(exc, RateLimitError):
            return TransientProviderError("Provider rate limit reached.")
        if isinstance(exc, InternalServerError):
            return TransientProviderError("Provider internal server error.")
        if isinstance(exc, AuthenticationError):
            return PermanentProviderError("Provider authentication failed (non-retryable).")
        if isinstance(exc, BadRequestError):
            return PermanentProviderError("Provider rejected the request (non-retryable).")
        if isinstance(exc, APIStatusError):
            code = exc.status_code if hasattr(exc, "status_code") else None
            if code in TRANSIENT_HTTP_CODES:
                return TransientProviderError(f"Provider HTTP {code} error.")
            return PermanentProviderError(f"Provider HTTP {code} error (non-retryable).")
    except ImportError:
        pass

    # --- Google Generative AI errors (used by Gemini) ---
    # The google-genai SDK raises generic exceptions with status info in the message.
    # We must not trust the message text for classification since it may contain
    # sensitive data from the response body. Check by type name only.
    if "resourceexhausted" in exc_str or "quotaexceeded" in exc_str:
        return TransientProviderError("Provider quota exhausted.")
    if "unavailable" in exc_str or "deadlineexceeded" in exc_str:
        return TransientProviderError("Provider temporarily unavailable.")
    if "unauthenticated" in exc_str or "permissiondenied" in exc_str:
        return PermanentProviderError("Provider authentication failed (non-retryable).")
    if "invalidargument" in exc_str or "notfound" in exc_str:
        return PermanentProviderError("Provider rejected request (non-retryable).")

    # --- String-based fallback for HTTP status codes ---
    # Only used when we cannot determine the exception type structurally.
    # Check only for explicit status code patterns, not raw error messages.
    for code in TRANSIENT_HTTP_CODES:
        if f" {code} " in exc_msg or exc_msg.startswith(str(code)):
            return TransientProviderError(f"Provider transient error (HTTP {code}).")
    for code in PERMANENT_HTTP_CODES:
        if f" {code} " in exc_msg or exc_msg.startswith(str(code)):
            return PermanentProviderError(f"Provider permanent error (HTTP {code}).")

    # Default: treat unknown errors as permanent to prevent accidental retry loops
    return PermanentProviderError("Provider encountered an unexpected error.")
