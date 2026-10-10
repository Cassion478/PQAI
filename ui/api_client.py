import os
import json
import httpx
from typing import Dict, Any, List, Optional, Generator

class APIClientError(Exception):
    """Custom exception raised when backend API calls fail."""
    def __init__(self, message: str, status_code: Optional[int] = None, detail: Optional[str] = None):
        super().__init__(message)
        self.status_code = status_code
        self.detail = detail or message

class PQAIClient:
    """
    Synchronous HTTP client for consuming PQAI FastAPI endpoints.
    Encapsulates REST endpoints (/health, /ready, /search, /ask, /sql, /router)
    and Server-Sent Events (SSE) streaming (/chat).
    """
    def __init__(self, base_url: Optional[str] = None, timeout: float = 90.0, token: Optional[str] = None):
        url = base_url or os.getenv("PQAI_API_URL", "http://localhost:8000")
        self.base_url = url.rstrip("/")
        self.timeout = timeout
        self.token = token

    def _get_client(self) -> httpx.Client:
        headers = {}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return httpx.Client(timeout=self.timeout, headers=headers)
        
    def register(self, username, password):
        url = f"{self.base_url}/auth/register"
        try:
            with httpx.Client(timeout=self.timeout) as client:
                res = client.post(url, json={"username": username, "password": password})
                if res.status_code != 200:
                    raise APIClientError(f"Registration failed: {res.text}", status_code=res.status_code)
                return res.json()
        except httpx.HTTPStatusError as e:
            raise APIClientError(f"HTTP Error: {e}", status_code=e.response.status_code)
        except Exception as e:
            raise APIClientError(f"Connection Error: {e}")

    def login(self, username, password):
        url = f"{self.base_url}/auth/token"
        try:
            with httpx.Client(timeout=self.timeout) as client:
                res = client.post(url, data={"username": username, "password": password})
                if res.status_code == 401:
                    raise APIClientError("Incorrect username or password", status_code=401)
                res.raise_for_status()
                return res.json()["access_token"]
        except httpx.HTTPStatusError as e:
            raise APIClientError(f"HTTP Error: {e}", status_code=e.response.status_code)
        except Exception as e:
            raise APIClientError(f"Connection Error: {e}")

    def _require_auth(self):
        if not self.token:
            raise APIClientError("Authentication required for this operation", status_code=401)

    def get_health(self) -> Dict[str, Any]:
        """Check application liveness via GET /health."""
        try:
            with self._get_client() as client:
                resp = client.get(f"{self.base_url}/health")
                resp.raise_for_status()
                return resp.json()
        except httpx.ConnectError:
            raise APIClientError("Cannot connect to PQAI API. Backend server may be offline.", status_code=503)
        except httpx.HTTPStatusError as e:
            raise APIClientError(f"Health check failed with status {e.response.status_code}", status_code=e.response.status_code)
        except Exception as e:
            raise APIClientError(f"Unexpected error checking health: {str(e)}")

    def get_ready(self) -> Dict[str, Any]:
        """Check dependency readiness via GET /ready."""
        try:
            with self._get_client() as client:
                resp = client.get(f"{self.base_url}/ready")
                return resp.json()
        except httpx.ConnectError:
            raise APIClientError("Cannot connect to PQAI API. Backend server may be offline.", status_code=503)
        except Exception as e:
            raise APIClientError(f"Unexpected error checking readiness: {str(e)}")

    def search(self, query: str, mode: str = "hybrid", top_k: int = 10, rerank: bool = False) -> Dict[str, Any]:
        """Execute paper search via POST /search."""
        payload = {
            "query": query,
            "mode": mode,
            "top_k": top_k,
            "rerank": rerank
        }
        return self._post("/search", payload)

    def ask(self, query: str, top_k: int = 5, session_id: Optional[str] = None) -> Dict[str, Any]:
        """Execute synchronous RAG question answering via POST /ask."""
        payload = {
            "query": query,
            "top_k": top_k
        }
        if session_id:
            payload["session_id"] = session_id
        return self._post("/ask", payload)

    def nl2sql(self, query: str) -> Dict[str, Any]:
        """Execute natural language database query via POST /sql."""
        payload = {"query": query}
        return self._post("/sql", payload)

    def route(self, query: str, top_k: int = 5, session_id: Optional[str] = None, force_route: Optional[str] = None) -> Dict[str, Any]:
        """Execute query classification & routing via POST /router."""
        payload = {
            "query": query,
            "top_k": top_k
        }
        if session_id:
            payload["session_id"] = session_id
        if force_route:
            payload["force_route"] = force_route
        return self._post("/router", payload)

    def stream_chat(self, query: str, top_k: int = 5, session_id: Optional[str] = None) -> Generator[Dict[str, Any], None, None]:
        """
        Stream conversational RAG response via SSE from POST /chat.
        Yields dictionaries with format: {"event": event_name, "data": parsed_data}
        """
        payload = {
            "query": query,
            "top_k": top_k
        }
        if session_id:
            payload["session_id"] = session_id

        try:
            with self._get_client() as client:
                with client.stream("POST", f"{self.base_url}/chat", json=payload) as response:
                    if response.status_code != 200:
                        detail = f"Server returned status {response.status_code}"
                        try:
                            error_body = response.read().decode("utf-8")
                            data = json.loads(error_body)
                            detail = data.get("detail", detail)
                        except Exception:
                            pass
                        raise APIClientError(f"Chat streaming error: {detail}", status_code=response.status_code)

                    current_event = None
                    current_data_lines = []

                    for line in response.iter_lines():
                        if not line:
                            # Blank line indicates end of an SSE event message
                            if current_event and current_data_lines:
                                raw_data = "\n".join(current_data_lines)
                                parsed_data = raw_data
                                try:
                                    parsed_data = json.loads(raw_data)
                                except Exception:
                                    pass
                                yield {"event": current_event, "data": parsed_data}
                            current_event = None
                            current_data_lines = []
                            continue

                        if line.startswith("event:"):
                            current_event = line[6:].strip()
                        elif line.startswith("data: "):
                            current_data_lines.append(line[6:])
                        elif line.startswith("data:"):
                            current_data_lines.append(line[5:])

                    # Handle any trailing message without ending blank line
                    if current_event and current_data_lines:
                        raw_data = "\n".join(current_data_lines)
                        parsed_data = raw_data
                        try:
                            parsed_data = json.loads(raw_data)
                        except Exception:
                            pass
                        yield {"event": current_event, "data": parsed_data}

        except httpx.ConnectError:
            raise APIClientError("Cannot connect to PQAI API. Backend server may be offline.", status_code=503)
        except httpx.TimeoutException:
            raise APIClientError("Request timed out waiting for chat stream.", status_code=504)
        except APIClientError:
            raise
        except Exception as e:
            raise APIClientError(f"Unexpected error in chat stream: {str(e)}")

    def _post(self, path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Helper for standard JSON POST requests."""
        url = f"{self.base_url}{path}"
        try:
            with self._get_client() as client:
                resp = client.post(url, json=payload)
                if resp.status_code not in (200, 201, 202):
                    detail = f"HTTP {resp.status_code}"
                    try:
                        data = resp.json()
                        detail = data.get("detail", detail)
                    except Exception:
                        pass
                    raise APIClientError(f"Request failed: {detail}", status_code=resp.status_code, detail=str(detail))
                return resp.json()
        except httpx.ConnectError:
            raise APIClientError("Cannot connect to PQAI API. Backend server may be offline.", status_code=503)
        except httpx.TimeoutException:
            raise APIClientError(f"Request to {path} timed out.", status_code=504)
        except APIClientError:
            raise
        except Exception as e:
            raise APIClientError(f"Unexpected error calling {path}: {str(e)}")

    # --- E9 Personal Document API Endpoints ---

    def create_personal_collection(self, name: str) -> dict:
        """Create a new personal document collection."""
        self._require_auth()
        payload = {"name": name}
        return self._post("/personal/collections", payload)

    def list_personal_collections(self) -> list:
        """List personal document collections."""
        self._require_auth()
        url = f"{self.base_url}/personal/collections"
        try:
            with self._get_client() as client:
                resp = client.get(url)
                if resp.status_code != 200:
                    detail = f"HTTP {resp.status_code}"
                    try:
                        data = resp.json()
                        detail = data.get("detail", detail)
                    except Exception:
                        pass
                    raise APIClientError(f"Request failed: {detail}", status_code=resp.status_code, detail=str(detail))
                return resp.json()
        except httpx.ConnectError:
            raise APIClientError("Cannot connect to PQAI API.", status_code=503)
        except Exception as e:
            raise APIClientError(f"Unexpected error: {str(e)}")

    def upload_personal_document(self, collection_id: str, file_bytes: bytes, filename: str) -> dict:
        """Upload a PDF document to a personal collection."""
        self._require_auth()
        url = f"{self.base_url}/personal/collections/{collection_id}/documents"
        try:
            with self._get_client() as client:
                files = {"file": (filename, file_bytes, "application/pdf")}
                resp = client.post(url, files=files)
                if resp.status_code not in (200, 201, 202):
                    detail = f"HTTP {resp.status_code}"
                    try:
                        data = resp.json()
                        detail = data.get("detail", detail)
                    except Exception:
                        pass
                    raise APIClientError(f"Request failed: {detail}", status_code=resp.status_code, detail=str(detail))
                return resp.json()
        except httpx.ConnectError:
            raise APIClientError("Cannot connect to PQAI API.", status_code=503)
        except Exception as e:
            raise APIClientError(f"Unexpected error: {str(e)}")

    def list_personal_documents(self, collection_id: str) -> list:
        """List documents in a personal collection."""
        self._require_auth()
        url = f"{self.base_url}/personal/collections/{collection_id}/documents"
        try:
            with self._get_client() as client:
                resp = client.get(url)
                if resp.status_code != 200:
                    detail = f"HTTP {resp.status_code}"
                    try:
                        data = resp.json()
                        detail = data.get("detail", detail)
                    except Exception:
                        pass
                    raise APIClientError(f"Request failed: {detail}", status_code=resp.status_code, detail=str(detail))
                return resp.json()
        except httpx.ConnectError:
            raise APIClientError("Cannot connect to PQAI API.", status_code=503)
        except Exception as e:
            raise APIClientError(f"Unexpected error: {str(e)}")

    def ask_personal(self, collection_id: str, query: str, top_k: int = 5, document_id: str = None) -> dict:
        """Ask a question on a personal collection."""
        self._require_auth()
        payload = {
            "query": query,
            "top_k": top_k
        }
        if document_id:
            payload["document_id"] = document_id
        return self._post(f"/personal/collections/{collection_id}/ask", payload)

    def unified_query(self, query: str, collection_id: str = None, top_k: int = 5) -> dict:
        """Executes a F4 unified cross-domain query."""
        if collection_id:
            self._require_auth()
        payload = {
            "query": query,
            "top_k": top_k
        }
        if collection_id:
            payload["collection_id"] = collection_id
        return self._post("/query/unified", payload)
