from pydantic import BaseModel, Field
from typing import List, Optional
from enum import Enum

class RetrievalMode(str, Enum):
    vector = "vector"
    keyword = "keyword"
    hybrid = "hybrid"

class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, description="The search query text")
    mode: RetrievalMode = Field(..., description="The retrieval mode to use")
    top_k: int = Field(10, ge=1, le=100, description="Number of results to retrieve")
    rerank: bool = Field(False, description="Whether to apply the baseline reranker to the retrieved results")

class SearchResultItem(BaseModel):
    chunk_id: str
    paper_id: str
    content: str
    
    # Paper Metadata
    title: Optional[str] = None
    arxiv_id: Optional[str] = None
    authors: Optional[str] = None
    category: Optional[str] = None
    
    # Vector metadata
    distance: Optional[float] = None
    similarity: Optional[float] = None
    
    # Keyword metadata
    fts_rank: Optional[float] = None
    
    # Hybrid metadata
    rrf_score: Optional[float] = None
    vector_rank: Optional[int] = None
    keyword_rank: Optional[int] = None

    # Reranker metadata
    rerank_score: Optional[float] = None

class SearchResponse(BaseModel):
    query: str
    mode: RetrievalMode
    result_count: int
    results: List[SearchResultItem]

class SourceItem(BaseModel):
    paper_id: str
    arxiv_id: str
    title: str
    chunk_id: str
    chunk_index: int

class AskRequest(BaseModel):
    query: str = Field(..., min_length=1, description="The question to ask")
    top_k: int = Field(5, ge=1, le=20, description="Number of chunks to provide as context to the LLM")
    session_id: Optional[str] = Field(None, description="Optional session ID for multi-turn conversation memory")

class AskResponse(BaseModel):
    query: str
    answer: str
    sources: List[SourceItem]

class PersonalSourceItem(BaseModel):
    document_id: str
    filename: str
    page_numbers: List[int]
    chunk_id: str
    chunk_index: int

class PersonalAskRequest(BaseModel):
    query: str = Field(..., min_length=1, description="The question to ask")
    collection_id: str = Field(..., description="The user's collection ID to search within")
    document_id: Optional[str] = Field(None, description="Optional document ID to restrict search to a single document")
    top_k: int = Field(5, ge=1, le=20, description="Number of chunks to provide as context")

from enum import Enum

class ValidationStatus(str, Enum):
    SUPPORTED = "SUPPORTED"
    UNSUPPORTED = "UNSUPPORTED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    INVALID_CITATION = "INVALID_CITATION"
    VALIDATION_UNAVAILABLE = "VALIDATION_UNAVAILABLE"

class PersonalValidationResult(BaseModel):
    status: ValidationStatus
    details: Optional[str] = None

class PersonalAskResponse(BaseModel):
    query: str
    answer: str
    sources: List[PersonalSourceItem]
    collection_id: str
    validation: Optional[PersonalValidationResult] = None

class HealthResponse(BaseModel):
    status: str

class ReadinessResponse(BaseModel):
    status: str
    checks: dict[str, str]

class NL2SQLRequest(BaseModel):
    query: str = Field(..., min_length=1, description="Natural language database query")

class NL2SQLResponse(BaseModel):
    query: str
    generated_sql: str
    columns: List[str]
    rows: List[List[Optional[str]]]
    row_count: int
    execution_time_ms: float

from generation.router import RouteType

class RouterRequest(BaseModel):
    query: str = Field(..., min_length=1, description="User research question")
    session_id: Optional[str] = Field(None, description="Optional multi-turn session ID for RAG memory")
    top_k: int = Field(5, ge=1, le=20, description="Number of RAG candidate chunks to retrieve")
    force_route: Optional[RouteType] = Field(None, description="Optional forced route override ('sql', 'rag', 'unsupported')")

class RouterResponse(BaseModel):
    query: str
    route: RouteType
    confidence: float
    reasoning: str
    intent: str
    classification_source: str
    sql_response: Optional[NL2SQLResponse] = None
    rag_response: Optional[AskResponse] = None
    direct_response: Optional[str] = None
    execution_time_ms: float

class CollectionCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, description="The name of the collection")

class CollectionResponse(BaseModel):
    id: str
    name: str

class DocumentResponse(BaseModel):
    document_id: str
    filename: str
    status: Optional[str] = "READY"
    page_count: Optional[int] = None
    chunk_count: Optional[int] = None
    embedding_count: Optional[int] = None


# --- Authentication ---
class UserRegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=6, max_length=128)

class UserLoginRequest(BaseModel):
    username: str
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str

# =====================================================================
# PHASE F4 - UNIFIED QUERY
# =====================================================================

class UnifiedRouteType(str, Enum):
    SCIENTIFIC = "scientific"
    PERSONAL = "personal"
    MIXED = "mixed"

class UnifiedRouterRequest(BaseModel):
    query: str = Field(..., min_length=1, description="Unified natural language question")
    collection_id: Optional[str] = Field(None, description="Optional personal collection ID to include")
    top_k: int = Field(5, ge=1, le=20, description="Number of context chunks per domain")

class UnifiedSourceDomain(str, Enum):
    SCIENTIFIC = "scientific"
    PERSONAL = "personal"

class UnifiedSourceItem(BaseModel):
    domain: UnifiedSourceDomain
    # Shared
    chunk_id: str
    chunk_index: int
    
    # Scientific fields
    paper_id: Optional[str] = None
    arxiv_id: Optional[str] = None
    title: Optional[str] = None
    
    # Personal fields
    document_id: Optional[str] = None
    collection_id: Optional[str] = None
    filename: Optional[str] = None
    page_numbers: Optional[List[int]] = None

class UnifiedValidationResult(BaseModel):
    status: ValidationStatus
    details: Optional[str] = None

class UnifiedQueryResponse(BaseModel):
    query: str
    route: UnifiedRouteType
    answer: str
    sources: List[UnifiedSourceItem]
    validation: Optional[UnifiedValidationResult] = None
    execution_time_ms: float
