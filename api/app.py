import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import logging
from contextlib import asynccontextmanager
import time
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from api.auth import create_access_token, verify_access_token, hash_password, verify_password, dummy_verify_password
from api.schemas import UserRegisterRequest, UserLoginRequest, TokenResponse
from fastapi import FastAPI, HTTPException, Depends, Request, BackgroundTasks, status
from fastapi.responses import StreamingResponse, PlainTextResponse, JSONResponse

import psycopg
from psycopg_pool import ConnectionPool

from utils.metrics import (
    pqai_requests_total,
    pqai_request_duration_seconds,
    OBSERVABILITY_ENABLED as METRICS_ENABLED
)
from utils.telemetry import OBSERVABILITY_ENABLED as TRACING_ENABLED

if METRICS_ENABLED:
    from prometheus_client import generate_latest, CONTENT_TYPE_LATEST

if TRACING_ENABLED:
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

from api.schemas import (
    SearchRequest, SearchResponse, SearchResultItem, RetrievalMode,
    AskRequest, AskResponse, HealthResponse, ReadinessResponse,
    NL2SQLRequest, NL2SQLResponse, RouterRequest, RouterResponse
)
from db.migrate import get_conn_info
from ingestion.embedding import EmbeddingService
from retrieval.vector_search import VectorSearchService, VectorRepository
from retrieval.keyword_search import KeywordSearchService, KeywordRepository
from retrieval.hybrid_search import HybridSearchService
from retrieval.sibling_expansion import SiblingExpansionHybridSearchService
from retrieval.reranker import Reranker
from generation.llm_service import LLMService
from generation.context_builder import ContextBuilder
from generation.rag_service import RAGService
from utils.telemetry import new_span
from api.errors import (
    build_sse_error,
    raise_http_error,
    handle_psycopg_error,
    handle_runtime_error,
    handle_value_error,
    handle_unexpected_error,
)

logger = logging.getLogger("api")

# Global services initialized on startup
services = {}

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    try:
        config = get_config()
        pool = ConnectionPool(
            conninfo=get_conn_info(),
            min_size=config.db_pool_min_size,
            max_size=config.db_pool_max_size,
            timeout=config.db_pool_timeout,
            open=True,
            check=ConnectionPool.check_connection
        )

        # Test pool checkout
        with pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")

        embedding_service = EmbeddingService()
        
        if config.reranker_enabled:
            from retrieval.cross_encoder import CrossEncoderService
            cross_encoder = CrossEncoderService()
            reranker = Reranker(cross_encoder)
        else:
            logger.info("RERANKER_ENABLED=false. Skipping CrossEncoder initialization. Running in RRF-only mode.")
            reranker = Reranker(None)

        # M6: Initialize LLM Service once
        llm_service = LLMService()

        from generation.memory import ConversationMemory
        from generation.query_rewriter import QueryRewriter
        from retrieval.cache import RetrievalCache

        memory_service = ConversationMemory()
        query_rewriter = QueryRewriter(llm_service)
        retrieval_cache = RetrievalCache()

        from generation.sql_service import NL2SQLService
        sql_service = NL2SQLService(llm_service, conn_pool=pool)

        from generation.router import QueryRouter, RouterService

        def rag_factory(provided_conn=None):
            def _build_rag(c):
                v_repo = VectorRepository(conn=c)
                v_serv = VectorSearchService(embedding_service=embedding_service, repository=v_repo)
                k_repo = KeywordRepository(conn=c)
                k_serv = KeywordSearchService(repository=k_repo)
                s_hybrid = SiblingExpansionHybridSearchService(
                    rrf_k=get_config().rrf_k,
                    conn=c,
                    vector_service=v_serv,
                    keyword_service=k_serv
                )
                ctx_builder = ContextBuilder(conn=c)
                return RAGService(
                    sibling_hybrid_service=s_hybrid,
                    reranker=reranker,
                    context_builder=ctx_builder,
                    llm_service=llm_service,
                    memory=memory_service,
                    query_rewriter=query_rewriter,
                    retrieval_cache=retrieval_cache
                )
            if provided_conn:
                return _build_rag(provided_conn)
            with pool.connection() as p_conn:
                return _build_rag(p_conn)

        query_router = QueryRouter(llm_service)
        router_service = RouterService(
            router=query_router,
            sql_service=sql_service,
            rag_service_factory=rag_factory,
            conn_pool=pool
        )

        services["pool"] = pool
        services["embedding"] = embedding_service
        services["reranker"] = reranker
        services["llm_service"] = llm_service
        services["memory"] = memory_service
        services["query_rewriter"] = query_rewriter
        services["retrieval_cache"] = retrieval_cache
        services["sql_service"] = sql_service
        services["query_router"] = query_router
        services["router_service"] = router_service

        logger.info("API services initialized successfully.")
        yield
    finally:
        # Shutdown
        if "pool" in services:
            services["pool"].close()
        logger.info("API services shut down.")

