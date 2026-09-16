"""
utils/telemetry.py

Lightweight structured telemetry for the PQAI RAG pipeline.

Design principles:
  - No external telemetry servers (no Prometheus, OpenTelemetry, etc.)
  - Standard Python logging only
  - Secrets/credentials are NEVER recorded
  - One structured JSON summary event per request
  - Monotonic high-resolution timer (time.perf_counter)
"""
import time
import uuid
import logging
import json
from dataclasses import dataclass, field
from typing import Optional

import os
from contextlib import contextmanager

logger = logging.getLogger("pqai.telemetry")

OBSERVABILITY_ENABLED = os.getenv("OBSERVABILITY_ENABLED", "true").lower() == "true"

try:
    if OBSERVABILITY_ENABLED:
        from opentelemetry import trace
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
        from opentelemetry.sdk.trace.sampling import TraceIdRatioBased

        sampling_rate = float(os.getenv("OTEL_SAMPLING_RATE", "1.0"))
        sampler = TraceIdRatioBased(sampling_rate)
        provider = TracerProvider(sampler=sampler)

        processor = BatchSpanProcessor(ConsoleSpanExporter())
        provider.add_span_processor(processor)
        trace.set_tracer_provider(provider)

        tracer = trace.get_tracer("pqai.tracer")
    else:
        tracer = None
except Exception as e:
    logger.warning(f"Failed to initialize OpenTelemetry: {e}")
    tracer = None

class DummySpan:
    def set_attribute(self, *args, **kwargs): pass
    def record_exception(self, *args, **kwargs): pass
    def set_status(self, *args, **kwargs): pass

@contextmanager
def get_tracer_span(name: str):
    """Safe wrapper around tracer.start_as_current_span to handle disabled/failed tracing."""
    if tracer is None:
        yield DummySpan()
        return
        
    try:
        span_ctx = tracer.start_as_current_span(name)
    except Exception as e:
        logger.error(f"Error starting telemetry span {name}: {e}")
        yield DummySpan()
        return

    with span_ctx as span:
        yield span


@dataclass
class RequestSpan:
    """
    Collects timing and metadata for a single RAG request lifecycle.

    Use as a context object: create at the start of the request, record
    each phase's start/end times, then call emit() to log the summary.
    """
    request_id: str = field(default_factory=lambda: str(uuid.uuid4()))

    # Monotonic timestamps (perf_counter) — set during processing
    _start: float = field(default=0.0, repr=False)
    _end: float = field(default=0.0, repr=False)

    _retrieval_start: float = field(default=0.0, repr=False)
    _retrieval_end: float = field(default=0.0, repr=False)

    _reranking_start: float = field(default=0.0, repr=False)
    _reranking_end: float = field(default=0.0, repr=False)

    _context_start: float = field(default=0.0, repr=False)
    _context_end: float = field(default=0.0, repr=False)

    _llm_start: float = field(default=0.0, repr=False)
    _llm_end: float = field(default=0.0, repr=False)

    # Metadata collected during processing
    cache_hit: bool = False
    provider: str = "unknown"
    model: str = "unknown"
    source_count: int = 0
    success: bool = True
    error_category: Optional[str] = None
    fallback_used: bool = False
    fallback_provider: Optional[str] = None

    # --- Lifecycle ---

    def start(self) -> "RequestSpan":
        self._start = time.perf_counter()
        return self

    def end(self):
        self._end = time.perf_counter()

    # --- Phase timers ---

    def start_retrieval(self):
        self._retrieval_start = time.perf_counter()

    def end_retrieval(self):
        self._retrieval_end = time.perf_counter()

    def start_reranking(self):
        self._reranking_start = time.perf_counter()

    def end_reranking(self):
        self._reranking_end = time.perf_counter()

    def start_context(self):
        self._context_start = time.perf_counter()

    def end_context(self):
        self._context_end = time.perf_counter()

    def start_llm(self):
        self._llm_start = time.perf_counter()

    def end_llm(self):
        self._llm_end = time.perf_counter()

    # --- Computed durations (ms) ---

    @property
    def total_ms(self) -> float:
        if self._end > self._start:
            return round((self._end - self._start) * 1000, 2)
        return 0.0

    @property
    def retrieval_ms(self) -> float:
        if self._retrieval_end > self._retrieval_start:
            return round((self._retrieval_end - self._retrieval_start) * 1000, 2)
        return 0.0

    @property
    def reranking_ms(self) -> float:
        if self._reranking_end > self._reranking_start:
            return round((self._reranking_end - self._reranking_start) * 1000, 2)
        return 0.0

    @property
    def context_ms(self) -> float:
        if self._context_end > self._context_start:
            return round((self._context_end - self._context_start) * 1000, 2)
        return 0.0

    @property
    def llm_ms(self) -> float:
        if self._llm_end > self._llm_start:
            return round((self._llm_end - self._llm_start) * 1000, 2)
        return 0.0

    def mark_failure(self, error_category: str):
        """Record a sanitized failure category without exposing raw exceptions."""
        self.success = False
        # Ensure we only allow known safe category strings
        SAFE_CATEGORIES = {
            "provider_timeout",
            "provider_rate_limit",
            "provider_5xx",
            "database_error",
            "retrieval_error",
            "generation_error",
            "unknown_error",
        }
        if error_category in SAFE_CATEGORIES:
            self.error_category = error_category
        else:
            self.error_category = "unknown_error"

    def emit(self):
        """Log the structured telemetry summary. Never logs secrets."""
        payload = {
            "event": "rag_request",
            "request_id": self.request_id,
            "success": self.success,
            "total_ms": self.total_ms,
            "retrieval_ms": self.retrieval_ms,
            "reranking_ms": self.reranking_ms,
            "context_ms": self.context_ms,
            "llm_ms": self.llm_ms,
            "cache_hit": self.cache_hit,
            "provider": self.provider,
            "model": self.model,
            "source_count": self.source_count,
            "fallback_used": self.fallback_used,
        }
        if self.fallback_used and self.fallback_provider:
            payload["fallback_provider"] = self.fallback_provider
        if not self.success:
            payload["error_category"] = self.error_category

        logger.info(json.dumps(payload))


def new_span(request_id: Optional[str] = None) -> RequestSpan:
    """Create a new RequestSpan, optionally using a caller-supplied ID."""
    span = RequestSpan()
    if request_id:
        span.request_id = request_id
    span.start()
    return span
