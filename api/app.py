import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
import psycopg

from api.schemas import SearchRequest, SearchResponse, SearchResultItem, RetrievalMode
from db.migrate import get_connection
from ingestion.embedding import EmbeddingService
from retrieval.vector_search import VectorSearchService, VectorRepository
from retrieval.keyword_search import KeywordSearchService, KeywordRepository
from retrieval.hybrid_search import HybridSearchService
from retrieval.reranker import Reranker

logger = logging.getLogger("api")

# Global services initialized on startup
services = {}

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    try:
        conn = get_connection()
        conn.autocommit = True
        
        # Test connection
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
            
        embedding_service = EmbeddingService()
        vector_repo = VectorRepository(conn=conn)
        vector_service = VectorSearchService(embedding_service=embedding_service, repository=vector_repo)
        
        keyword_repo = KeywordRepository(conn=conn)
        keyword_service = KeywordSearchService(repository=keyword_repo)
        
        hybrid_service = HybridSearchService(
            vector_service=vector_service,
            keyword_service=keyword_service
        )
        
        reranker = Reranker()
        services["conn"] = conn
        services["vector"] = vector_service
        services["keyword"] = keyword_service
        services["hybrid"] = hybrid_service
        services["reranker"] = reranker
        
        logger.info("API services initialized successfully.")
        yield
    finally:
        # Shutdown
        if "conn" in services and not services["conn"].closed:
            services["conn"].close()
        logger.info("API services shut down.")

app = FastAPI(
    title="PQAI Retrieval API",
    description="Production API for Vector, Keyword, and Hybrid document retrieval.",
    lifespan=lifespan
)

@app.get("/health")
def health_check():
    # Verify DB connectivity
    try:
        conn = services.get("conn")
        if not conn or conn.closed:
            raise Exception("Database connection closed")
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        raise HTTPException(status_code=503, detail="Database unavailable")
        
    return {"status": "ok"}

@app.post("/search", response_model=SearchResponse)
def search(request: SearchRequest):
    try:
        results = []
        if request.rerank:
            if request.mode != RetrievalMode.hybrid:
                raise ValueError("Reranking is currently only supported with hybrid retrieval mode.")
            # Fetch a larger pool of candidates
            raw_results = services["hybrid"].search(request.query, request.top_k * 2)
            reranked_results = services["reranker"].rerank(raw_results, request.top_k)
            results = [
                SearchResultItem(
                    chunk_id=r.chunk_id,
                    paper_id=r.paper_id,
                    content=r.content,
                    similarity=r.similarity,
                    fts_rank=r.fts_rank,
                    rrf_score=r.rrf_score,
                    vector_rank=r.vector_rank,
                    keyword_rank=r.keyword_rank,
                    rerank_score=r.rerank_score
                ) for r in reranked_results
            ]
        elif request.mode == RetrievalMode.vector:
            raw_results = services["vector"].search(request.query, request.top_k)
            results = [
                SearchResultItem(
                    chunk_id=r.chunk_id,
                    paper_id=r.paper_id,
                    content=r.content,
                    distance=r.distance,
                    similarity=r.similarity
                ) for r in raw_results
            ]
        elif request.mode == RetrievalMode.keyword:
            raw_results = services["keyword"].search(request.query, request.top_k)
            results = [
                SearchResultItem(
                    chunk_id=r.chunk_id,
                    paper_id=r.paper_id,
                    content=r.content,
                    fts_rank=r.fts_rank
                ) for r in raw_results
            ]
        elif request.mode == RetrievalMode.hybrid:
            raw_results = services["hybrid"].search(request.query, request.top_k)
            results = [
                SearchResultItem(
                    chunk_id=r.chunk_id,
                    paper_id=r.paper_id,
                    content=r.content,
                    distance=r.distance,
                    similarity=r.similarity,
                    fts_rank=r.fts_rank,
                    rrf_score=r.rrf_score,
                    vector_rank=r.vector_rank,
                    keyword_rank=r.keyword_rank
                ) for r in raw_results
            ]
            
        return SearchResponse(
            query=request.query,
            mode=request.mode,
            result_count=len(results),
            results=results
        )
    except psycopg.Error as e:
        logger.error(f"Database error during search: {e}")
        raise HTTPException(status_code=500, detail="Internal database error")
    except ValueError as e:
        # e.g., missing top_k or bad inputs passed past pydantic
        logger.warning(f"Validation error: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Unexpected error during search: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")
