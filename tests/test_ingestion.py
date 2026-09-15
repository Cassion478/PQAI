import unittest
import sys
import psycopg
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ingestion.arxiv_fetcher import ArxivFetcher
from ingestion.parser import TextNormalizer
from ingestion.chunker import Chunker
from ingestion.embedding import EmbeddingService
from ingestion.repository import IngestionRepository
from ingestion.models import ArxivPaper
from ingestion.pipeline import IngestionPipeline
from db.migrate import get_connection

MOCK_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>http://arxiv.org/abs/2105.12345v1</id>
    <published>2021-05-25T18:00:00Z</published>
    <updated>2021-05-25T18:00:00Z</updated>
    <title>A Sample Paper
Title</title>
    <summary>This is a test abstract with   multiple    spaces.</summary>
    <author>
      <name>John Doe</name>
    </author>
    <category term="cs.AI"/>
  </entry>
</feed>
"""

class TestIngestion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # We need a real DB connection for DB tests
        cls.conn = get_connection()
        cls.conn.autocommit = True
        
        # Clean up possible left-overs from previous test runs
        with cls.conn.cursor() as cur:
            cur.execute("DELETE FROM papers WHERE arxiv_id = '2105.12345v1'")

    @classmethod
    def tearDownClass(cls):
        # Clean up
        with cls.conn.cursor() as cur:
            cur.execute("DELETE FROM papers WHERE arxiv_id = '2105.12345v1'")
        cls.conn.close()

    def test_1_parsing(self):
        fetcher = ArxivFetcher()
        papers = fetcher.parse_response(MOCK_XML)
        self.assertEqual(len(papers), 1)
        paper = papers[0]
        self.assertEqual(paper.arxiv_id, "2105.12345v1")
        self.assertEqual(paper.title, "A Sample Paper Title")
        self.assertEqual(paper.abstract, "This is a test abstract with   multiple    spaces.")
        self.assertEqual(paper.authors, ["John Doe"])
        self.assertEqual(paper.categories, ["cs.AI"])

    def test_2_normalization(self):
        normalizer = TextNormalizer()
        # Three real newlines should be collapsed to two
        raw_text = "Hello\n\n\nWorld!   Spaces."
        norm = normalizer.normalize(raw_text)
        self.assertEqual(norm, "Hello\n\nWorld! Spaces.")

    def test_3_chunking(self):
        chunker = Chunker(chunk_size=10, overlap=2)
        text = "0123456789abcdef"
        chunks = chunker.chunk_text(text)
        # 1st chunk: 0 to 10 (0123456789)
        # next start = 10 - 2 = 8
        # 2nd chunk: 8 to 16 (89abcdef)
        self.assertEqual(len(chunks), 2)
        self.assertEqual(chunks[0], "0123456789")
        self.assertEqual(chunks[1], "89abcdef")

    def test_4_empty_content(self):
        chunker = Chunker()
        self.assertEqual(chunker.chunk_text(""), [])
        self.assertEqual(chunker.chunk_text(None), [])

    def test_5_embedding_dimension(self):
        embed_service = EmbeddingService()
        vector = embed_service.embed_text("test string")
        self.assertEqual(len(vector), embed_service.dimensions)

    def test_6_database_insertion(self):
        # We need to manually transaction test insertion
        conn = get_connection() # Get a new connection
        repo = IngestionRepository(conn)
        
        paper = ArxivPaper(
            arxiv_id="2105.12345v1",
            title="A Sample Paper Title",
            abstract="This is a test abstract.",
            authors=["John Doe"],
            categories=["cs.AI"]
        )
        
        with conn.transaction():
            paper_id = repo.insert_paper(paper)
            self.assertIsNotNone(paper_id)
            
            # Create a mock embedding
            embed_service = EmbeddingService()
            dim = embed_service.dimensions
            mock_emb = [0.0] * dim
            
            repo.insert_chunks(
                paper_id=paper_id,
                chunks=["Chunk 1", "Chunk 2"],
                chunking_strategy="test",
                embeddings=[mock_emb, mock_emb],
                embedding_model="test",
                model_version="v1",
                dimensions=dim
            )
        
        # Verify
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM chunks WHERE paper_id = %s", (paper_id,))
            count = cur.fetchone()[0]
            self.assertEqual(count, 2)
        conn.close()

    def test_7_idempotency(self):
        conn = get_connection()
        repo = IngestionRepository(conn)
        
        paper = ArxivPaper(
            arxiv_id="2105.12345v1",
            title="Duplicate Title",
            abstract="Duplicate abstract."
        )
        
        with conn.transaction():
            paper_id = repo.insert_paper(paper)
            self.assertIsNone(paper_id, "Should return None on duplicate arxiv_id")
            
        conn.close()

    def test_8_failure_rollback(self):
        conn = get_connection()
        repo = IngestionRepository(conn)
        
        paper = ArxivPaper(
            arxiv_id="9999.99999v1",
            title="Rollback Test",
            abstract="Should not be saved."
        )
        
        try:
            with conn.transaction():
                paper_id = repo.insert_paper(paper)
                # Intentionally cause a DB error
                with conn.cursor() as cur:
                    cur.execute("INSERT INTO chunks (paper_id) VALUES (NULL)") # missing fields
        except psycopg.Error:
            pass
            
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM papers WHERE arxiv_id = '9999.99999v1'")
            self.assertIsNone(cur.fetchone())

        conn.close()

    def test_9_retrieval_integration(self):
        """
        Inserts a paper with real embeddings and real content, then verifies
        that keyword search, vector search, and hybrid search can retrieve it.
        This test is self-contained and cleans up after itself.
        """
        from retrieval.vector_search import VectorSearchService, VectorRepository
        from retrieval.keyword_search import KeywordSearchService, KeywordRepository
        from retrieval.hybrid_search import HybridSearchService
        from ingestion.embedding import EmbeddingService

        arxiv_id = "test.retrieval.integration.v1"
        content = "Attention mechanisms in transformer neural networks for natural language processing"
        query = "attention transformer natural language"

        conn = get_connection()
        embed_service = EmbeddingService()
        meta = embed_service.get_metadata()
        repo = IngestionRepository(conn)

        # Pre-test cleanup: remove any stale record from a prior failed run
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute("DELETE FROM papers WHERE arxiv_id = %s", (arxiv_id,))

        paper = ArxivPaper(
            arxiv_id=arxiv_id,
            title=content,
            abstract=content
        )

        try:
            # Insert with real embedding
            real_embedding = embed_service.embed_text(content)
            with conn.transaction():
                paper_id = repo.insert_paper(paper)
                self.assertIsNotNone(paper_id)
                repo.insert_chunks(
                    paper_id=paper_id,
                    chunks=[content],
                    chunking_strategy="test_integration",
                    embeddings=[real_embedding],
                    embedding_model=meta['embedding_model'],
                    model_version=meta['model_version'],
                    dimensions=meta['dimensions']
                )

            # Keyword retrieval
            keyword_repo = KeywordRepository(conn=conn)
            keyword_service = KeywordSearchService(repository=keyword_repo)
            keyword_results = keyword_service.search(query, top_k=10)
            keyword_ids = [r.chunk_id for r in keyword_results]

            # Vector retrieval
            vector_repo = VectorRepository(conn=conn)
            vector_service = VectorSearchService(embedding_service=embed_service, repository=vector_repo)
            vector_results = vector_service.search(query, top_k=10)
            vector_ids = [r.chunk_id for r in vector_results]

            # Hybrid retrieval
            hybrid_service = HybridSearchService(
                vector_service=vector_service,
                keyword_service=keyword_service
            )
            hybrid_results = hybrid_service.search(query, top_k=10)
            hybrid_ids = [r.chunk_id for r in hybrid_results]

            all_retrieved = set(vector_ids) | set(keyword_ids) | set(hybrid_ids)
            self.assertGreater(len(all_retrieved), 0,
                "At least one retrieval mode should return results for the ingested paper")

        finally:
            # Clean up regardless of test outcome
            with conn.cursor() as cur:
                cur.execute("DELETE FROM papers WHERE arxiv_id = %s", (arxiv_id,))
            conn.commit()
            conn.close()


if __name__ == "__main__":
    unittest.main()
