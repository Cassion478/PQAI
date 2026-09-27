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

    
    def get_document_by_hash(self, collection_id: str, content_hash: str) -> Optional[dict]:
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT id, status, processing_started_at FROM documents WHERE collection_id = %s AND content_hash = %s",
                (collection_id, content_hash)
            )
            row = cur.fetchone()
            if row:
                return {"id": str(row[0]), "status": row[1], "processing_started_at": row[2]}
            return None

    def update_document_status(self, document_id: str, status: str, owner_token: str = None) -> int:
        with self.conn.cursor() as cur:
            if owner_token:
                if status == "PROCESSING":
                    cur.execute("UPDATE documents SET status = %s, processing_started_at = CURRENT_TIMESTAMP WHERE id = %s AND processing_owner = %s", (status, document_id, owner_token))
                else:
                    cur.execute("UPDATE documents SET status = %s, processing_started_at = NULL, processing_owner = NULL WHERE id = %s AND processing_owner = %s", (status, document_id, owner_token))
            else:
                if status == "PROCESSING":
                    cur.execute("UPDATE documents SET status = %s, processing_started_at = CURRENT_TIMESTAMP WHERE id = %s", (status, document_id))
                else:
                    cur.execute("UPDATE documents SET status = %s, processing_started_at = NULL, processing_owner = NULL WHERE id = %s", (status, document_id))
            return cur.rowcount
    def claim_stale_processing(self, document_id: str, stale_minutes: int = 10, owner_token: str = None) -> bool:
        """Attempts to atomically claim a stale processing document. Returns True if claimed."""
        with self.conn.cursor() as cur:
            if owner_token:
                cur.execute(f"""
                    UPDATE documents 
                    SET processing_started_at = CURRENT_TIMESTAMP,
                        processing_owner = %s
                    WHERE id = %s 
                      AND status = 'PROCESSING' 
                      AND processing_started_at < NOW() - INTERVAL '{stale_minutes} minutes'
                    RETURNING id
                """, (owner_token, document_id))
            else:
                cur.execute(f"""
                    UPDATE documents 
                    SET processing_started_at = CURRENT_TIMESTAMP
                    WHERE id = %s 
                      AND status = 'PROCESSING' 
                      AND processing_started_at < NOW() - INTERVAL '{stale_minutes} minutes'
                    RETURNING id
                """, (document_id,))
            return cur.fetchone() is not None


    def insert_document(self, collection_id: str, filepath: str, filename: str, content_hash: str, owner_token: str = None) -> str:
        """
        Inserts document metadata.
        Expected to be called inside a transaction boundary.
        When owner_token is provided: status=PROCESSING, processing_owner=owner_token.
        When owner_token is absent: status=FAILED (CHECK constraint requires owner for PROCESSING).
        """
        with self.conn.cursor() as cur:
            if owner_token:
                cur.execute("""
                    INSERT INTO documents (collection_id, filepath, filename, content_hash, status, processing_owner)
                    VALUES (%s, %s, %s, %s, 'PROCESSING', %s)
                    RETURNING id
                """, (collection_id, filepath, filename, content_hash, owner_token))
            else:
                cur.execute("""
                    INSERT INTO documents (collection_id, filepath, filename, content_hash, status)
                    VALUES (%s, %s, %s, %s, 'FAILED')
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

    def get_unembedded_chunks(self, model_name: str, model_version: str,
                              collection_id: Optional[str] = None,
                              document_id: Optional[str] = None,
                              limit: int = 100) -> list:
        """
        Fetches personal document chunks that do not yet have embeddings for the specified model.
        Returns a list of tuples: (chunk_id, document_id, content)
        """
        query = """
            SELECT c.id, c.document_id, c.content
            FROM chunks c
            LEFT JOIN chunk_embeddings ce
              ON c.id = ce.chunk_id
              AND ce.embedding_model = %s
              AND ce.model_version = %s
        """

        # Build dynamic WHERE clause based on filters
        where_clauses = [
            "c.document_id IS NOT NULL",
            "c.paper_id IS NULL",
            "ce.id IS NULL"
        ]
        params = [model_name, model_version]

        if document_id:
            where_clauses.append("c.document_id = %s")
            params.append(document_id)

        if collection_id:
            # Need to join with documents to filter by collection_id
            query = """
                SELECT c.id, c.document_id, c.content
                FROM chunks c
                JOIN documents d ON c.document_id = d.id
                LEFT JOIN chunk_embeddings ce
                  ON c.id = ce.chunk_id
                  AND ce.embedding_model = %s
                  AND ce.model_version = %s
            """
            where_clauses.append("d.collection_id = %s")
            params.append(collection_id)

        query += " WHERE " + " AND ".join(where_clauses)
        query += " ORDER BY c.document_id, c.chunk_index LIMIT %s"
        params.append(limit)

        with self.conn.cursor() as cur:
            cur.execute(query, params)
            return cur.fetchall()

    def insert_chunk_embeddings(self, embeddings_data: list) -> None:
        """
        Inserts batch of chunk embeddings into the database safely.
        embeddings_data: list of (chunk_id, embedding_model, model_version, dimensions, embedding)
        """
        if not embeddings_data:
            return

        with self.conn.cursor() as cur:
            # Since dimension is the same for the whole batch:
            dimensions = embeddings_data[0][3]
            query = f"""
                INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding)
                VALUES (%s, %s, %s, %s, %s::vector({dimensions}))
                ON CONFLICT (chunk_id, embedding_model, model_version) DO NOTHING
            """

            # format tuples to use string representation of the embedding array for PGVector
            formatted_data = [
                (t[0], t[1], t[2], t[3], str(t[4])) for t in embeddings_data
            ]

            cur.executemany(query, formatted_data)
