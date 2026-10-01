import os
import pytest
from pydantic import ValidationError
from utils.config import AppConfig

def test_db_pool_configuration_parsing():
    """Verify that connection pool environment variables are correctly parsed as integers/floats."""
    os.environ["DB_POOL_MIN_SIZE"] = "5"
    os.environ["DB_POOL_MAX_SIZE"] = "20"
    os.environ["DB_POOL_TIMEOUT"] = "45.5"
    
    config = AppConfig()
    
    assert config.db_pool_min_size == 5
    assert config.db_pool_max_size == 20
    assert config.db_pool_timeout == 45.5

def test_db_pool_configuration_defaults():
    """Verify that connection pool defaults are safe for a small Render database."""
    if "DB_POOL_MIN_SIZE" in os.environ: del os.environ["DB_POOL_MIN_SIZE"]
    if "DB_POOL_MAX_SIZE" in os.environ: del os.environ["DB_POOL_MAX_SIZE"]
    if "DB_POOL_TIMEOUT" in os.environ: del os.environ["DB_POOL_TIMEOUT"]
    
    config = AppConfig()
    
    assert config.db_pool_min_size == 2
    assert config.db_pool_max_size == 10
    assert config.db_pool_timeout == 30.0

def test_database_url_parsing(monkeypatch):
    """Verify that get_conn_info prefers DATABASE_URL if present (for Render compatibility)."""
    import db.migrate
    
    monkeypatch.setenv("DATABASE_URL", "postgres://render_user:render_pass@dpg-render-host:5432/render_db")
    
    conn_info = db.migrate.get_conn_info()
    assert conn_info == "postgres://render_user:render_pass@dpg-render-host:5432/render_db"

def test_readonly_database_url_parsing(monkeypatch):
    """Verify that get_readonly_conn_info prefers READONLY_DATABASE_URL if present."""
    import db.migrate
    
    monkeypatch.setenv("READONLY_DATABASE_URL", "postgres://ro_user:ro_pass@dpg-render-host:5432/render_db")
    
    conn_info = db.migrate.get_readonly_conn_info()
    assert conn_info == "postgres://ro_user:ro_pass@dpg-render-host:5432/render_db"