app = FastAPI(
    title="PQAI Retrieval API",
    description="Production API for Vector, Keyword, and Hybrid document retrieval.",
    lifespan=lifespan
)

if TRACING_ENABLED:
    FastAPIInstrumentor.instrument_app(app)

@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    if not METRICS_ENABLED:
        return await call_next(request)

    start_time = time.perf_counter()
    response = await call_next(request)
    duration = time.perf_counter() - start_time

    endpoint = request.url.path
    # Try to extract a logical route pattern if possible, to avoid cardinality explosion
    if request.scope.get("route"):
        endpoint = request.scope["route"].path

    pqai_requests_total.labels(
        endpoint=endpoint,
        method=request.method,
        status_code=response.status_code
    ).inc()

    pqai_request_duration_seconds.labels(
        endpoint=endpoint
    ).observe(duration)

    return response

@app.get("/metrics")
def metrics():
    if not METRICS_ENABLED:
        raise HTTPException(status_code=404, detail="Metrics disabled")
    return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)

from fastapi.responses import JSONResponse
from utils.config import get_config

@app.get("/health", response_model=HealthResponse)
def health_check():
    """
    Liveness probe. Determines if the application process is running.
    Does not check external dependencies.
    """
    return HealthResponse(status="ok")

@app.get("/ready", response_model=ReadinessResponse)
def readiness_check():
    """
    Readiness probe. Determines if the application can serve RAG requests
    by verifying critical dependencies (PostgreSQL and LLM configuration).
    """
    checks = {"database": "ok", "llm": "ok"}
    is_ready = True

    # 1. Database Check
    try:
        pool = services.get("pool")
        if not pool:
            raise Exception("Database pool not initialized")
        with pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
    except Exception as e:
        logger.error(f"Readiness check failed (database): {type(e).__name__}")
        checks["database"] = "error"
        is_ready = False

    # 2. LLM Configuration Check
    try:
        # get_config() validates the current environment against AppConfig rules,
        # ensuring required API keys and provider models are correctly set.
        get_config()
        # Additionally, verify the LLMService was successfully initialized in lifespan
        if not services.get("llm_service"):
            raise Exception("LLMService not initialized")
    except Exception as e:
        logger.error(f"Readiness check failed (llm): {type(e).__name__}")
        checks["llm"] = "error"
        is_ready = False

    status_str = "ready" if is_ready else "not_ready"
    response_obj = ReadinessResponse(status=status_str, checks=checks)

    if not is_ready:
        return JSONResponse(status_code=503, content=response_obj.model_dump())
    return response_obj

