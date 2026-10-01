import pytest
import yaml
from pathlib import Path

def test_render_yaml_free_web_service():
    """Verify D6 render.yaml represents a free public web service for Supabase integration."""
    render_yaml_path = Path(__file__).parent.parent / "render.yaml"
    
    assert render_yaml_path.exists()
    
    with open(render_yaml_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
        
    # Check FastAPI service
    api_service = next((s for s in config.get("services", []) if s.get("name") == "pqai-api"), None)
    assert api_service is not None, "pqai-api service missing"
    
    assert api_service.get("type") == "web", "pqai-api must be a web service, not a private service (pserv)"
    assert api_service.get("runtime") == "docker", "pqai-api must use Docker runtime"
    assert api_service.get("plan") == "free", "pqai-api must use the free plan"
    assert "preDeployCommand" not in api_service, "preDeployCommand cannot be used with the Free web service tier"
    assert api_service.get("healthCheckPath") == "/health", "must define /health as health check"
    
    # DATABASE_URL must be provided manually, not from Render DB
    db_env = next((e for e in api_service.get("envVars", []) if e.get("key") == "DATABASE_URL"), None)
    assert db_env is not None
    assert "fromDatabase" not in db_env, "DATABASE_URL must not use fromDatabase since we are using Supabase"
    assert db_env.get("sync") is False, "DATABASE_URL must be manually entered for Supabase"
    
    # Check PostgreSQL database (must NOT exist)
    db_service = next((d for d in config.get("databases", []) if d.get("name") == "pqai-postgres"), None)
    assert db_service is None, "Render PostgreSQL must be completely removed from render.yaml in favor of Supabase"
