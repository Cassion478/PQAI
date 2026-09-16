import os
from prometheus_client import Counter, Histogram

# Observability configuration
OBSERVABILITY_ENABLED = os.getenv("OBSERVABILITY_ENABLED", "true").lower() == "true"

# Define metrics if observability is enabled, otherwise use safe mocks or let them be registered but not exposed.
# Registering them is safe even if we don't expose the endpoint.
pqai_requests_total = Counter(
    "pqai_requests_total",
    "Total incoming API requests",
    ["endpoint", "method", "status_code"]
)

pqai_request_duration_seconds = Histogram(
    "pqai_request_duration_seconds",
    "API request latency in seconds",
    ["endpoint"]
)

pqai_route_decisions_total = Counter(
    "pqai_route_decisions_total",
    "Total router decisions made",
    ["route_type"]
)

pqai_llm_generation_seconds = Histogram(
    "pqai_llm_generation_seconds",
    "LLM generation latency in seconds",
    ["provider", "model"]
)

pqai_retrieval_results_count = Histogram(
    "pqai_retrieval_results_count",
    "Number of chunks retrieved from database"
)
