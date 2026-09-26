import pytest
from fastapi.testclient import TestClient
from api.app import app
import uuid

client = TestClient(app)

def test_register_and_login():
    username = f"testuser_{uuid.uuid4()}"
    password = "securepassword123"
    
    # 1. Register
    res = client.post("/auth/register", json={"username": username, "password": password})
    assert res.status_code == 200
    assert "id" in res.json()
    
    # 2. Duplicate Register
    res = client.post("/auth/register", json={"username": username, "password": password})
    assert res.status_code == 400
    
    # 3. Login
    res = client.post("/auth/token", json={"username": username, "password": password})
    assert res.status_code == 200
    token_data = res.json()
    assert "access_token" in token_data
    token = token_data["access_token"]
    
    # 4. Access protected route
    headers = {"Authorization": f"Bearer {token}"}
    res = client.get("/personal/collections", headers=headers)
    assert res.status_code == 200
    
    # 5. Invalid token
    res = client.get("/personal/collections", headers={"Authorization": "Bearer invalid_token"})
    assert res.status_code == 401
    
    # 6. Missing token
    res = client.get("/personal/collections")
    assert res.status_code == 401

def test_authorization_isolation():
    u1 = f"user1_{uuid.uuid4()}"
    u2 = f"user2_{uuid.uuid4()}"
    pw = "password"
    
    client.post("/auth/register", json={"username": u1, "password": pw})
    client.post("/auth/register", json={"username": u2, "password": pw})
    
    t1 = client.post("/auth/token", json={"username": u1, "password": pw}).json()["access_token"]
    t2 = client.post("/auth/token", json={"username": u2, "password": pw}).json()["access_token"]
    
    h1 = {"Authorization": f"Bearer {t1}"}
    h2 = {"Authorization": f"Bearer {t2}"}
    
    # User 1 creates collection
    res = client.post("/personal/collections", json={"name": "U1 Collection"}, headers=h1)
    c1_id = res.json()["id"]
    
    # User 2 creates collection
    res = client.post("/personal/collections", json={"name": "U2 Collection"}, headers=h2)
    c2_id = res.json()["id"]
    
    # Isolation tests
    # User 1 tries to list documents in User 2's collection -> 404
    res = client.get(f"/personal/collections/{c2_id}/documents", headers=h1)
    assert res.status_code == 404
    
    # User 2 tries to ask question on User 1's collection -> 404
    res = client.post(f"/personal/collections/{c1_id}/ask", json={"query": "hello"}, headers=h2)
    assert res.status_code == 404
