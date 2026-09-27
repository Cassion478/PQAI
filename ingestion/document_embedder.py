import logging
import psycopg
from typing import Optional

from ingestion.embedding import EmbeddingService
from ingestion.document_repository import DocumentRepository

logger = logging.getLogger("document_embedder")

class DocumentEmbeddingProcessor:
    """
    Processes unembedded personal document chunks and generates dense vectors.
    Reuses existing EmbeddingService architecture from the scientific corpus pipeline.
    """
    def __init__(self, conn: psycopg.Connection, embedding_service: Optional[EmbeddingService] = None):
        self.conn = conn
        self.repo = DocumentRepository(conn)
        self.embedding_service = embedding_service or EmbeddingService()
        self.meta = self.embedding_service.get_metadata()

    def embed_collection(self, collection_id: str, batch_size: int = 100, max_batches: int = 50) -> int:
        """Processes chunks specifically belonging to a collection."""
        return self._process_batches(collection_id=collection_id, batch_size=batch_size, max_batches=max_batches)
        
    def embed_document(self, document_id: str, batch_size: int = 100, max_batches: int = 50, owner_token: str = None) -> int:
        """Processes chunks specifically belonging to a single document."""
        return self._process_batches(document_id=document_id, batch_size=batch_size, max_batches=max_batches, owner_token=owner_token)
        
    def embed_pending(self, batch_size: int = 100, max_batches: int = 50) -> int:
        """Processes any pending personal document chunks."""
        return self._process_batches(batch_size=batch_size, max_batches=max_batches)

    def _process_batches(self, collection_id: Optional[str] = None, document_id: Optional[str] = None, 
                         batch_size: int = 100, max_batches: int = 10, owner_token: Optional[str] = None) -> int:
        """
        Idempotent batch processing of unembedded chunks.
        Returns total number of chunks embedded.
        """
        total_embedded = 0
        
        for _ in range(max_batches):
            with self.conn.transaction():
                chunks = self.repo.get_unembedded_chunks(
                    model_name=self.meta['embedding_model'],
                    model_version=self.meta['model_version'],
                    collection_id=collection_id,
                    document_id=document_id,
                    limit=batch_size
                )
                
                if not chunks:
                    break
                    
                # Heartbeat active processing and filter out invalid documents
                doc_ids = list(set(c[1] for c in chunks))
                with self.conn.cursor() as cur:
                    if owner_token:
                        cur.execute("""
                            UPDATE documents 
                            SET processing_started_at = CURRENT_TIMESTAMP 
                            WHERE id = ANY(%s) AND status = 'PROCESSING' AND processing_owner = %s
                            RETURNING id
                        """, (doc_ids, owner_token))
                    else:
                        cur.execute("""
                            UPDATE documents 
                            SET processing_started_at = CURRENT_TIMESTAMP 
                            WHERE id = ANY(%s) AND status = 'PROCESSING' 
                            RETURNING id
                        """, (doc_ids,))
                    valid_doc_ids = set(row[0] for row in cur.fetchall())
                
                chunks = [c for c in chunks if str(c[1]) in [str(vid) for vid in valid_doc_ids]]
                if not chunks:
                    continue
                    
                chunk_ids = [c[0] for c in chunks]
                texts = [c[2] for c in chunks]
                
                try:
                    # Model generation uses existing pipeline
                    vectors = self.embedding_service.embed_batch(texts)
                except Exception as e:
                    logger.error(f"Failed to generate embeddings: {e}")
                    raise
                    
                embeddings_data = []
                for chunk_id, vector in zip(chunk_ids, vectors):
                    embeddings_data.append((
                        chunk_id,
                        self.meta['embedding_model'],
                        self.meta['model_version'],
                        self.meta['dimensions'],
                        vector
                    ))
                    
                self.repo.insert_chunk_embeddings(embeddings_data)
                
                total_embedded += len(chunks)
                logger.info(f"Embedded batch of {len(chunks)} personal chunks.")
                
        return total_embedded
