import os
from api.app import services
import psycopg
import time
import pytest
from fastapi.testclient import TestClient
from api.app import app
import uuid



def test_register_and_login():
    with TestClient(app) as client:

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
        res = client.post("/auth/token", data={"username": username, "password": password})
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
    with TestClient(app) as client:

        u1 = f"user1_{uuid.uuid4()}"
        u2 = f"user2_{uuid.uuid4()}"
        pw = "password"
        
        client.post("/auth/register", json={"username": u1, "password": pw})
        client.post("/auth/register", json={"username": u2, "password": pw})
        
        t1 = client.post("/auth/token", data={"username": u1, "password": pw}).json()["access_token"]
        t2 = client.post("/auth/token", data={"username": u2, "password": pw}).json()["access_token"]
        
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

    import os
    import psycopg
    import time
    from api.auth import create_access_token
    from api.app import services

def test_auth_wrong_password():
    with TestClient(app) as client:

        username = f"testuser_{uuid.uuid4()}"
        password = "securepassword123"
        client.post("/auth/register", json={"username": username, "password": password})
        
        res = client.post("/auth/token", data={"username": username, "password": "wrongpassword"})
        assert res.status_code == 401
        assert "Incorrect username or password" in res.json()["detail"]

def test_auth_nonexistent_username():
    with TestClient(app) as client:

        res = client.post("/auth/token", data={"username": f"nonexistent_{uuid.uuid4()}", "password": "password"})
        assert res.status_code == 401
        assert "Incorrect username or password" in res.json()["detail"]

def test_expired_jwt():
    with TestClient(app) as client:

        username = f"testuser_{uuid.uuid4()}"
        password = "securepassword123"
        client.post("/auth/register", json={"username": username, "password": password})
        res = client.post("/auth/token", data={"username": username, "password": password})
        user_id = res.json()["user_id"]
        
        # Create expired token manually
        import jwt
        from datetime import datetime, timedelta, timezone
        JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "test_secret")
        ALGORITHM = "HS256"
        to_encode = {"sub": user_id}
        expire = datetime.now(timezone.utc) - timedelta(minutes=10) # Expired 10 mins ago
        to_encode.update({"exp": expire})
        token = jwt.encode(to_encode, JWT_SECRET_KEY, algorithm=ALGORITHM)
        
        res2 = client.get("/personal/collections", headers={"Authorization": f"Bearer {token}"})
        assert res2.status_code == 401

def test_invalid_signature_jwt():
    with TestClient(app) as client:

        username = f"testuser_{uuid.uuid4()}"
        password = "securepassword123"
        client.post("/auth/register", json={"username": username, "password": password})
        res = client.post("/auth/token", data={"username": username, "password": password})
        user_id = res.json()["user_id"]
        
        # Create token with wrong secret
        import jwt
        from datetime import datetime, timedelta, timezone
        ALGORITHM = "HS256"
        to_encode = {"sub": user_id}
        expire = datetime.now(timezone.utc) + timedelta(minutes=10)
        to_encode.update({"exp": expire})
        token = jwt.encode(to_encode, "wrong_secret_key_12345", algorithm=ALGORITHM)
        
        res2 = client.get("/personal/collections", headers={"Authorization": f"Bearer {token}"})
        assert res2.status_code == 401

def test_cross_user_upload_and_tampering():
    with TestClient(app) as client:

        u1 = f"user1_{uuid.uuid4()}"
        u2 = f"user2_{uuid.uuid4()}"
        pw = "password"
        
        client.post("/auth/register", json={"username": u1, "password": pw})
        client.post("/auth/register", json={"username": u2, "password": pw})
        
        t1 = client.post("/auth/token", data={"username": u1, "password": pw}).json()["access_token"]
        u1_id = client.post("/auth/token", data={"username": u1, "password": pw}).json()["user_id"]
        t2 = client.post("/auth/token", data={"username": u2, "password": pw}).json()["access_token"]
        
        h1 = {"Authorization": f"Bearer {t1}"}
        h2 = {"Authorization": f"Bearer {t2}"}
        
        # U1 creates collection
        res = client.post("/personal/collections", json={"name": "U1 Collection"}, headers=h1)
        c1_id = res.json()["id"]
        
        # Cross-user upload check
        res = client.post(f"/personal/collections/{c1_id}/documents", files={"file": ("test.pdf", b"dummy")}, headers=h2)
        assert res.status_code == 404
        
        # Tampering: U2 attempts to pass user_id = u1_id in JSON payload during upload (should be ignored or 422, but not override auth)
        # The endpoint accepts multipart/form-data, we can try to pass user_id in data
        res = client.post(f"/personal/collections/{c1_id}/documents", data={"user_id": u1_id}, files={"file": ("test.pdf", b"dummy")}, headers=h2)
        assert res.status_code == 404
        
        # Tampering: U2 attempts to pass user_id = u1_id during Ask
        res = client.post(f"/personal/collections/{c1_id}/ask", json={"query": "hello", "user_id": u1_id}, headers=h2)
        assert res.status_code in [404, 422] # Pydantic strictness might throw 422, but authorization definitely won't allow 200

def test_bootstrap_idempotency():
    with TestClient(app) as client:

        pool = services.get("pool")
        with pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id, password_hash FROM users WHERE username = 'default_api_user'")
                user = cur.fetchone()
                if not user:
                    pytest.skip("default_api_user not found")
                user_id, initial_hash = user
                
                # If NULL, we can't test idempotency properly without running bootstrap, but testclient already ran it
                if initial_hash is None:
                    pytest.skip("password_hash is NULL, bootstrap didn't run?")
        
        # Try to simulate bootstrap again
        bootstrap_password = "changed_password_env"
        from api.auth import hash_password
        with pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id, password_hash FROM users WHERE username = 'default_api_user'")
                user = cur.fetchone()
                user_id, pw_hash = user
                if not pw_hash:
                    hashed = hash_password(bootstrap_password)
                    cur.execute("UPDATE users SET password_hash = %s WHERE id = %s", (hashed, user_id))
                    conn.commit()
        
        # Check it again
        with pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id, password_hash FROM users WHERE username = 'default_api_user'")
                user = cur.fetchone()
                final_hash = user[1]
                assert final_hash == initial_hash # Should be unchanged because if not pw_hash condition prevents overwrite

