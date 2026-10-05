import os
import pytest
from importlib import reload
import yaml
import subprocess
import sys

def test_api_health_endpoint():
    """Verify health endpoint is unauthenticated, fast, and deterministic."""
    # We can just import and use the existing client/app without reloading
    from api.app import app
    from fastapi.testclient import TestClient
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

def test_jwt_secret_enforced():
    """Verify that the API refuses to start if JWT_SECRET_KEY is missing."""
    # Run in a subprocess to ensure clean environment and avoid corrupting current test process
    env = os.environ.copy()
    if "JWT_SECRET_KEY" in env:
        del env["JWT_SECRET_KEY"]
    
    result = subprocess.run(
        [sys.executable, "-c", "import api.auth"],
        env=env,
        capture_output=True,
        text=True
    )
    assert result.returncode != 0
    assert "JWT_SECRET_KEY environment variable is missing" in result.stderr

def test_jwt_secret_success():
    """Verify API auth module loads properly when secret is provided."""
    env = os.environ.copy()
    env["JWT_SECRET_KEY"] = "explicit_test_secret_for_d4"
    
    result = subprocess.run(
        [sys.executable, "-c", "import api.auth; print(api.auth.JWT_SECRET_KEY)"],
        env=env,
        capture_output=True,
        text=True
    )
    assert result.returncode == 0
    assert "explicit_test_secret_for_d4" in result.stdout

def test_ui_api_url_configuration():
    """Verify UI client properly uses PQAI_API_URL instead of hardcoding localhost."""
    env = os.environ.copy()
    env["PQAI_API_URL"] = "http://pqai-api-test:8000"
    
    result = subprocess.run(
        [sys.executable, "-c", "from ui.api_client import PQAIClient; client = PQAIClient(); print(client.base_url)"],
        env=env,
        capture_output=True,
        text=True
    )
    assert result.returncode == 0
    assert "http://pqai-api-test:8000" in result.stdout

def test_render_yaml_validity():
    """Verify render.yaml structure matches D4 constraints."""
    with open("render.yaml", "r") as f:
        render_config = yaml.safe_load(f)
    
    services = {s["name"]: s for s in render_config.get("services", [])}
    
    # Must have both API and UI
    assert "pqai-api" in services
    assert "pqai-ui" in services
    
    # API can be a web or pserv depending on deployment phase
    assert services["pqai-api"]["type"] in ["pserv", "web"]
    # UI must be a web service
    assert services["pqai-ui"]["type"] == "web"
    
    # Verify environment variables in UI
    ui_env = {ev["key"]: ev.get("value", ev.get("sync")) for ev in services["pqai-ui"]["envVars"]}
    assert ui_env["PQAI_API_URL"] in ["http://pqai-api:8000", "https://pqai-api.onrender.com"]
    
    # Verify secrets in API (should not have hardcoded real values)
    api_env = {ev["key"]: ev.get("value", ev.get("sync")) for ev in services["pqai-api"]["envVars"]}
    assert api_env["JWT_SECRET_KEY"] is False  # sync: false
    assert api_env["OPENROUTER_API_KEY"] is False
    assert api_env["DATABASE_URL"] is False
    assert api_env["GENERATOR_PROVIDER"] == "openrouter"
    
    # Ensure Ollama is not required by Render config
    assert "OLLAMA_BASE_URL" not in api_env

def test_no_cors_needed_for_streamlit():
    """
    Since Streamlit handles HTTP requests entirely server-side using httpx, 
    FastAPI doesn't need CORSMiddleware exposed to wildcard origins.
    """
    from api.app import app
    
    # Check that CORSMiddleware is not globally injected
    middlewares = [m.cls.__name__ for m in app.user_middleware]
    assert "CORSMiddleware" not in middlewares
