# Phase E9 — Personal Document API Integration

## Purpose
This phase exposes the already-existing E1-E8 personal document intelligence backend (Ingestion, Retrieval, and RAG) through a set of FastAPI endpoints. 

It does **NOT** implement authentication, Streamlit UI, reranking, hybrid search, or new retrieval algorithms. It simply surfaces the existing capability over HTTP.

## Endpoints

### 1. Create a Collection
Creates a new personal document collection.

**POST** `/personal/collections`
```json
{
  "name": "My Research Papers"
}
```
**Response:**
```json
{
  "id": "123e4567-e89b-12d3-a456-426614174000",
  "name": "My Research Papers"
}
```

### 2. List Collections
Lists all personal collections for the user.

**GET** `/personal/collections`
**Response:**
```json
[
  {
    "id": "123e4567-e89b-12d3-a456-426614174000",
    "name": "My Research Papers"
  }
]
```

### 3. Upload a Document
Uploads a PDF into a specific collection. Ingests, chunks, and embeds the document synchronously.

**POST** `/personal/collections/{collection_id}/documents`
*Content-Type: multipart/form-data*
Field: `file` (PDF file)

**Response:**
```json
{
  "document_id": "987e6543-e21b-12d3-a456-426614174111",
  "filename": "machine_learning.pdf",
  "page_count": 12,
  "chunk_count": 34,
  "embedding_count": 34
}
```

### 4. List Documents
Lists all documents within a specific collection.

**GET** `/personal/collections/{collection_id}/documents`
**Response:**
```json
[
  {
    "document_id": "987e6543-e21b-12d3-a456-426614174111",
    "filename": "machine_learning.pdf",
    "created_at": "2026-09-25T12:00:00Z"
  }
]
```

### 5. Ask a Question
Performs retrieval-augmented generation (RAG) using only the specified collection's documents.

**POST** `/personal/collections/{collection_id}/ask`
```json
{
  "query": "What methodology does this paper use?",
  "top_k": 5
}
```
**Response:**
```json
{
  "query": "What methodology does this paper use?",
  "answer": "The paper uses...",
  "sources": [...],
  "validation": {
    "status": "SUPPORTED"
  }
}
```

## Collection Isolation
All endpoints that operate on or within a collection (`/documents`, `/ask`) strictly enforce collection boundaries. A user cannot query a document or retrieve context from a collection that doesn't match the requested `collection_id`. The API layer validates collection ownership before invoking the backend pipelines.

## Current Authentication Limitation
**Authentication and production authorization (like JWT, user sessions, or Row-Level Security) are NOT yet implemented.** 
Currently, the API seamlessly assigns a mock `default_api_user` to collections and operations for demonstration purposes. Security should not be relied upon in production until an explicit auth phase is complete.

## Explicit Non-Goals
* No new RAG architectural changes.
* No changes to scientific document retrieval or endpoints.
* No Chat UI or conversational memory endpoints.
* No NL-to-SQL for personal documents.
* No reranking or hybrid search for personal documents (pure vector search only).