@app.post("/search", response_model=SearchResponse)
def search(request: SearchRequest):
    try:
        pool = services.get("pool")
        embedding_service = services.get("embedding")
        reranker = services.get("reranker")

        # Acquire a database connection for this request
        with pool.connection() as conn:
            # We dynamically instantiate the repos and services per-request
            # to safely inject the borrowed connection.
            vector_repo = VectorRepository(conn=conn)
            vector_service = VectorSearchService(embedding_service=embedding_service, repository=vector_repo)

            keyword_repo = KeywordRepository(conn=conn)
            keyword_service = KeywordSearchService(repository=keyword_repo)

            # M5: Use paper-level sibling expansion to improve first-stage recall.
            # For plain hybrid queries, use the standard service (no sibling overhead).
            # For reranked queries, use sibling expansion so the Cross-Encoder sees all
            # chunks of retrieved papers and can pick the most relevant one.
            config = get_config()
            hybrid_service = HybridSearchService(
                rrf_k=config.rrf_k,
                vector_service=vector_service,
                keyword_service=keyword_service
            )
            sibling_hybrid_service = SiblingExpansionHybridSearchService(
                rrf_k=get_config().rrf_k,
                conn=conn,
                vector_service=vector_service,
                keyword_service=keyword_service,
            )

            results = []
            if request.rerank:
                if request.mode != RetrievalMode.hybrid:
                    raise ValueError("Reranking is currently only supported with hybrid retrieval mode.")
                # Fetch a larger pool of candidates with paper-level sibling expansion (M5).
                # sibling_hybrid_service ensures all chunks of retrieved papers are present
                # so the Cross-Encoder can rank the most relevant sibling to the top.
                candidate_k = min(request.top_k * 4, 50)
                raw_results = sibling_hybrid_service.search(request.query, candidate_k)
                reranked_results = reranker.rerank(request.query, raw_results, request.top_k)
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
                raw_results = vector_service.search(request.query, request.top_k)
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
                raw_results = keyword_service.search(request.query, request.top_k)
                results = [
                    SearchResultItem(
                        chunk_id=r.chunk_id,
                        paper_id=r.paper_id,
                        content=r.content,
                        fts_rank=r.fts_rank
                    ) for r in raw_results
                ]
            elif request.mode == RetrievalMode.hybrid:
                raw_results = hybrid_service.search(request.query, request.top_k)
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

            paper_ids = list({r.paper_id for r in results if r.paper_id})
            if paper_ids:
                with conn.cursor() as cur:
                    cur.execute("SELECT id, title, arxiv_id FROM papers WHERE id = ANY(%s)", (paper_ids,))
                    metadata_map = {str(row[0]): {"title": row[1], "arxiv_id": row[2]} for row in cur.fetchall()}
                    for r in results:
                        if r.paper_id in metadata_map:
                            r.title = metadata_map[r.paper_id]["title"]
                            r.arxiv_id = metadata_map[r.paper_id]["arxiv_id"]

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


@app.post("/ask", response_model=AskResponse)
def ask(request: AskRequest):
    """
    RAG Endpoint: Retrieves relevant chunks using Hybrid+Rerank+Sibling Expansion,
    builds a context string, and asks an LLM to generate an answer.
    """
    pool: ConnectionPool = services.get("pool")
    if not pool:
        raise HTTPException(status_code=500, detail="Database pool not initialized")

    span = new_span()
    try:
        with pool.connection() as conn:
            vector_repo = VectorRepository(conn=conn)
            vector_service = VectorSearchService(embedding_service=services["embedding"], repository=vector_repo)
            keyword_repo = KeywordRepository(conn=conn)
            keyword_service = KeywordSearchService(repository=keyword_repo)

            sibling_hybrid_service = SiblingExpansionHybridSearchService(
                rrf_k=get_config().rrf_k,
                conn=conn,
                vector_service=vector_service,
                keyword_service=keyword_service,
            )
            context_builder = ContextBuilder(conn=conn)

            rag_service = RAGService(
                sibling_hybrid_service=sibling_hybrid_service,
                reranker=services["reranker"],
                context_builder=context_builder,
                llm_service=services["llm_service"],
                memory=services["memory"],
                query_rewriter=services["query_rewriter"],
                retrieval_cache=services["retrieval_cache"]
            )

            response = rag_service.answer(request, span=span)
            span.end()
            span.emit()
            return response

    except psycopg.Error as e:
        code = handle_psycopg_error(e, span=span, context="/ask")
        span.end()
        span.emit()
        raise_http_error(code, request_id=span.request_id)
    except ValueError as e:
        code = handle_value_error(e, span=span, context="/ask")
        span.end()
        span.emit()
        raise_http_error(code, request_id=span.request_id)
    except RuntimeError as e:
        code = handle_runtime_error(e, span=span, context="/ask")
        span.end()
        span.emit()
        raise_http_error(code, request_id=span.request_id)
    except Exception as e:
        code = handle_unexpected_error(e, span=span, context="/ask")
        span.end()
        span.emit()
        raise_http_error(code, request_id=span.request_id)

