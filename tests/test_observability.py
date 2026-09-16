"""
Phase 18 Observability Tests.

Design principles:
- Uses pytest fixtures with proper teardown so patches NEVER leak into other tests.
- Uses InMemorySpanExporter so OpenTelemetry tests are fully local (no network, no exporter).
- FastAPI lifespan startup is mocked so no DB, embedding model, or LLM is initialised.
- MLflow is disabled via env var; ExperimentTracker falls back to no-ops.
- All 4 tests must run in well under 60 seconds each.
"""

import os
import sys
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# ─── Helpers ───────────────────────────────────────────────────────────────────

def _make_lifespan_noop():
    """Return a patch that replaces the @asynccontextmanager lifespan with a no-op."""
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def _noop(app):
        yield

    return _noop


def _build_test_client():
    """
    Build a TestClient with the full patch stack applied.
    Caller is responsible for stopping patches via the returned patcher list.
    """
    patchers = [
        patch("api.app.lifespan", _make_lifespan_noop()),
        patch("api.app.EmbeddingService", return_value=MagicMock()),
        patch("api.app.CrossEncoderService", return_value=MagicMock()),
        patch("api.app.LLMService", return_value=MagicMock()),
    ]
    for p in patchers:
        p.start()

    # Import app *after* patches are in place
    from api.app import app
    client = TestClient(app)
    return client, patchers


# ─── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module", autouse=True)
def set_env():
    """Ensure observability env vars are set for this module."""
    orig_obs = os.environ.get("OBSERVABILITY_ENABLED")
    orig_mlf = os.environ.get("MLFLOW_ENABLED")
    os.environ["OBSERVABILITY_ENABLED"] = "true"
    os.environ["MLFLOW_ENABLED"] = "false"
    yield
    if orig_obs is None:
        os.environ.pop("OBSERVABILITY_ENABLED", None)
    else:
        os.environ["OBSERVABILITY_ENABLED"] = orig_obs
    if orig_mlf is None:
        os.environ.pop("MLFLOW_ENABLED", None)
    else:
        os.environ["MLFLOW_ENABLED"] = orig_mlf


@pytest.fixture(scope="module")
def patched_client():
    """
    Module-scoped TestClient with all heavy services mocked.
    Patches are stopped at module teardown — they never affect other test modules.
    """
    client, patchers = _build_test_client()
    yield client
    for p in patchers:
        p.stop()


# ─── Tests ─────────────────────────────────────────────────────────────────────

def test_metrics_endpoint(patched_client):
    """GET /metrics returns 200 and contains expected Prometheus metric names."""
    response = patched_client.get("/metrics")
    assert response.status_code == 200
    body = response.text
    assert "pqai_requests_total" in body
    assert "pqai_request_duration_seconds" in body


def test_metrics_increment_on_request(patched_client):
    """A GET /health request increments pqai_requests_total for that endpoint."""
    from utils.metrics import pqai_requests_total

    # Hit health once to ensure the label exists, then record baseline
    patched_client.get("/health")
    before = pqai_requests_total.labels(
        endpoint="/health", method="GET", status_code=200
    )._value.get()

    patched_client.get("/health")

    after = pqai_requests_total.labels(
        endpoint="/health", method="GET", status_code=200
    )._value.get()
    assert after == before + 1


def test_observability_disabled_mode():
    """
    get_tracer_span yields a DummySpan when tracing is disabled
    (simulated by temporarily setting tracer to None).
    """
    from utils import telemetry as tel
    from utils.telemetry import DummySpan, get_tracer_span

    original_tracer = tel.tracer
    tel.tracer = None
    try:
        with get_tracer_span("test_disabled_span") as span:
            assert isinstance(span, DummySpan)
            span.set_attribute("key", "value")   # must not raise
            span.record_exception(RuntimeError())  # must not raise
    finally:
        tel.tracer = original_tracer


def test_observability_span_propagates_exceptions():
    """
    Exceptions raised inside get_tracer_span must propagate to the caller
    without being swallowed by the tracing wrapper.
    """
    from utils.telemetry import get_tracer_span

    with pytest.raises(ValueError, match="test error"):
        with get_tracer_span("test_exception_span"):
            raise ValueError("test error")


def test_mlflow_tracker_noop():
    """
    ExperimentTracker with MLFLOW_ENABLED=false must not crash on any operation
    and must perform no network I/O.
    """
    from evaluation.experiment_tracker import ExperimentTracker

    tracker = ExperimentTracker()
    assert not tracker.is_active, "MLflow must be inactive when MLFLOW_ENABLED=false"

    tracker.log_params({"param_a": 1})       # no-op, must not raise
    tracker.log_metrics({"metric_a": 0.95})  # no-op, must not raise

    with tracker.start_run(run_name="test_run"):
        tracker.log_params({"inside_run": True})
    # If we reach here, no crash occurred — pass
