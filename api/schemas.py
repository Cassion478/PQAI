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
