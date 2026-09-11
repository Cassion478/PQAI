import psycopg
from typing import List, Optional
import logging
from ingestion.models import ArxivPaper

logger = logging.getLogger("ingestion_repo")

class IngestionRepository:
    def __init__(self, conn: psycopg.Connection):
        self.conn = conn

    def arxiv_id_exists(self, arxiv_id: str) -> bool:
        with self.conn.cursor() as cur:
            cur.execute("SELECT 1 FROM papers WHERE arxiv_id = %s", (arxiv_id,))
            return cur.fetchone() is not None

    def insert_paper(self, paper: ArxivPaper) -> Optional[str]:
        """
        Inserts paper, authors, categories.
        Returns the paper_id (UUID) or None if duplicate.
        Requires to be run within an active transaction boundary.
        """
        if self.arxiv_id_exists(paper.arxiv_id):
            return None

        with self.conn.cursor() as cur:
            cur.execute("""
                INSERT INTO papers (arxiv_id, title, abstract, published_date)
                VALUES (%s, %s, %s, %s)
                RETURNING id
            """, (paper.arxiv_id, paper.title, paper.abstract, paper.published.date()))
            paper_id = cur.fetchone()[0]

            for order, author_name in enumerate(paper.authors):
                cur.execute("""
                    INSERT INTO authors (name) VALUES (%s)
                    ON CONFLICT (name) DO NOTHING
                """, (author_name,))
                
                cur.execute("SELECT id FROM authors WHERE name = %s", (author_name,))
                author_id = cur.fetchone()[0]
                
                cur.execute("""
                    INSERT INTO paper_authors (paper_id, author_id, author_order)
                    VALUES (%s, %s, %s)
                    ON CONFLICT DO NOTHING
                """, (paper_id, author_id, order))

            for idx, cat_id in enumerate(paper.categories):
                cur.execute("""
                    INSERT INTO categories (id) VALUES (%s)
                    ON CONFLICT (id) DO NOTHING
                """, (cat_id,))
                
                is_primary = (idx == 0)
                cur.execute("""
                    INSERT INTO paper_categories (paper_id, category_id, is_primary)
                    VALUES (%s, %s, %s)
                    ON CONFLICT DO NOTHING
                """, (paper_id, cat_id, is_primary))
                
            return str(paper_id)

    def insert_chunks(self, paper_id: str, chunks: List[str], chunking_strategy: str,
                      embeddings: List[List[float]], embedding_model: str, model_version: str, dimensions: int):
        if len(chunks) != len(embeddings):
            raise ValueError("Mismatched chunks and embeddings length")

        with self.conn.cursor() as cur:
            for i, (chunk_text, embedding) in enumerate(zip(chunks, embeddings)):
                cur.execute("""
                    INSERT INTO chunks (paper_id, chunk_index, content, chunking_strategy)
                    VALUES (%s, %s, %s, %s)
                    RETURNING id
                """, (paper_id, i, chunk_text, chunking_strategy))
                chunk_id = cur.fetchone()[0]
                
                cur.execute(f"""
                    INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding)
                    VALUES (%s, %s, %s, %s, %s::vector({dimensions}))
                """, (chunk_id, embedding_model, model_version, dimensions, str(embedding)))
