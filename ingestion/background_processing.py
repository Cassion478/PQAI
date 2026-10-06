import os
import logging
from typing import Optional
from psycopg_pool import ConnectionPool

from ingestion.document_parser import PDFParser
from ingestion.document_chunker import DocumentChunker
from ingestion.document_repository import DocumentRepository
from ingestion.document_embedder import DocumentEmbeddingProcessor
from utils.telemetry import new_span

logger = logging.getLogger("background_processing")

def process_document_background(
    document_id: str, 
    temp_path: str, 
    tmp_dir: str, 
    owner_token: str, 
    pool: ConnectionPool,
    embedding_service: Optional['EmbeddingService'] = None
):
    """
    F3 Asynchronous Document Processing Worker.
    Runs text extraction, chunking, embedding, and state transitions
    without blocking the API.
    """
    span = new_span()
    span.name = "process_document_background"
    span.document_id = document_id
    
    if not pool:
        logger.error("No database pool provided to background worker.")
        cleanup_temp_files(temp_path, tmp_dir)
        span.end()
        span.emit()
        return

    try:
        with pool.connection() as conn:
            repo = DocumentRepository(conn)
            
            # 1. Parsing & Chunking
            parser = PDFParser()
            try:
                content_hash, pages = parser.parse(temp_path)
            except Exception as e:
                logger.error(f"PDF Parsing failed for doc {document_id}: {e}")
                repo.update_document_status(document_id, "FAILED", owner_token=owner_token)
                conn.commit()
                span.mark_failure("parsing_failed")
                return

            chunker = DocumentChunker()
            chunks = chunker.chunk_document(document_id=document_id, pages=pages)
            
            # Save chunks
            try:
                with conn.transaction():
                    repo.insert_chunks(chunks, strategy_name=chunker.strategy_name)
            except Exception as e:
                logger.error(f"Chunk insertion failed for doc {document_id}: {e}")
                repo.update_document_status(document_id, "FAILED", owner_token=owner_token)
                conn.commit()
                span.mark_failure("chunking_failed")
                return

            # 2. Embedding
            embedder = DocumentEmbeddingProcessor(conn, embedding_service=embedding_service)
            try:
                embedding_count = embedder.embed_document(document_id, owner_token=owner_token)
            except Exception as e:
                logger.error(f"Embedding failed for doc {document_id}: {e}")
                repo.update_document_status(document_id, "FAILED", owner_token=owner_token)
                conn.commit()
                span.mark_failure("embedding_failed")
                return
                
            # 3. Completeness Verification
            try:
                unembedded = repo.get_unembedded_chunks(
                    embedder.meta['embedding_model'], 
                    embedder.meta['model_version'], 
                    document_id=document_id, 
                    limit=1
                )
                if unembedded:
                    logger.error(f"Completeness verification failed for doc {document_id}")
                    repo.update_document_status(document_id, "FAILED", owner_token=owner_token)
                    conn.commit()
                    span.mark_failure("completeness_failed")
                else:
                    repo.update_document_status(document_id, "READY", owner_token=owner_token)
                    conn.commit()
                    logger.info(f"Successfully processed document {document_id} to READY state.")
            except Exception as e:
                logger.error(f"Completeness verification crashed for doc {document_id}: {e}")
                repo.update_document_status(document_id, "FAILED", owner_token=owner_token)
                conn.commit()
                span.mark_failure("verification_crashed")

    except Exception as e:
        logger.error(f"Unexpected error in background processing for doc {document_id}: {e}")
        span.mark_failure("unexpected_error")
        try:
            with pool.connection() as conn:
                repo = DocumentRepository(conn)
                repo.update_document_status(document_id, "FAILED", owner_token=owner_token)
                conn.commit()
        except Exception as inner_e:
            logger.error(f"Failed to mark document as FAILED after crash: {inner_e}")
    finally:
        cleanup_temp_files(temp_path, tmp_dir)
        span.end()
        span.emit()

def cleanup_temp_files(temp_path: str, tmp_dir: str):
    try:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        if os.path.exists(tmp_dir):
            os.rmdir(tmp_dir)
    except Exception as e:
        logger.error(f"Failed to clean up temporary files: {e}")
