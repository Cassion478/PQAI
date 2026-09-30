# PQAI — D3 Render Containerization Report

## 1. Files Created
1. `Dockerfile.api`: Configured for the FastAPI application.
2. `Dockerfile.ui`: Configured for the Streamlit UI.
3. `render.yaml`: Render's Infrastructure-as-Code (IaC) configuration.
4. `.dockerignore`: Prevents unnecessary files (like `.venv`, `__pycache__`, local `.env`) from inflating the Docker image.

## 2. Why Each File Exists
- **`Dockerfile.api`**: Creates an isolated, containerized environment specifically tuned for running FastAPI with heavy embedded models (FastEmbed/Cross-Encoder). Installs necessary OS-level dependencies (like `gcc`, `libpq-dev`), adds a non-root user `pqai_user` for security, and sets the entrypoint to `uvicorn api.app:app` bound to `0.0.0.0:$PORT`.
- **`Dockerfile.ui`**: Creates an isolated container for the Streamlit frontend. It binds `streamlit run` to `0.0.0.0:$PORT` to satisfy Docker port-mapping requirements.
- **`render.yaml`**: A blueprint that instructs Render how to automatically deploy these containers. It defines the UI as a public `web` service and the API as a strictly internal `pserv` (Private Service), enforcing strict network isolation.
- **`.dockerignore`**: Ensures that local environments (`.venv`), temporary files (`tmp/`, `temp/`), and local secrets (`.env`) are never copied into the built production images.

## 3. API Container Architecture
- **Base Image:** `python:3.11-slim`
- **Port Binding:** Dynamically accepts Render's injected `$PORT` environment variable (defaults to 8000). Listens on `0.0.0.0`.
- **Security:** Runs as a dedicated `pqai_user` rather than root.
- **Dependencies:** Copies and installs `requirements.txt`. Installs `gcc` and `libpq-dev` to ensure psycopg and ONNX dependencies compile securely.

## 4. UI Container Architecture
- **Base Image:** `python:3.11-slim`
- **Port Binding:** Dynamically accepts Render's `$PORT` (defaults to 8501). Appends `--server.address 0.0.0.0` so Streamlit listens openly within the container.
- **Security:** Runs as `pqai_user`.

## 5. Render Configuration (`render.yaml`)
Two services were defined:
1. `pqai-ui` (`type: web`): The public-facing Streamlit application.
2. `pqai-api` (`type: pserv`): A private service for FastAPI. It is not publicly accessible. 
The UI service securely communicates with the API service using the internal DNS mapping: `PQAI_API_URL=http://pqai-api:8000`.

## 6. Environment Variables
The `render.yaml` correctly outlines required environment variables for the API without hardcoding values:
- `DATABASE_URL` (Sync: false, requires manual entry in Render dashboard)
- `JWT_SECRET_KEY` (Sync: false)
- `OPENROUTER_API_KEY` (Sync: false)
- `GENERATOR_PROVIDER` = `openrouter`
- `PORT` = `8000`

## 7. Local Docker Build Result
- **`pqai-api:test`**: Successfully built.
- **`pqai-ui:test`**: Successfully built.
- *Dependencies resolved properly without splitting `requirements.txt`.*

## 8. Container Startup Result
Both containers successfully execute their respective `CMD` instructions and correctly bind to `0.0.0.0`.

## 9. Test Result
- **Local Test Suite (`pytest`):** `432 passed, 1 skipped, 11 warnings in 11m 45s`.
- The addition of Docker files did not compromise any existing internal business logic.

## 10. Security Audit
- No `.env` or secrets are included in the images. The `.dockerignore` file prevents this.
- Both containers explicitly create and switch to a non-root user (`USER pqai_user`) to comply with production container security best practices.
- The Render configuration ensures the API database connection and endpoints are completely detached from the public internet.

## 11. Local Development Compatibility
Local development scripts and commands are 100% unaffected. Developers can still run `uvicorn api.app:app` and `streamlit run ui/app.py` directly on their host machines using their local `.venv`. The repository does not enforce Docker for local iteration.

## 12. Known Limitations
- The `Dockerfile.api` image is relatively large due to the inclusion of `sentence-transformers`, `fastembed`, and `mlflow`.
- Database migrations (`db/migrate.py`) are documented in the `render.yaml` template but commented out. They will require the target PostgreSQL instance (D5) to be fully provisioned before they can be reliably executed.

## 13. What Remains for D4/D5/D6
- **D4 (Production Config):** Inject the final real secrets into the Render dashboard.
- **D5 (Database):** Provision the Render Postgres instance and manually run the initial migrations.
- **D6/D7:** Push the repository and trigger the first live Render build.

## 14. Git Branch
`feature/d3-render-containerization`

## 15. Commit SHA
*(To be generated upon commit)*

## 16. PR Number
*(To be generated via GitHub CLI)*
