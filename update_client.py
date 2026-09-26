import sys

with open('ui/api_client.py', 'r') as f:
    code = f.read()

# Add token initialization
code = code.replace(
'''    def __init__(self, base_url: Optional[str] = None, timeout: float = 90.0):
        url = base_url or os.getenv("PQAI_API_URL", "http://localhost:8000")
        self.base_url = url.rstrip("/")
        self.timeout = timeout

    def _get_client(self) -> httpx.Client:
        return httpx.Client(timeout=self.timeout)''',
'''    def __init__(self, base_url: Optional[str] = None, timeout: float = 90.0, token: Optional[str] = None):
        url = base_url or os.getenv("PQAI_API_URL", "http://localhost:8000")
        self.base_url = url.rstrip("/")
        self.timeout = timeout
        self.token = token

    def _get_client(self) -> httpx.Client:
        headers = {}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return httpx.Client(timeout=self.timeout, headers=headers)
        
    def login(self, username, password):
        url = f"{self.base_url}/auth/token"
        try:
            with httpx.Client(timeout=self.timeout) as client:
                res = client.post(url, json={"username": username, "password": password})
                if res.status_code == 401:
                    raise APIClientError("Incorrect username or password", status_code=401)
                res.raise_for_status()
                return res.json()["access_token"]
        except httpx.HTTPStatusError as e:
            raise APIClientError(f"HTTP Error: {e}", status_code=e.response.status_code)
        except Exception as e:
            raise APIClientError(f"Connection Error: {e}")
'''
)

# Catch 401s in POST and GET generic helpers and raise explicit APIClientError with status code
code = code.replace(
'''    def _post(self, path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Helper for standard JSON POST requests."""
        url = f"{self.base_url}{path}"
        try:
            with self._get_client() as client:
                res = client.post(url, json=payload)
                res.raise_for_status()
                return res.json()
        except httpx.HTTPStatusError as e:
            msg = e.response.json().get("detail", str(e)) if e.response.content else str(e)
            raise APIClientError(msg, status_code=e.response.status_code)
        except Exception as e:
            raise APIClientError(f"Request failed: {e}")''',
'''    def _post(self, path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Helper for standard JSON POST requests."""
        url = f"{self.base_url}{path}"
        try:
            with self._get_client() as client:
                res = client.post(url, json=payload)
                if res.status_code == 401:
                    raise APIClientError("Unauthorized", status_code=401)
                res.raise_for_status()
                return res.json()
        except httpx.HTTPStatusError as e:
            msg = e.response.json().get("detail", str(e)) if e.response.content else str(e)
            raise APIClientError(msg, status_code=e.response.status_code)
        except APIClientError:
            raise
        except Exception as e:
            raise APIClientError(f"Request failed: {e}")'''
)

# And similarly for _get if there's a _get or we just catch in methods.
# Wait, let's look at list_personal_collections.
code = code.replace(
'''    def list_personal_collections(self) -> list:
        """List personal document collections."""
        url = f"{self.base_url}/personal/collections"
        try:
            with self._get_client() as client:
                res = client.get(url)
                res.raise_for_status()
                return res.json()
        except httpx.HTTPStatusError as e:
            msg = e.response.json().get("detail", str(e)) if e.response.content else str(e)
            raise APIClientError(msg, status_code=e.response.status_code)
        except Exception as e:
            raise APIClientError(f"Request failed: {e}")''',
'''    def list_personal_collections(self) -> list:
        """List personal document collections."""
        url = f"{self.base_url}/personal/collections"
        try:
            with self._get_client() as client:
                res = client.get(url)
                if res.status_code == 401:
                    raise APIClientError("Unauthorized", status_code=401)
                res.raise_for_status()
                return res.json()
        except httpx.HTTPStatusError as e:
            msg = e.response.json().get("detail", str(e)) if e.response.content else str(e)
            raise APIClientError(msg, status_code=e.response.status_code)
        except APIClientError:
            raise
        except Exception as e:
            raise APIClientError(f"Request failed: {e}")'''
)

code = code.replace(
'''    def list_personal_documents(self, collection_id: str) -> list:
        """List documents in a personal collection."""
        url = f"{self.base_url}/personal/collections/{collection_id}/documents"
        try:
            with self._get_client() as client:
                res = client.get(url)
                res.raise_for_status()
                return res.json()
        except httpx.HTTPStatusError as e:
            msg = e.response.json().get("detail", str(e)) if e.response.content else str(e)
            raise APIClientError(msg, status_code=e.response.status_code)
        except Exception as e:
            raise APIClientError(f"Request failed: {e}")''',
'''    def list_personal_documents(self, collection_id: str) -> list:
        """List documents in a personal collection."""
        url = f"{self.base_url}/personal/collections/{collection_id}/documents"
        try:
            with self._get_client() as client:
                res = client.get(url)
                if res.status_code == 401:
                    raise APIClientError("Unauthorized", status_code=401)
                res.raise_for_status()
                return res.json()
        except httpx.HTTPStatusError as e:
            msg = e.response.json().get("detail", str(e)) if e.response.content else str(e)
            raise APIClientError(msg, status_code=e.response.status_code)
        except APIClientError:
            raise
        except Exception as e:
            raise APIClientError(f"Request failed: {e}")'''
)

# And in upload_personal_document
code = code.replace(
'''                res = client.post(url, files=files)
                res.raise_for_status()
                return res.json()''',
'''                res = client.post(url, files=files)
                if res.status_code == 401:
                    raise APIClientError("Unauthorized", status_code=401)
                res.raise_for_status()
                return res.json()'''
)

with open('ui/api_client.py', 'w') as f:
    f.write(code)
