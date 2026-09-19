import psycopg
from typing import Optional
import logging

logger = logging.getLogger("document_repository")

class DocumentRepository:
    """Handles metadata persistence for Personal Document Intelligence."""
    def __init__(self, conn: psycopg.Connection):
        self.conn = conn

    def collection_exists(self, collection_id: str) -> bool:
        """Verifies the collection exists. Does NOT authorize user."""
        with self.conn.cursor() as cur:
            cur.execute("SELECT 1 FROM collections WHERE id = %s", (collection_id,))
            return cur.fetchone() is not None

    def is_duplicate(self, collection_id: str, content_hash: str) -> bool:
        """Checks if exact content exists within the SAME collection."""
        with self.conn.cursor() as cur:
            cur.execute("SELECT 1 FROM documents WHERE collection_id = %s AND content_hash = %s", (collection_id, content_hash))
            return cur.fetchone() is not None

    def insert_document(self, collection_id: str, filepath: str, filename: str, content_hash: str) -> str:
        """
        Inserts document metadata.
        Expected to be called inside a transaction boundary.
        """
        with self.conn.cursor() as cur:
            cur.execute("""
                INSERT INTO documents (collection_id, filepath, filename, content_hash)
                VALUES (%s, %s, %s, %s)
                RETURNING id
            """, (collection_id, filepath, filename, content_hash))
            return str(cur.fetchone()[0])

    def insert_chunks(self, chunks: list, strategy_name: str) -> None:
        """
        Inserts generated document chunks.
        Expected to be called inside a transaction boundary.
        """
        if not chunks:
            return

        with self.conn.cursor() as cur:
            # We use executemany for efficiency
            cur.executemany("""
                INSERT INTO chunks (document_id, paper_id, chunk_index, content, chunking_strategy, page_numbers)
                VALUES (%s, NULL, %s, %s, %s, %s)
            """, [(c.document_id, c.chunk_index, c.text, strategy_name, c.page_numbers) for c in chunks])
