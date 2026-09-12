from dataclasses import dataclass
from typing import List, Optional
import psycopg

from ingestion.embedding import EmbeddingService
from db.migrate import get_connection

@dataclass
class RetrievalResult:
    """Predictable structured result for vector retrieval."""
    chunk_id: str
    paper_id: str
    content: str
    distance: float
    similarity: float
    embedding_model: str
    model_version: str

class VectorRepository:
    """Data access layer for vector embeddings, separated from model logic."""
    def __init__(self, conn=None):
        self._conn_provided = conn is not None
        self.conn = conn or get_connection()
        
    def close(self):
        if not self._conn_provided and self.conn and not self.conn.closed:
            self.conn.close()

    def search(self, query_vector: List[float], top_k: int, model: str, version: str, dim: int) -> List[RetrievalResult]:
        """
        Executes a vector similarity search in PostgreSQL using the <-> cosine distance operator.
        Requires explicit dimension metadata to construct safe, index-compatible SQL.
        """
        # CRITICAL SECURITY VALIDATION: Prevent SQL injection on the dimension modifier.
        # pgvector requires the dimension to be statically present in the query cast.
        if not isinstance(dim, int) or dim <= 0 or dim > 10000:
            raise ValueError(f"Invalid dimension metadata: {dim}")
            
        if not isinstance(top_k, int) or top_k <= 0 or top_k > 1000:
            raise ValueError(f"Invalid top_k: {top_k}. Must be between 1 and 1000.")

        query_str = str(query_vector)
        results = []

        with self.conn.cursor() as cur:
            # The query explicitly filters by model/version and casts the embeddings
            # to match the exact definition of the HNSW expression index.
            cur.execute(f"""
                SELECT ce.chunk_id, c.paper_id, c.content, 
                       (ce.embedding::vector({dim}) <=> %s::vector) as distance,
                       ce.embedding_model, ce.model_version
                FROM chunk_embeddings ce
                JOIN chunks c ON ce.chunk_id = c.id
                WHERE ce.embedding_model = %s 
                  AND ce.model_version = %s 
                  AND ce.dimensions = %s
                ORDER BY ce.embedding::vector({dim}) <=> %s::vector
                LIMIT %s
            """, (query_str, model, version, dim, query_str, top_k))
            
            for row in cur.fetchall():
                distance = float(row[3])
                # pgvector <=> operator returns cosine distance. 
                # Cosine similarity is mathematically 1 - cosine_distance.
                similarity = 1.0 - distance
                
                results.append(RetrievalResult(
                    chunk_id=str(row[0]),
                    paper_id=str(row[1]),
                    content=str(row[2]),
                    distance=distance,
                    similarity=similarity,
                    embedding_model=str(row[4]),
                    model_version=str(row[5])
                ))
                
        return results

class VectorSearchService:
    """Orchestrates natural language queries into ranked retrieval results."""
    def __init__(self, embedding_service: Optional[EmbeddingService] = None, repository: Optional[VectorRepository] = None):
        self.embedding_service = embedding_service or EmbeddingService()
        self.repository = repository or VectorRepository()

    def search(self, query: str, top_k: int = 10) -> List[RetrievalResult]:
        """
        Accepts a natural language query and returns the closest semantic chunks.
        """
        if not query or not query.strip():
            raise ValueError("Search query cannot be empty.")
            
        # 1. Generate Query Embedding
        query_vector = self.embedding_service.embed_text(query)
        
        # 2. Get authoritative metadata for filtering and SQL safety
        meta = self.embedding_service.get_metadata()
        
        # 3. Retrieve results from database
        return self.repository.search(
            query_vector=query_vector,
            top_k=top_k,
            model=meta['embedding_model'],
            version=meta['model_version'],
            dim=meta['dimensions']
        )