@app.post("/chat")
def chat(request: AskRequest):
    """
    Streaming RAG Endpoint: Same as /ask, but streams the response via Server-Sent Events (SSE).
    """
    pool: ConnectionPool = services.get("pool")
    if not pool:
        raise HTTPException(status_code=500, detail="Database pool not initialized")

    span = new_span()

    def sse_generator():
        try:
            with pool.connection() as conn:
                vector_repo = VectorRepository(conn=conn)
                vector_service = VectorSearchService(embedding_service=services["embedding"], repository=vector_repo)
                keyword_repo = KeywordRepository(conn=conn)
                keyword_service = KeywordSearchService(repository=keyword_repo)

                sibling_hybrid_service = SiblingExpansionHybridSearchService(
                rrf_k=get_config().rrf_k,
                    conn=conn,
                    vector_service=vector_service,
                    keyword_service=keyword_service,
                )
                context_builder = ContextBuilder(conn=conn)

                rag_service = RAGService(
                    sibling_hybrid_service=sibling_hybrid_service,
                    reranker=services["reranker"],
                    context_builder=context_builder,
                    llm_service=services["llm_service"],
                    memory=services["memory"],
                    query_rewriter=services["query_rewriter"],
                    retrieval_cache=services["retrieval_cache"]
                )

                for event in rag_service.stream_answer(request, span=span):
                    yield f"event: {event['event']}\ndata: {event['data']}\n\n"

        except psycopg.Error as e:
            code = handle_psycopg_error(e, span=span, context="/chat")
            yield build_sse_error(code, request_id=span.request_id)
        except ValueError as e:
            code = handle_value_error(e, span=span, context="/chat")
            yield build_sse_error(code, request_id=span.request_id)
        except RuntimeError as e:
            code = handle_runtime_error(e, span=span, context="/chat")
            yield build_sse_error(code, request_id=span.request_id)
        except Exception as e:
            code = handle_unexpected_error(e, span=span, context="/chat")
            yield build_sse_error(code, request_id=span.request_id)
        finally:
            # Emit exactly one telemetry record per streaming request
            span.end()
            span.emit()

    return StreamingResponse(sse_generator(), media_type="text/event-stream")


@app.post("/sql", response_model=NL2SQLResponse)
def nl_to_sql(request: NL2SQLRequest):
    """
    Phase 12 NL-to-SQL Endpoint: Translates a natural language metadata question into a
    validated, read-only PostgreSQL query and returns execution results.
    """
    pool: ConnectionPool = services.get("pool")
    if not pool:
        raise HTTPException(status_code=500, detail="Database pool not initialized")

    span = new_span()
    try:
        from generation.sql_service import NL2SQLService
        sql_service: NL2SQLService = services.get("sql_service")
        if not sql_service:
            sql_service = NL2SQLService(services["llm_service"], conn_pool=pool)

        result = sql_service.execute_nl_query(request.query)
        span.end()
        span.emit()

        return NL2SQLResponse(**result)

    except psycopg.Error as e:
        code = handle_psycopg_error(e, span=span, context="/sql")
        span.end()
        span.emit()
        raise_http_error(code, request_id=span.request_id)
    except ValueError as e:
        code = handle_value_error(e, span=span, context="/sql")
        span.end()
        span.emit()
        raise_http_error(code, request_id=span.request_id)
    except RuntimeError as e:
        code = handle_runtime_error(e, span=span, context="/sql")
        span.end()
        span.emit()
        raise_http_error(code, request_id=span.request_id)
    except Exception as e:
        code = handle_unexpected_error(e, span=span, context="/sql")
        span.end()
        span.emit()
        raise_http_error(code, request_id=span.request_id)


