# D4 — Production Configuration

## 1. D4 Purpose
The objective of D4 is to transform the PQAI configuration footprint from development-oriented to production-ready. This entails removing implicit insecure fallbacks, providing clear overrides for external endpoints, and defining a strict environment variable contract required to deploy to Render safely.

## 2. Configuration Architecture
PQAI uses standard environment variables loaded at startup.
- `utils/config.py`: Centralized Pydantic models validate database and LLM configurations.
- `api/auth.py`: Statically evaluates critical security parameters (JWT).
- `ui/api_client.py`: Dynamically points the UI frontend to the target API backend.

## 3. Environment Variable Contract
This table defines the explicit variables evaluated during the D4 audit.

| Variable | Required | Secret | Development Default | Production Behavior |
|----------|----------|--------|---------------------|---------------------|
| `DB_HOST` | Yes | No | `localhost` | Points to Render internal DB URL |
| `DB_PORT` | Yes | No | `5432` | Render Postgres port |
| `DB_NAME` | Yes | No | `paperquery_db` | Render Postgres DB name |
| `DB_USER` | Yes | No | `postgres` | Render DB user |
| `DB_PASSWORD` | Yes | Yes | `""` | Render DB password |
| `JWT_SECRET_KEY` | **Yes** | **Yes** | (Throws error if missing) | Sourced via Render Secrets |
| `PQAI_API_URL` | Yes | No | `http://localhost:8000` | Points to `http://pqai-api:8000` (Render internal network) |
| `GENERATOR_PROVIDER` | Yes | No | `ollama` | Must be `openrouter` |
| `OPENROUTER_API_KEY` | Yes | Yes | `""` | Sourced via Render Secrets |

## 4. Database Configuration
Database credentials, port, and hosts are explicitly passed by environment variables. The FastAPI backend connects directly via `asyncpg`. Note that in Render, Postgres TLS is enforced by default outside the private network, but connections between `pqai-api` and Postgres inside the same private network can communicate securely without explicit SSL overrides in the connection string.

## 5. JWT Production Requirements
The `JWT_SECRET_KEY` has absolutely no insecure fallback. If it is omitted from the environment, `api/auth.py` will actively raise a `RuntimeError` preventing the API from starting. The secret must be explicitly provided in the Render Dashboard via a Secret File or Secret Environment Variable.

## 6. LLM/Provider Configuration
Ollama acts as the local development default (`OLLAMA_BASE_URL=http://localhost:11434`), preventing developers from accruing OpenRouter charges unnecessarily. 
In production, `GENERATOR_PROVIDER` must be explicitly overridden to `openrouter`, and `OPENROUTER_API_KEY` must be supplied. The architecture gracefully switches out the underlying LiteLLM provider without code changes.

## 7. UI → API Configuration
Streamlit requires knowledge of the backend FastAPI service. By default, it looks for `http://localhost:8000`. 
In Render, we explicitly set `PQAI_API_URL=http://pqai-api:8000` in `render.yaml`. This leverages Render's internal DNS, ensuring traffic between the UI and API never traverses the public internet.

## 8. CORS Configuration
Because Streamlit natively performs backend data fetching directly via Python (`httpx`) on the server-side, it operates entirely outside of the browser context. Thus, **no Cross-Origin Resource Sharing (CORS) middleware is required** on the FastAPI backend for this architecture. Bypassing global CORS `*` overrides strengthens production security.

## 9. Health Check Behavior
- **Render Infrastructure Health Check**: Because `pqai-api` is deployed as a Private Service (`type: pserv`), Render uses its native **TCP health check** by default. Render will verify that the service successfully accepts TCP connections on port 8000. It does *not* issue HTTP requests to a `healthCheckPath` for this service type.
- **Application Liveness (`/health`)**: A lightweight, unauthenticated application HTTP endpoint returning `{"status": "ok"}`. It executes instantaneously without querying PostgreSQL, calling OpenRouter, or running embeddings/RAG. While not automatically polled by Render infrastructure, it remains available for internal developer monitoring.
- **Application Readiness (`/ready`)**: A separate HTTP endpoint that actively authenticates database connectivity and validates LLM availability before signaling that the application is fully capable of serving RAG queries. It should not be used as a high-frequency liveness probe due to its heavy downstream dependencies.

## 10. Logging and Privacy Rules
Production logging strictly excludes sensitive payload values:
- No raw PDF bytes or texts are printed.
- No embedded vector embeddings are dumped.
- No `Authorization` Bearer JWTs are traced.
- PII and collection IDs are logged purely for debugging and analytics tracing.

## 11. Secret Management
Zero production secrets are housed in the repository. The `.env.example` explicitly warns administrators to generate secure random keys (e.g. `openssl rand -hex 32`) before uploading them to the Render dashboard.

## 12. Render Configuration Expectations
The `render.yaml` template defines `pqai-api` as a `pserv` (private service), entirely hiding the backend from public web exposure. Only `pqai-ui` is exposed as a `web` service. Placeholders for `DATABASE_URL` and `OPENROUTER_API_KEY` are annotated with `sync: false` to force manual injection.

## 13. Local Development vs Production Configuration
Local development remains highly decoupled. Engineers can safely execute `uvicorn api.app:app` and `streamlit run ui/app.py` natively using a `.venv` without invoking Docker or overriding complex configurations.

## 14. What D4 Does NOT Deploy
- No production database was instantiated.
- No actual Render instances were spun up.
- No production-grade keys were generated.
- No domain DNS was bound.

## 15. Known Limitations
- The current backend configuration does not expose connection-pool tuning explicitly (e.g., `MAX_CONNECTIONS`). Psycopg operates on defaults which should suffice for early production scaling but may require dedicated environment variables later.

## 16. Next Deployment Stage
**D5 — Database:** Provision the Managed PostgreSQL instance on Render, enable the `pgvector` extension, and execute initial schema migrations.

## 17. Architecture Diagram

```text
                    Internet (Render HTTPS)
                             │
                             ▼
                    ┌─────────────────┐
                    │  Streamlit UI   │ (Public Web Service)
                    └─────────────────┘
                             │
                   PQAI_API_URL=http://pqai-api:8000
                             │
                             ▼
                    ┌─────────────────┐
                    │   FastAPI API   │ (Private Service)
                    │  (CPU Reranker) │
                    └───────┬─────────┘
                            │
               ┌────────────┴────────────┐
               ▼                         ▼
      ┌─────────────────┐       ┌─────────────────┐
      │   PostgreSQL    │       │   OpenRouter    │
      │   + pgvector    │       │   LLM Provider  │
      └─────────────────┘       └─────────────────┘
```
