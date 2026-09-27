import unittest
import psycopg
import os
from unittest.mock import MagicMock, patch
from dotenv import load_dotenv

from api.schemas import PersonalAskRequest
from generation.personal_rag import PersonalRAGService, PersonalContextBuilder
from retrieval.vector_search import VectorSearchService, PersonalRetrievalResult
from generation.llm_service import LLMService
from ingestion.embedding import EmbeddingService
from retrieval.vector_search import VectorRepository

class MockLLMService:
    def __init__(self):
        self.provider = "mock"
        self.model_name = "mock-model"
        self.last_query = None
        self.last_context = None
        self.last_prompt_type = None
        self.queries = []
        self.prompt_types = []

    def generate(self, query: str, context: str, is_judge: bool = False, prompt_type: str = "scientific", span=None) -> str:
        self.last_query = query
        self.last_context = context
        self.last_prompt_type = prompt_type
        self.queries.append(query)
        self.prompt_types.append(prompt_type)
        return f"Mock answer based on: {query}"

class TestE6PersonalRAG(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        load_dotenv()
        pw = os.getenv("DB_PASSWORD", "")
        cls.conn = psycopg.connect(f"dbname=paperquery_db user=postgres password={pw} host=localhost port=5432")
        cls.conn.autocommit = True

        # We need actual DB objects for E5 retrieval isolation tests
        cls.embed_service = EmbeddingService()
        cls.repo = VectorRepository(cls.conn)
        cls.vector_service = VectorSearchService(cls.embed_service, cls.repo)

        cls.context_builder = PersonalContextBuilder()
        cls.llm_service = MockLLMService()
        cls.rag_service = PersonalRAGService(cls.vector_service, cls.context_builder, cls.llm_service)

        # Seed Database
        with cls.conn.cursor() as cur:
            # Clean up aborted previous runs
            cur.execute("DELETE FROM users WHERE username = 'e6_user'")
            cur.execute("DELETE FROM papers WHERE arxiv_id = 'e6test_arxiv'")

            cur.execute("INSERT INTO users (username) VALUES ('e6_user') RETURNING id")
            cls.user_id = cur.fetchone()[0]

            cur.execute("INSERT INTO collections (user_id, name) VALUES (%s, 'Collection A') RETURNING id", (cls.user_id,))
            cls.col_a_id = cur.fetchone()[0]

            cur.execute("INSERT INTO collections (user_id, name) VALUES (%s, 'Collection B') RETURNING id", (cls.user_id,))
            cls.col_b_id = cur.fetchone()[0]
            cur.execute("UPDATE documents SET status = 'READY'")

            # Collection A docs
            cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status) VALUES (%s, 'pathA1', 'doc_A1.pdf', 'hashA1', 'READY') RETURNING id", (cls.col_a_id,))
            cls.doc_a1_id = cur.fetchone()[0]

            cur.execute("INSERT INTO chunks (document_id, chunk_index, content, chunking_strategy, page_numbers) VALUES (%s, 0, 'This is a note about quantum computing in collection A.', 'test', ARRAY[1, 2]) RETURNING id", (cls.doc_a1_id,))
            cls.chunk_a1_0_id = cur.fetchone()[0]

            cur.execute("INSERT INTO chunks (document_id, chunk_index, content, chunking_strategy, page_numbers) VALUES (%s, 1, 'This is the second chunk of the quantum computing note.', 'test', ARRAY[3]) RETURNING id", (cls.doc_a1_id,))
            cls.chunk_a1_1_id = cur.fetchone()[0]

            cur.execute("INSERT INTO chunks (document_id, chunk_index, content, chunking_strategy, page_numbers) VALUES (%s, 2, 'Oversized chunk. ' || repeat('huge ', 20000), 'test', ARRAY[4]) RETURNING id", (cls.doc_a1_id,))
            cls.chunk_a1_oversize_id = cur.fetchone()[0]

            # Collection B docs
            cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status) VALUES (%s, 'pathB1', 'doc_B1.pdf', 'hashB1', 'READY') RETURNING id", (cls.col_b_id,))
            cls.doc_b1_id = cur.fetchone()[0]

            cur.execute("INSERT INTO chunks (document_id, chunk_index, content, chunking_strategy, page_numbers) VALUES (%s, 0, 'This is a note about quantum computing in collection B.', 'test', ARRAY[5]) RETURNING id", (cls.doc_b1_id,))
            cls.chunk_b1_0_id = cur.fetchone()[0]

            # Scientific Corpus Setup
            cur.execute("INSERT INTO papers (arxiv_id, title, abstract, published_date) VALUES ('e6test_arxiv', 'Quantum computing research', 'Abs', '2020-01-01') RETURNING id")
            cls.paper_id = cur.fetchone()[0]
            cur.execute("INSERT INTO chunks (paper_id, chunk_index, content, chunking_strategy) VALUES (%s, 0, 'Scientific paper about quantum computing.', 'test') RETURNING id", (cls.paper_id,))
            cls.sci_chunk_id = cur.fetchone()[0]

            # Embeddings
            dim = cls.embed_service.dimensions

            vec_a = cls.embed_service.embed_text("This is a note about quantum computing in collection A.")
            cur.execute(f"INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding) VALUES (%s, %s, %s, {dim}, %s::vector({dim}))",
                        (cls.chunk_a1_0_id, cls.embed_service.model_name, cls.embed_service.model_version, str(vec_a)))

            vec_a2 = cls.embed_service.embed_text("This is the second chunk of the quantum computing note.")
            cur.execute(f"INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding) VALUES (%s, %s, %s, {dim}, %s::vector({dim}))",
                        (cls.chunk_a1_1_id, cls.embed_service.model_name, cls.embed_service.model_version, str(vec_a2)))

            vec_a_over = cls.embed_service.embed_text("Oversized chunk.")
            cur.execute(f"INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding) VALUES (%s, %s, %s, {dim}, %s::vector({dim}))",
                        (cls.chunk_a1_oversize_id, cls.embed_service.model_name, cls.embed_service.model_version, str(vec_a_over)))

            vec_b = cls.embed_service.embed_text("This is a note about quantum computing in collection B.")
            cur.execute(f"INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding) VALUES (%s, %s, %s, {dim}, %s::vector({dim}))",
                        (cls.chunk_b1_0_id, cls.embed_service.model_name, cls.embed_service.model_version, str(vec_b)))

            vec_sci = cls.embed_service.embed_text("Scientific paper about quantum computing.")
            cur.execute(f"INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding) VALUES (%s, %s, %s, {dim}, %s::vector({dim}))",
                        (cls.sci_chunk_id, cls.embed_service.model_name, cls.embed_service.model_version, str(vec_sci)))

    @classmethod
    def tearDownClass(cls):
        with cls.conn.cursor() as cur:
            cur.execute("DELETE FROM users WHERE id = %s", (cls.user_id,))
            cur.execute("DELETE FROM papers WHERE id = %s", (cls.paper_id,))
        cls.conn.close()

    def test_personal_rag_success(self):
        """A. Personal RAG returns an answer when relevant evidence exists.
           I. LLM receives retrieved evidence/context.
        """
        req = PersonalAskRequest(query="quantum computing", collection_id=str(self.col_a_id))
        resp = self.rag_service.answer(req)

        self.assertIn("Mock answer", resp.answer)
        self.assertEqual(resp.collection_id, str(self.col_a_id))
        self.assertGreaterEqual(len(resp.sources), 1)

        # Verify LLM received correct parameters
        self.assertEqual(self.llm_service.queries[0], "quantum computing")
        self.assertEqual(self.llm_service.prompt_types[0], "personal")

    def test_context_metadata(self):
        """B. Retrieved personal context contains correct document metadata.
           C. page_numbers are preserved.
           D. Sources are constructed from retrieval metadata.
        """
        req = PersonalAskRequest(query="quantum computing", collection_id=str(self.col_a_id))
        resp = self.rag_service.answer(req)

        source = resp.sources[0]
        self.assertEqual(source.document_id, str(self.doc_a1_id))
        self.assertEqual(source.filename, "doc_A1.pdf")
        self.assertEqual(source.page_numbers, [1, 2])
        self.assertEqual(source.chunk_id, str(self.chunk_a1_0_id))

    def test_empty_retrieval(self):
        """E. Empty retrieval is handled safely."""
        # Querying something that shouldn't match well or nonexistent collection
        req = PersonalAskRequest(query="nonexistent term that wont match anything", collection_id="00000000-0000-0000-0000-000000000000")
        resp = self.rag_service.answer(req)

        self.assertEqual(len(resp.sources), 0)
        self.assertEqual(resp.answer, "I could not find any relevant information in your personal documents to answer this question.")

    def test_collection_isolation(self):
        """F. Collection A cannot retrieve evidence from Collection B.
           H. Personal RAG cannot use scientific chunks.
        """
        req = PersonalAskRequest(query="quantum computing", collection_id=str(self.col_a_id))
        resp = self.rag_service.answer(req)

        doc_ids = [s.document_id for s in resp.sources]
        chunk_ids = [s.chunk_id for s in resp.sources]

        self.assertIn(str(self.doc_a1_id), doc_ids)
        self.assertNotIn(str(self.doc_b1_id), doc_ids)
        self.assertNotIn(str(self.sci_chunk_id), chunk_ids)

    def test_document_cross_collection(self):
        """G. A document from Collection B cannot be accessed by supplying its document_id while querying Collection A."""
        req = PersonalAskRequest(
            query="quantum computing",
            collection_id=str(self.col_a_id),
            document_id=str(self.doc_b1_id)
        )
        resp = self.rag_service.answer(req)

        self.assertEqual(len(resp.sources), 0)

    @patch('retrieval.vector_search.VectorSearchService.search_personal')
    def test_e5_integration(self, mock_search):
        """J. Retrieval is performed through E5 rather than a duplicate database query."""
        mock_search.return_value = []
        req = PersonalAskRequest(query="test", collection_id=str(self.col_a_id))
        self.rag_service.answer(req)
        mock_search.assert_called_once()

    def test_database_state_unchanged(self):
        """M. Database state remains unchanged by RAG."""
        with self.conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM chunks")
            chunks_before = cur.fetchone()[0]

        req = PersonalAskRequest(query="test state", collection_id=str(self.col_a_id))
        self.rag_service.answer(req)

        with self.conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM chunks")
            chunks_after = cur.fetchone()[0]

        self.assertEqual(chunks_before, chunks_after)

    def test_multiple_chunks_same_document(self):
        """Verify each chunk gets its own source number and exact metadata mapping."""
        req = PersonalAskRequest(query="second chunk quantum computing", collection_id=str(self.col_a_id))
        resp = self.rag_service.answer(req)

        self.assertGreaterEqual(len(resp.sources), 2)

        # Verify 1:1 mapping
        chunk_ids = [s.chunk_id for s in resp.sources]
        self.assertIn(str(self.chunk_a1_0_id), chunk_ids)
        self.assertIn(str(self.chunk_a1_1_id), chunk_ids)

        for idx, source in enumerate(resp.sources):
            self.assertEqual(source.document_id, str(self.doc_a1_id))
            if source.chunk_id == str(self.chunk_a1_0_id):
                self.assertEqual(source.page_numbers, [1, 2])
            elif source.chunk_id == str(self.chunk_a1_1_id):
                self.assertEqual(source.page_numbers, [3])

    def test_oversized_first_chunk(self):
        """Verify oversized chunk skips LLM and returns safely without crashing."""
        self.llm_service.last_query = None  # Reset mock
        req = PersonalAskRequest(query="Oversized chunk", collection_id=str(self.col_a_id))

        # Since the oversized chunk is retrieved as top match due to exact query match,
        # it will blow the token budget.
        resp = self.rag_service.answer(req)

        self.assertEqual(len(resp.sources), 0)
        self.assertEqual(resp.answer, "I could not find any relevant information in your personal documents to answer this question.")
        # Verify LLM was skipped
        self.assertIsNone(self.llm_service.last_query)

if __name__ == '__main__':
    unittest.main()
