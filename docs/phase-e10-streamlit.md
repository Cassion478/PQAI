# Phase E10: Personal Document Streamlit UI

## Objective
Provide a user interface for the Personal Document backend (E1-E9) inside the existing Streamlit application. This allows users to create collections, upload personal PDFs, and perform Retrieval-Augmented Generation (RAG) against their own private documents directly from the browser.

## Architecture
The E10 implementation strictly adheres to the client-server architecture:
`Streamlit UI -> FastAPI (E9) -> Personal Document Services (E1-E8)`

The Streamlit interface acts exclusively as a presentation layer. It does not contain any database credentials, SQLAlchemy models, vector similarity logic, or RAG instantiation. All business logic remains safely behind the FastAPI boundary.

## UI Workflow

### 1. Navigation
A new tab `"📁 Personal Documents"` has been integrated into the central navigation sidebar, ensuring the existing scientific UX remains untouched.

### 2. Collection Management
- **View Collections**: On load, the UI fetches and displays all available collections for the `default_api_user`.
- **Create Collection**: Users can input a name and create a new collection instantly.
- **Select Collection**: An active collection state is maintained via `st.session_state`. All subsequent operations (uploads, queries) are explicitly scoped to this ID.

### 3. PDF Upload & Document Listing
- **Upload**: Users upload PDFs via `st.file_uploader`. The UI streams the file bytes directly to `POST /personal/collections/{id}/documents`.
- **Display**: A list of successfully ingested documents is rendered natively in the UI (`GET /personal/collections/{id}/documents`).

### 4. Question & Answer Flow
- **Interaction**: Uses `st.chat_input` and `st.chat_message` for a native chat feel.
- **Answer Display**: The generated answer is presented in the chat bubble.
- **Source Display**: Below the answer, an expandable section lists the authoritative filename, precise page numbers, and chunk IDs returned by the RAG pipeline.
- **Validation Status**: The E7 validation status (e.g., `SUPPORTED`, `INSUFFICIENT_EVIDENCE`) is clearly exposed to the user in a monospace badge.

### 5. Local Session History
Chat turns are preserved within `st.session_state.personal_chat_history`, keyed by `collection_id`. This creates a smooth conversational UX during the current browser session without requiring permanent persistent chat logs in the backend DB.

## Current Identity Limitation
E10 inherits the E9 authentication state. Specifically, the system utilizes a development shim (`default_api_user`). True authentication, session tracking, and user-level authorization (RLS) are not implemented in E10.

## Explicit Non-Goals
E10 explicitly did **NOT** introduce:
- Authentication or RLS
- Hybrid retrieval or personal reranking
- Keyword retrieval or RRF
- Personal NL-to-SQL
- OCR support
- Background task queues (Celery)
- Direct database access from Streamlit
