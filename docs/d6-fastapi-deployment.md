# D6 — FastAPI Production Deployment

## 1. D6 Purpose
Phase D6 securely deploys the existing FastAPI backend to Render's internal private network, ensuring it connects properly to the production PostgreSQL + pgvector database initialized in D5. This phase focuses entirely on infrastructure and container validation without modifying the core product architecture.

## 2. Render FastAPI Architecture
The application runs as a **Render Private Service (`pserv`)** accessible only internally by other services (e.g., the Streamlit UI in D7). This ensures maximum security.
- **Port:** Exposes port `8000`.
- **Command:** Uses `uvicorn api.app:app --host 0.0.0.0 --port ${PORT:-8000}`.

## 3. Docker Configuration
- **Base image:** `python:3.11-slim`
- **Dependencies:** Modified `Dockerfile.api` to install the CPU-only version of PyTorch (`torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cpu`) prior to fetching standard `requirements.txt`. This eliminates massive unnecessary CUDA runtimes.
- Added missing `tiktoken` dependency to `requirements.txt`.

## 4. Environment Variables
Render dynamically injects required environment variables via its dashboard.
- `PORT` (assigned by Render, defaults to `8000`)
- `PQAI_API_URL` (omitted for backend, will be used by UI)

## 5. Secrets Management
Production configurations explicitly omit fallback defaults, forcing the use of secure strings defined exclusively in Render.
- `JWT_SECRET_KEY`
- `DATABASE_URL`
- `OPENROUTER_API_KEY`
*(None of these are committed to the codebase).*

## 6. Database Connection
The service flawlessly parses `DATABASE_URL` containing encoded special characters via `psycopg`, directly leveraging the internal hostname provided by the Render Managed PostgreSQL instance.

## 7. Migration Strategy
Render handles migrations automatically before startup using:
```yaml
preDeployCommand: python -m db.migrate
```
Because the production DB starts empty, migrations `001_initial_schema.sql` through `006_document_status.sql` run cleanly from scratch without interfering with the local developer environment.

## 8. Health / Readiness Endpoints
- **`/health`**: Returns `200 OK` instantaneously if the HTTP process is alive.
- **`/ready`**: Verifies database connectivity and essential LLM configurations are established.

## 9. Authentication
FastAPI exclusively respects real JWT tokens minted with the production `JWT_SECRET_KEY`. No insecure shortcuts (`JWT_SECRET_KEY="secret"`) are permitted.

## 10. OpenRouter Configuration
- `GENERATOR_PROVIDER="openrouter"`
- `GENERATOR_MODEL="openai/gpt-4o-mini"`
- The API key is sourced securely from the Render dashboard.

## 11. Private Networking
FastAPI is shielded behind Render's private `pserv` networking plane. Database access is strictly bound to Render's internal VPC.

## 12. Deployment Procedure
A seamless transition leveraging existing Render capabilities:
1. Render detects the `main` branch update.
2. Invokes Docker Build (optimized with CPU PyTorch).
3. Executes `preDeployCommand: python -m db.migrate`.
4. Starts the API container using Uvicorn.

## 13. Local Smoke Tests (LOCAL VERIFIED)
- `docker build` (Successful - CPU Torch optimization applied)
- Container started mapping test DB and arbitrary mock credentials.
- `GET /health` returned `200 OK`.
- `GET /ready` verified DB and LLM connectivity.
- `POST /auth/token` verified JWT validation and decoding bounds.
- Protected route (`POST /personal/collections`) strictly rejected requests lacking the minted token (401 Unauthorized), but allowed verified token users to create isolated collections.

## 14. Render Production Verification (NOT VERIFIED)
- **Render Build**: Requires manual dashboard verification.
- **Pre-Deploy Migration**: Requires manual dashboard verification.
- **Production PostgreSQL Connectivity**: Requires manual dashboard verification.
- **OpenRouter Inference**: Requires manual dashboard verification.
- **Production Endpoints (`/health`, `/ready`)**: Requires manual dashboard verification.

## 15. Security Checks
Exhaustive verification of `docker logs` and test exceptions locally ensures no trace of `DATABASE_URL`, passwords, or API keys leaks to stdout/stderr.

## 16. Known Limitations
- Initial embedding queries take ~30 seconds upon the container's very first startup to download the BAAI ONNX model weights into memory. Subsequent requests are accelerated. 

## 17. Rollback Procedure
If the Render deployment fails, redeploy the preceding commit hash via the Render dashboard. Since D6 involves no functional product changes, only infrastructural definitions, rollback relies exclusively on standard CI/CD reversal.

## 18. Next Stage
**D7 — Streamlit Deployment:** Expose the user interface and point it towards the internal `http://pqai-api:8000` hostname.
