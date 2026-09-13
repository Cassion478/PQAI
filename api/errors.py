"""
api/errors.py

Centralized safe error boundary for the PQAI API.

Responsibilities:
  - Define a controlled internal error taxonomy
  - Map internal exceptions to safe public-facing messages
  - Provide deterministic HTTP status codes
  - Never expose: API keys, credentials, SQL, stack traces,
    provider response bodies, internal filesystem paths
"""
import json
import logging
from typing import Optional

import psycopg
from fastapi import HTTPException
from fastapi.responses import JSONResponse

from generation.provider_errors import (
    classify_exception,
    TransientProviderError,
    PermanentProviderError,
)

logger = logging.getLogger("api.errors")

# ---------------------------------------------------------------------------
# Error taxonomy
# ---------------------------------------------------------------------------

# Maps error code → (http_status, safe public message)
ERROR_TAXONOMY = {
    "bad_request":              (400, "Invalid request."),
    "configuration_error":      (500, "Service configuration error."),
    "database_error":           (503, "Database service unavailable."),
    "provider_timeout":         (504, "Language model provider timed out."),
    "provider_rate_limit":      (429, "Language model provider rate limit reached."),
    "provider_unavailable":     (503, "Language model provider is temporarily unavailable."),
    "provider_authentication":  (502, "Language model provider authentication failed."),
    "internal_error":           (500, "Internal server error."),
}


def _safe_message(code: str) -> str:
    return ERROR_TAXONOMY.get(code, (500, "Internal server error."))[1]


def _http_status(code: str) -> int:
    return ERROR_TAXONOMY.get(code, (500, "Internal server error."))[0]


# ---------------------------------------------------------------------------
# Provider RuntimeError → error code mapping
#
# LLMService raises RuntimeError with sanitized message strings (Step 3).
# Map those safe message strings to structured error codes.
# ---------------------------------------------------------------------------

_RUNTIME_ERROR_MAP = {
    "provider failed with a non-retryable error":   "provider_authentication",
    "non-retryable error":                           "provider_authentication",
    "authentication failed":                         "provider_authentication",
    "evaluation judge provider failed":              "provider_unavailable",
    "strict mode prevents fallback":                 "configuration_error",
    "both primary and fallback providers failed":    "provider_unavailable",
    "no fallback is configured":                     "provider_unavailable",
    "no fallback configured":                        "provider_unavailable",
    "provider failed mid-stream":                    "provider_unavailable",
    "both primary and fallback streaming":           "provider_unavailable",
    "timed out":                                     "provider_timeout",
    "timeout":                                       "provider_timeout",
    "rate limit":                                    "provider_rate_limit",
    "429":                                           "provider_rate_limit",
    "503":                                           "provider_unavailable",
    "502":                                           "provider_unavailable",
    "500":                                           "provider_unavailable",
    "temporarily unavailable":                       "provider_unavailable",
}


def classify_runtime_error(exc: RuntimeError) -> str:
    """
    Map a sanitized RuntimeError from LLMService into an error taxonomy code.
    Uses only lowercase substring matching on the safe message — never on raw
    provider responses.
    """
    msg = str(exc).lower()
    for keyword, code in _RUNTIME_ERROR_MAP.items():
        if keyword.lower() in msg:
            return code
    return "internal_error"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def build_error_body(code: str, request_id: Optional[str] = None) -> dict:
    """
    Build the standardized error response body.
    Never includes raw exception data.
    """
    body: dict = {
        "error": {
            "code": code,
            "message": _safe_message(code),
        }
    }
    if request_id:
        body["error"]["request_id"] = request_id
    return body


def raise_http_error(code: str, request_id: Optional[str] = None) -> None:
    """
    Raise a FastAPI HTTPException with a sanitized structured body.
    Caller must not pass raw exception strings.
    """
    status = _http_status(code)
    detail = build_error_body(code, request_id)
    raise HTTPException(status_code=status, detail=detail)


def build_sse_error(code: str, request_id: Optional[str] = None) -> str:
    """
    Build a sanitized SSE error event string.
    Format: event: error\\ndata: <json>\\n\\n
    """
    payload = build_error_body(code, request_id)
    return f"event: error\ndata: {json.dumps(payload)}\n\n"


def handle_psycopg_error(exc: psycopg.Error, span=None, context: str = "") -> str:
    """
    Classify and log a psycopg database error safely.
    Returns the error taxonomy code.
    Never logs SQL, connection strings, or credentials.
    """
    # Log only the exception type, not the message (which may contain query/conn info)
    logger.error(
        f"Database error in {context}: {type(exc).__name__}"
    )
    if span:
        span.mark_failure("database_error")
    return "database_error"


def handle_runtime_error(exc: RuntimeError, span=None, context: str = "") -> str:
    """
    Classify and log a sanitized RuntimeError from LLMService.
    The RuntimeError messages from Step 3 are already sanitized —
    we log them at the appropriate level.
    Returns the error taxonomy code.
    """
    code = classify_runtime_error(exc)
    if code in ("provider_timeout", "provider_rate_limit", "provider_unavailable"):
        logger.warning(f"Provider failure in {context}: {code}")
    elif code == "provider_authentication":
        logger.error(f"Provider authentication failure in {context}.")
    elif code == "configuration_error":
        logger.error(f"Configuration error in {context}.")
    else:
        logger.error(f"LLM runtime error in {context}: {code}")
    if span:
        span.mark_failure(code)
    return code


def handle_value_error(exc: ValueError, span=None, context: str = "") -> str:
    """Log a validation error. Returns 'bad_request'."""
    logger.warning(f"Validation error in {context}: {type(exc).__name__}")
    if span:
        span.mark_failure("bad_request")
    return "bad_request"


def handle_unexpected_error(exc: Exception, span=None, context: str = "") -> str:
    """
    Handle completely unexpected exceptions.
    Log only the exception type — never the message, which could contain secrets.
    Returns 'internal_error'.
    """
    logger.error(
        f"Unexpected error in {context}: {type(exc).__name__}"
    )
    if span:
        span.mark_failure("internal_error")
    return "internal_error"