@app.post("/router", response_model=RouterResponse)
def route_query(request: RouterRequest):
    """
    Phase 15 Router Endpoint: Classifies natural language research queries and dispatches
    them to NL2SQLService, RAGService, or returns a direct unsupported response.
    """
    pool: ConnectionPool = services.get("pool")
    if not pool:
        raise HTTPException(status_code=500, detail="Database pool not initialized")

    span = new_span()
    try:
        from generation.router import RouterService
        router_service: RouterService = services.get("router_service")
        if not router_service:
            from generation.router import QueryRouter
            llm_serv = services["llm_service"]
            sql_serv = services["sql_service"]
            q_router = QueryRouter(llm_serv)
            router_service = RouterService(router=q_router, sql_service=sql_serv, conn_pool=pool)

        with pool.connection() as conn:
            result = router_service.execute(
                query=request.query,
                session_id=request.session_id,
                top_k=request.top_k,
                force_route=request.force_route,
                conn=conn
            )
        span.end()
        span.emit()

        return RouterResponse(**result)

    except psycopg.Error as e:
        code = handle_psycopg_error(e, span=span, context="/router")
        span.end()
        span.emit()
        raise_http_error(code, request_id=span.request_id)
    except ValueError as e:
        code = handle_value_error(e, span=span, context="/router")
        span.end()
        span.emit()
        raise_http_error(code, request_id=span.request_id)
    except RuntimeError as e:
        code = handle_runtime_error(e, span=span, context="/router")
        span.end()
        span.emit()
        raise_http_error(code, request_id=span.request_id)
    except Exception as e:
        code = handle_unexpected_error(e, span=span, context="/router")
        span.end()
        span.emit()
        raise_http_error(code, request_id=span.request_id)


# =====================================================================
# PHASE E9 - PERSONAL DOCUMENT API
# =====================================================================

from fastapi import UploadFile, File, Form
from pydantic import ValidationError
import os
import shutil
import psycopg.errors
import tempfile
import uuid

from api.schemas import (
    CollectionCreateRequest, CollectionResponse, DocumentResponse, PersonalAskRequest, PersonalAskResponse
)
from ingestion.document_ingestion import DocumentIngestionService
from ingestion.document_repository import DocumentRepository
from ingestion.document_parser import PDFParser
from ingestion.document_embedder import DocumentEmbeddingProcessor
from ingestion.background_processing import process_document_background
from generation.personal_rag import PersonalRAGService, PersonalContextBuilder
from generation.personal_validator import PersonalAnswerValidator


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
def login(request: OAuth2PasswordRequestForm = Depends()):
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

@app.post("/personal/collections", response_model=CollectionResponse)
def create_personal_collection(request: CollectionCreateRequest, current_user: str = Depends(get_current_user)):
    pool = services.get("pool")
    if not pool:
        raise HTTPException(status_code=500, detail="Database pool not initialized")
    
    try:
        with pool.connection() as conn:
            user_id = current_user
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO collections (user_id, name) VALUES (%s, %s) RETURNING id, name", 
                    (user_id, request.name)
                )
                row = cur.fetchone()
                conn.commit()
                return CollectionResponse(id=str(row[0]), name=row[1])
    except Exception as e:
        logger.error(f"Error creating collection: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")

@app.get("/personal/collections")
def list_personal_collections(current_user: str = Depends(get_current_user)):
    pool = services.get("pool")
    if not pool:
        raise HTTPException(status_code=500, detail="Database pool not initialized")
        
    try:
        with pool.connection() as conn:
            user_id = current_user
            with conn.cursor() as cur:
                cur.execute("SELECT id, name FROM collections WHERE user_id = %s", (user_id,))
                rows = cur.fetchall()
                return [CollectionResponse(id=str(r[0]), name=r[1]) for r in rows]
    except Exception as e:
        logger.error(f"Error listing collections: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")

