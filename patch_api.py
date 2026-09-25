import os

with open('ui/api_client.py', 'r', encoding='utf-8') as f:
    text = f.read()

append_text = """
    # --- E9 Personal Document API Endpoints ---

    def create_personal_collection(self, name: str) -> dict:
        \"\"\"Create a new personal document collection.\"\"\"
        payload = {"name": name}
        return self._post("/personal/collections", payload)

    def list_personal_collections(self) -> list:
        \"\"\"List personal document collections.\"\"\"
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
        \"\"\"Upload a PDF document to a personal collection.\"\"\"
        url = f"{self.base_url}/personal/collections/{collection_id}/documents"
        try:
            with self._get_client() as client:
                files = {"file": (filename, file_bytes, "application/pdf")}
                resp = client.post(url, files=files)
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

    def list_personal_documents(self, collection_id: str) -> list:
        \"\"\"List documents in a personal collection.\"\"\"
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
        \"\"\"Ask a question on a personal collection.\"\"\"
        payload = {
            "query": query,
            "top_k": top_k
        }
        if document_id:
            payload["document_id"] = document_id
        return self._post(f"/personal/collections/{collection_id}/ask", payload)
"""

if "def create_personal_collection" not in text:
    text += append_text
    with open('ui/api_client.py', 'w', encoding='utf-8') as f:
        f.write(text)
