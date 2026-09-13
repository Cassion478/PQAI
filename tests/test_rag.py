import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import unittest
from unittest.mock import MagicMock, patch
from api.schemas import SearchResultItem, AskRequest
from generation.context_builder import ContextBuilder
from generation.llm_service import LLMService
from generation.rag_service import RAGService
from db.migrate import get_connection

class TestContextBuilder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = get_connection()
        cls.conn.autocommit = True
        
        # Insert fixture
        with cls.conn.cursor() as cur:
            cur.execute("INSERT INTO papers (arxiv_id, title, abstract) VALUES ('arxiv-rag-1', 'RAG Testing', 'Testing RAG') RETURNING id")
            cls.paper_id = cur.fetchone()[0]
            
            cur.execute("INSERT INTO chunks (paper_id, chunk_index, content, chunking_strategy) VALUES (%s, 0, 'Chunk content here.', 'test') RETURNING id", (cls.paper_id,))
            cls.chunk_id = cur.fetchone()[0]
            
    @classmethod
    def tearDownClass(cls):
        with cls.conn.cursor() as cur:
            cur.execute("DELETE FROM papers WHERE id = %s", (cls.paper_id,))
        cls.conn.close()

    def test_build_context_with_results(self):
        builder = ContextBuilder(self.conn)
        results = [
            SearchResultItem(
                chunk_id=str(self.chunk_id),
                paper_id=str(self.paper_id),
                content="Chunk content here.",
                rerank_score=0.9
            )
        ]
        
        context_text, sources = builder.build(results)
        
        self.assertIn("RAG Testing", context_text)
        self.assertIn("arxiv-rag-1", context_text)
        self.assertIn("Chunk content here.", context_text)
        
        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0].title, "RAG Testing")
        self.assertEqual(sources[0].chunk_id, str(self.chunk_id))
        self.assertEqual(sources[0].arxiv_id, "arxiv-rag-1")
        
    def test_build_context_empty(self):
        builder = ContextBuilder(self.conn)
        context_text, sources = builder.build([])
        self.assertEqual(context_text, "No context available.")
        self.assertEqual(len(sources), 0)


class TestRAGService(unittest.TestCase):
    def setUp(self):
        self.mock_sibling_hybrid = MagicMock()
        self.mock_reranker = MagicMock()
        self.mock_context_builder = MagicMock()
        self.mock_llm = MagicMock(spec=LLMService)
        self.mock_memory = MagicMock()
        self.mock_query_rewriter = MagicMock()

        self.mock_cache = MagicMock()
        self.mock_cache.get.return_value = None

        self.rag_service = RAGService(
            sibling_hybrid_service=self.mock_sibling_hybrid,
            reranker=self.mock_reranker,
            context_builder=self.mock_context_builder,
            llm_service=self.mock_llm,
            memory=self.mock_memory,
            query_rewriter=self.mock_query_rewriter,
            retrieval_cache=self.mock_cache
        )
        
    def test_answer_flow(self):
        req = AskRequest(query="What is RAG?", top_k=3)
        
        self.mock_sibling_hybrid.search.return_value = ["raw1", "raw2"]
        self.mock_reranker.rerank.return_value = ["reranked1", "reranked2"]
        self.mock_context_builder.build.return_value = (
            "Context text", 
            [
                __import__('api.schemas', fromlist=['SourceItem']).SourceItem(
                    paper_id="p1", arxiv_id="123", title="T", chunk_id="c1", chunk_index=0
                )
            ]
        )
        self.mock_llm.generate.return_value = "RAG is cool."
        
        resp = self.rag_service.answer(req)
        
        # Verify orchestration
        self.mock_sibling_hybrid.search.assert_called_once_with("What is RAG?", max(3*4, 50))
        self.mock_reranker.rerank.assert_called_once_with("What is RAG?", ["raw1", "raw2"], 3)
        self.mock_context_builder.build.assert_called_once_with(["reranked1", "reranked2"])
        self.mock_llm.generate.assert_called_once_with("What is RAG?", "Context text")
        
        self.assertEqual(resp.answer, "RAG is cool.")
        self.assertEqual(len(resp.sources), 1)

if __name__ == "__main__":
    unittest.main()