@app.post("/personal/collections/{collection_id}/documents", response_model=DocumentResponse, status_code=status.HTTP_202_ACCEPTED)
def upload_personal_document(
    collection_id: str, 
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...), 
    current_user: str = Depends(get_current_user)
):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")
        
    pool = services.get("pool")
    if not pool:
        raise HTTPException(status_code=500, detail="Database pool not initialized")
        
    tmp_dir = tempfile.mkdtemp()
    path = os.path.join(tmp_dir, f"{uuid.uuid4()}.pdf")
    try:
        # F2.2 Streaming File Handling
        with open(path, 'wb') as f_out:
            shutil.copyfileobj(file.file, f_out)
            
        with pool.connection() as conn:
            # Enforce Isolation
            with conn.cursor() as cur:
                user_id = current_user
                cur.execute("SELECT id FROM collections WHERE id = %s AND user_id = %s", (collection_id, user_id))
                if not cur.fetchone():
                    # Cleanup on auth failure
                    os.remove(path)
                    os.rmdir(tmp_dir)
                    raise HTTPException(status_code=404, detail="Collection not found")
            
            repo = DocumentRepository(conn)
            owner_token = str(uuid.uuid4())
            
            # Synchronous Fast Hash
            parser = PDFParser()
            try:
                content_hash = parser.get_content_hash(path)
            except Exception as e:
                os.remove(path)
                os.rmdir(tmp_dir)
                raise HTTPException(status_code=400, detail="Failed to read PDF file for hashing.")
            
            # Database Insertion & F2 State Recovery
            try:
                document_id = repo.insert_document(
                    collection_id=collection_id,
                    filepath=path,
                    filename=file.filename,
                    content_hash=content_hash,
                    owner_token=owner_token
                )
                conn.commit()
            except psycopg.errors.UniqueViolation:
                conn.rollback()
                existing = repo.get_document_by_hash(collection_id, content_hash)
                if not existing:
                    os.remove(path)
                    os.rmdir(tmp_dir)
                    raise HTTPException(status_code=500, detail="Document disappeared after UniqueViolation.")
                
                status = existing["status"]
                document_id = existing["id"]
                
                if status == "READY":
                    os.remove(path)
                    os.rmdir(tmp_dir)
                    raise HTTPException(status_code=409, detail="Document already exists and is fully processed.")
                elif status == "PROCESSING":
                    if repo.claim_stale_processing(document_id, stale_minutes=10, owner_token=owner_token):
                        conn.commit()
                        logger.info(f"Claimed stale document {document_id} for recovery with new owner.")
                    else:
                        os.remove(path)
                        os.rmdir(tmp_dir)
                        raise HTTPException(status_code=409, detail="Document is currently being processed by another request.")
                elif status == "FAILED":
                    with conn.cursor() as cur:
                        cur.execute("UPDATE documents SET status = 'PROCESSING', processing_owner = %s, processing_started_at = CURRENT_TIMESTAMP WHERE id = %s AND status = 'FAILED'", (owner_token, document_id))
                        if cur.rowcount == 0:
                            os.remove(path)
                            os.rmdir(tmp_dir)
                            raise HTTPException(status_code=409, detail="Failed to recover document")
                    conn.commit()
                    logger.info(f"Recovering failed document {document_id} with new owner.")
            except Exception as e:
                os.remove(path)
                os.rmdir(tmp_dir)
                raise
                
        # Schedule F3 Background Task
        background_tasks.add_task(
            process_document_background,
            document_id=str(document_id),
            temp_path=path,
            tmp_dir=tmp_dir,
            owner_token=owner_token,
            pool=pool,
            embedding_service=services.get("embedding")
        )
        
        # Return 202 Accepted immediately
        return DocumentResponse(
            document_id=str(document_id),
            filename=file.filename,
            status="PROCESSING",
            page_count=0,
            chunk_count=0,
            embedding_count=0
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error in upload endpoint: {e}")
        # Clean up if background task was not scheduled
        if os.path.exists(path):
            os.remove(path)
        if os.path.exists(tmp_dir):
            os.rmdir(tmp_dir)
        raise HTTPException(status_code=500, detail="Failed to initialize document processing.")

@app.get("/personal/collections/{collection_id}/documents")
def list_personal_documents(collection_id: str, current_user: str = Depends(get_current_user)):
    pool = services.get("pool")
    if not pool:
        raise HTTPException(status_code=500, detail="Database pool not initialized")
        
    try:
        with pool.connection() as conn:
            with conn.cursor() as cur:
                user_id = current_user
                cur.execute("SELECT id FROM collections WHERE id = %s AND user_id = %s", (collection_id, user_id))
                if not cur.fetchone():
                    raise HTTPException(status_code=404, detail="Collection not found")
                    
                cur.execute("SELECT id, filename, created_at, status FROM documents WHERE collection_id = %s", (collection_id,))
                rows = cur.fetchall()
                return [{"document_id": str(r[0]), "filename": r[1], "created_at": r[2], "status": r[3]} for r in rows]
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error listing documents: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")

from pydantic import BaseModel
from typing import Optional
class AskBody(BaseModel):
    query: str
    document_id: Optional[str] = None
    top_k: int = 5

@app.post("/personal/collections/{collection_id}/ask", response_model=PersonalAskResponse)
def ask_personal_question(collection_id: str, body: AskBody, current_user: str = Depends(get_current_user)):
    pool = services.get("pool")
    if not pool:
        raise HTTPException(status_code=500, detail="Database pool not initialized")
        
    span = new_span()
    try:
        with pool.connection() as conn:
            # Collection auth
            user_id = current_user
            with conn.cursor() as cur:
                cur.execute("SELECT id FROM collections WHERE id = %s AND user_id = %s", (collection_id, user_id))
                if not cur.fetchone():
                    raise HTTPException(status_code=404, detail="Collection not found")
            
            # Setup E6 dependencies
            vector_repo = VectorRepository(conn)
            vector_service = VectorSearchService(embedding_service=services["embedding"], repository=vector_repo)
            
            context_builder = PersonalContextBuilder()
            llm_service = LLMService()
            validator = PersonalAnswerValidator(llm_service)
            
            rag_service = PersonalRAGService(
                vector_search_service=vector_service,
                context_builder=context_builder,
                llm_service=llm_service,
                validator=validator
            )
            
            req = PersonalAskRequest(
                query=body.query,
                collection_id=collection_id,
                document_id=body.document_id,
                top_k=body.top_k
            )
            
            response = rag_service.answer(req)
            
            span.end()
            span.emit()
            return response
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error asking personal question: {e}")
        span.end()
        span.emit()
        raise HTTPException(status_code=500, detail="Internal server error")

    # Bootstrap default_api_user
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
    

from api.schemas import UnifiedRouterRequest, UnifiedQueryResponse
from generation.unified_router import UnifiedQueryRouter
from generation.unified_rag import UnifiedRAGService

@app.post("/query/unified", response_model=UnifiedQueryResponse)
def unified_query(request: UnifiedRouterRequest, current_user: str = Depends(get_current_user)):
    pool = services.get("pool")
    if not pool:
        raise HTTPException(status_code=500, detail="Database pool not initialized")
        
    span = new_span()
    try:
        with pool.connection() as conn:
            # 1. Collection auth check if a collection_id is provided
            if request.collection_id:
                with conn.cursor() as cur:
                    cur.execute("SELECT id FROM collections WHERE id = %s AND user_id = %s", (request.collection_id, current_user))
                    if not cur.fetchone():
                        raise HTTPException(status_code=404, detail="Collection not found")
                        
            # 2. Setup Services
            llm_service = services["llm_service"]
            unified_router = UnifiedQueryRouter(llm_service)
            
            # Setup scientific RAG Service
            vector_repo = VectorRepository(conn=conn)
            vector_service = VectorSearchService(embedding_service=services["embedding"], repository=vector_repo)
            keyword_repo = KeywordRepository(conn=conn)
            keyword_service = KeywordSearchService(repository=keyword_repo)
            
            sibling_hybrid_service = SiblingExpansionHybridSearchService(
                rrf_k=get_config().rrf_k,
                conn=conn,
                vector_service=vector_service,
                keyword_service=keyword_service,
            )
            context_builder = ContextBuilder(conn=conn)
            
            from generation.rag_service import RAGService
            sci_rag = RAGService(
                sibling_hybrid_service=sibling_hybrid_service,
                reranker=services["reranker"],
                context_builder=context_builder,
                llm_service=llm_service,
                memory=services["memory"],
                query_rewriter=services["query_rewriter"],
                retrieval_cache=services["retrieval_cache"]
            )
            
            # Setup personal RAG Service
            from generation.personal_rag import PersonalRAGService, PersonalContextBuilder
            pers_context_builder = PersonalContextBuilder()
            pers_rag = PersonalRAGService(
                vector_search_service=vector_service,
                context_builder=pers_context_builder,
                llm_service=llm_service
            )
            
            # Setup Unified RAG Service
            unified_rag = UnifiedRAGService(
                router=unified_router,
                scientific_rag=sci_rag,
                personal_rag=pers_rag,
                llm_service=llm_service
            )
            
            response = unified_rag.execute(request)
            
            span.end()
            span.emit()
            return response
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in unified query: {e}")
        span.end()
        span.emit()
        raise HTTPException(status_code=500, detail="Internal server error")
