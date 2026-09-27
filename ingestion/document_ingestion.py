import os
import logging
from typing import Optional
import psycopg

from ingestion.document_models import DocumentIngestionResult
from ingestion.document_parser import PDFParser
from ingestion.document_chunker import DocumentChunker
from ingestion.document_repository import DocumentRepository

logger = logging.getLogger("document_ingestion")

class DocumentIngestionService:
    """
    Coordinates E2/E3 Document Ingestion Foundation pipeline:
    Validate -> Hash -> Parse -> Check Duplicates -> Persist Document -> Chunk -> Persist Chunks
    """
    def __init__(self, conn: psycopg.Connection, parser: Optional[PDFParser] = None, chunker: Optional[DocumentChunker] = None):
        self.conn = conn
        self.parser = parser or PDFParser()
        self.chunker = chunker or DocumentChunker()
        self.repo = DocumentRepository(conn)

    def ingest_pdf(self, filepath: str, collection_id: str, owner_token: str = None) -> DocumentIngestionResult:
        """
        Safely processes a PDF, chunks it, and persists metadata and chunks.
        Does NOT implement embedding, retrieval, or authorization yet.
        """
        filename = os.path.basename(filepath)
        result = DocumentIngestionResult(success=False, filepath=filepath, filename=filename)

        try:
            # 1. Structural Validation (Collection Exists)
            if not self.repo.collection_exists(collection_id):
                result.error_message = "Target collection does not exist."
                return result

            # 2. Extract & Hash (Pure functional, no DB state changes)
            content_hash, pages = self.parser.parse(filepath)
            result.content_hash = content_hash
            result.pages = pages
            result.page_count = len(pages)

            # 3. Database Persistence Transaction (Document + Chunks)
            with self.conn.transaction():
                # Enforce Duplicate Policy: Same content in same collection -> Duplicate
                # Our schema has UNIQUE(collection_id, content_hash), so this avoids an IntegrityError.
                # We let the unique constraint handle concurrent duplicates.
                # psycopg.errors.UniqueViolation will be caught below.

                doc_id = self.repo.insert_document(
                    collection_id=collection_id,
                    filepath=filepath,
                    filename=filename,
                    content_hash=content_hash,
                    owner_token=owner_token
                )

                result.document_id = doc_id

                # Chunk document
                chunks = self.chunker.chunk_document(document_id=doc_id, pages=pages)
                self.repo.insert_chunks(chunks, strategy_name=self.chunker.strategy_name)

                result.success = True
                logger.info(f"Successfully ingested {filename} (ID: {doc_id}) into collection {collection_id} with {len(chunks)} chunks.")

        except (ValueError, FileNotFoundError) as e:
            # Safe domain errors
            logger.warning(f"Validation/Extraction failed for {filepath}: {e}")
            result.error_message = str(e)
        except psycopg.errors.UniqueViolation:
            # Re-raise to let the API layer handle the recovery logic
            raise
        except Exception as e:
            # Unexpected errors
            logger.error(f"Unexpected ingestion failure for {filepath}: {e}")
            result.error_message = "An unexpected error occurred during ingestion."

        return result
