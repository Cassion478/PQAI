from dataclasses import dataclass
from typing import List, Optional
import psycopg

from db.migrate import get_connection

@dataclass
class KeywordResult:
    """Predictable structured result for full-text keyword retrieval."""
    chunk_id: str
    paper_id: str
    content: str
    fts_rank: float
    
class KeywordRepository:
    """Data access layer for full-text search, separated from business logic."""
    def __init__(self, conn=None):
        self._conn_provided = conn is not None
        self.conn = conn or get_connection()
        
    def close(self):
        if not self._conn_provided and self.conn and not self.conn.closed:
            self.conn.close()

    def search(self, query: str, top_k: int) -> List[KeywordResult]:
        """
        Executes a native PostgreSQL Full-Text Search using websearch_to_tsquery
        and ts_rank_cd for Cover Density ranking.
        """
        if not isinstance(top_k, int) or top_k <= 0 or top_k > 1000:
            raise ValueError(f"Invalid top_k: {top_k}. Must be between 1 and 1000.")
            
        results = []
        with self.conn.cursor() as cur:
            # We use websearch_to_tsquery for natural parsing (handles "quotes", OR, -negation)
            # We use ts_rank_cd for ranking which considers proximity of words (Cover Density)
            # The query searches the generated content_tsvector column.
            cur.execute("""
                WITH search_query AS (
                    SELECT websearch_to_tsquery('english'::regconfig, %s) AS q
                )
                SELECT c.id, c.paper_id, c.content, 
                       ts_rank_cd(c.content_tsvector, sq.q) as rank
                FROM chunks c, search_query sq
                WHERE c.content_tsvector @@ sq.q
                ORDER BY rank DESC
                LIMIT %s
            """, (query, top_k))
            
            for row in cur.fetchall():
                results.append(KeywordResult(
                    chunk_id=str(row[0]),
                    paper_id=str(row[1]),
                    content=str(row[2]),
                    fts_rank=float(row[3])
                ))
                
        return results

class KeywordSearchService:
    """Orchestrates natural language queries into ranked keyword retrieval results."""
    def __init__(self, repository: Optional[KeywordRepository] = None):
        self.repository = repository or KeywordRepository()

    def search(self, query: str, top_k: int = 10) -> List[KeywordResult]:
        """
        Accepts a user keyword string and returns the highest ranking chunks.
        """
        if not query or not query.strip():
            raise ValueError("Search query cannot be empty.")
            
        return self.repository.search(query=query, top_k=top_k)
