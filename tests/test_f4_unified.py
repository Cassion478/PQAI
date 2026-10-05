import pytest
import uuid
from fastapi.testclient import TestClient
from api.app import app

@pytest.fixture
def test_client():
    with TestClient(app) as client:
        yield client

@pytest.fixture
def auth_headers(test_client):
    username = f"testuser_{uuid.uuid4()}"
    password = "securepassword123"
    test_client.post("/auth/register", json={"username": username, "password": password})
    res = test_client.post("/auth/token", data={"username": username, "password": password})
    if res.status_code != 200:
        raise ValueError(f"Auth failed: {res.json()}")
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}

@pytest.fixture
def mock_llm(monkeypatch):
    class MockLLMService:
        def generate(self, prompt: str, context: str = "", is_judge=False, **kwargs):
            if "status" in prompt and is_judge:
                # Mock validation
                return '{"status": "SUPPORTED", "reasoning": "mock"}'
            if "route" in prompt and is_judge:
                # Mock routing
                return '{"route": "mixed"}'
            return "This is a mock answer for the unified query."
    
    monkeypatch.setattr("api.app.services", {**app.router.lifespan_context, "llm_service": MockLLMService()})

def test_f4_unified_scientific(test_client, auth_headers):
    # Test scientific routing
    response = test_client.post(
        "/query/unified",
        json={"query": "What is transformers?"},
        headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["route"] == "scientific"
    assert data["validation"] is None # Scientific doesn't validate in this path by default

def test_f4_unified_personal(test_client, auth_headers):
    # Create collection
    create_res = test_client.post("/personal/collections", json={"name": "F4 Test"}, headers=auth_headers)
    assert create_res.status_code == 200
    col_id = create_res.json()["id"]

    # Test personal routing
    response = test_client.post(
        "/query/unified",
        json={"query": "What does my paper say?", "collection_id": col_id},
        headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["route"] == "personal"
    assert data["validation"] is not None

def test_f4_unified_mixed(test_client, auth_headers, monkeypatch):
    class MockLLMService:
        def generate(self, prompt: str, context: str = "", is_judge=False, **kwargs):
            if "status" in prompt and is_judge:
                return '{"status": "SUPPORTED", "reasoning": "mock validation"}'
            if "route" in prompt and is_judge:
                return '{"route": "mixed"}'
            return "This is a mock answer for the unified query."
    
    from api.app import services
    monkeypatch.setitem(services, "llm_service", MockLLMService())
    
    create_res = test_client.post("/personal/collections", json={"name": "F4 Test Mixed"}, headers=auth_headers)
    col_id = create_res.json()["id"]

    # Test mixed routing
    response = test_client.post(
        "/query/unified",
        json={"query": "Compare my paper with the scientific literature.", "collection_id": col_id},
        headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["route"] == "mixed"
    assert data["validation"]["status"] == "SUPPORTED"
    
def test_f4_unified_unauthorized(test_client):
    response = test_client.post(
        "/query/unified",
        json={"query": "What is transformers?"}
    )
    assert response.status_code == 401

def test_f4_unified_malicious_collection(test_client, auth_headers):
    response = test_client.post(
        "/query/unified",
        json={"query": "What does my paper say?", "collection_id": "99999999-9999-9999-9999-999999999999"},
        headers=auth_headers
    )
    assert response.status_code == 404
