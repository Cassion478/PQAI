import sys

with open('api/app.py', 'r') as f:
    code = f.read()

# Add imports
imports_insert_idx = code.find('from fastapi import ')
new_imports = """from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from api.auth import create_access_token, verify_access_token, hash_password, verify_password, dummy_verify_password
from api.schemas import UserRegisterRequest, UserLoginRequest, TokenResponse
"""
code = code[:imports_insert_idx] + new_imports + code[imports_insert_idx:]

# Auth dependency
auth_dep_code = """
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")

def get_current_user(token: str = Depends(oauth2_scheme)) -> str:
    pool = services.get("pool")
    if not pool:
        raise HTTPException(status_code=500, detail="Database pool not initialized")
    
    payload = verify_access_token(token)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="Invalid token payload")
    
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM users WHERE id = %s", (user_id,))
            if not cur.fetchone():
                raise HTTPException(status_code=401, detail="User not found")
    return str(user_id)
"""

# Auth Endpoints
auth_endpoints_code = """
@app.post("/auth/register")
def register_user(request: UserRegisterRequest):
    pool = services.get("pool")
    if not pool:
        raise HTTPException(status_code=500, detail="Database pool not initialized")
    
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM users WHERE username = %s", (request.username,))
            if cur.fetchone():
                raise HTTPException(status_code=400, detail="Username already registered")
            
            hashed = hash_password(request.password)
            cur.execute("INSERT INTO users (username, password_hash) VALUES (%s, %s) RETURNING id", (request.username, hashed))
            new_id = cur.fetchone()[0]
            conn.commit()
            return {"message": "User created", "id": str(new_id)}

@app.post("/auth/token", response_model=TokenResponse)
def login(request: UserLoginRequest):
    pool = services.get("pool")
    if not pool:
        raise HTTPException(status_code=500, detail="Database pool not initialized")
    
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, password_hash FROM users WHERE username = %s", (request.username,))
            user = cur.fetchone()
            
            if not user:
                dummy_verify_password()
                raise HTTPException(status_code=401, detail="Incorrect username or password")
            
            user_id, pw_hash = user
            if not pw_hash or not verify_password(request.password, pw_hash):
                raise HTTPException(status_code=401, detail="Incorrect username or password")
            
            access_token = create_access_token(data={"sub": str(user_id)})
            return TokenResponse(access_token=access_token, token_type="bearer", user_id=str(user_id))
"""

code = code.replace(
    'def _get_default_user_id(conn):',
    auth_dep_code + auth_endpoints_code + '\n# REPLACED_SHIM\ndef obsolete_shim(conn):'
)

# Remove the actual shim logic block by splitting and re-joining
parts = code.split('# REPLACED_SHIM')
if len(parts) > 1:
    after = parts[1]
    # find next decorator or endpoint to cut out the old func
    next_endpoint_idx = after.find('@app.post("/personal/collections"')
    code = parts[0] + after[next_endpoint_idx:]

# Now replace usage of user_id = _get_default_user_id(conn)
code = code.replace(
    'def create_personal_collection(request: CollectionCreateRequest):',
    'def create_personal_collection(request: CollectionCreateRequest, current_user: str = Depends(get_current_user)):')
code = code.replace(
    'user_id = _get_default_user_id(conn)',
    'user_id = current_user')

code = code.replace(
    'def list_personal_collections():',
    'def list_personal_collections(current_user: str = Depends(get_current_user)):')

code = code.replace(
    'def upload_personal_document(collection_id: str, file: UploadFile = File(...)):',
    'def upload_personal_document(collection_id: str, file: UploadFile = File(...), current_user: str = Depends(get_current_user)):')

code = code.replace(
    'def list_personal_documents(collection_id: str):',
    'def list_personal_documents(collection_id: str, current_user: str = Depends(get_current_user)):')

code = code.replace(
    'def ask_personal_question(collection_id: str, body: AskBody):',
    'def ask_personal_question(collection_id: str, body: AskBody, current_user: str = Depends(get_current_user)):')

# Add startup bootstrap to lifespan event
startup_code = """
        # Bootstap default_api_user
        bootstrap_password = os.getenv("PQAI_DEFAULT_USER_PASSWORD")
        with pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id, password_hash FROM users WHERE username = 'default_api_user'")
                user = cur.fetchone()
                if user:
                    user_id, pw_hash = user
                    if not pw_hash:
                        if not bootstrap_password:
                            raise RuntimeError("PQAI_DEFAULT_USER_PASSWORD must be set to bootstrap default_api_user")
                        hashed = hash_password(bootstrap_password)
                        cur.execute("UPDATE users SET password_hash = %s WHERE id = %s", (hashed, user_id))
                        conn.commit()
                        logger.info("Bootstrapped default_api_user password.")
"""
lifespan_idx = code.find('logger.info("Application started")')
code = code[:lifespan_idx] + startup_code + code[lifespan_idx:]

with open('api/app.py', 'w') as f:
    f.write(code)
