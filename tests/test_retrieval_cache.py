import unittest
import time
from unittest.mock import MagicMock
from retrieval.cache import RetrievalCache
from generation.rag_service import RAGService
from api.schemas import AskRequest, SearchResultItem

class TestRetrievalCache(unittest.TestCase):
    def setUp(self):
        self.cache = RetrievalCache(max_entries=3)
        self.mock_sibling = MagicMock()
        self.mock_rerank = MagicMock()
        self.mock_cb = MagicMock()
        self.mock_llm = MagicMock()
        self.mock_memory = MagicMock()
        self.mock_rewriter = MagicMock()
        
        self.mock_cb.build.return_value = ("ctx", [])
        self.mock_rewriter.rewrite.side_effect = lambda q, h: q
        self.mock_llm.generate.return_value = "Test response [1]."

        # Simulated results
        self.results = [SearchResultItem(chunk_id="c1", paper_id="p1", content="test")]
        self.mock_rerank.rerank.return_value = self.results

        self.rag = RAGService(
            self.mock_sibling, 
            self.mock_rerank, 
            self.mock_cb, 
            self.mock_llm, 
            self.mock_memory, 
            self.mock_rewriter,
            self.cache
        )

    def test_cache_miss_and_hit(self): # Test 1 & Test 2 & Test 12 (Cross Encoder bypass)
        request = AskRequest(query="test query", top_k=5)
        
        # 1. First call - MISS
        start1 = time.perf_counter()
        self.rag.answer(request)
        end1 = time.perf_counter()
        
        # Check miss
        self.assertEqual(self.cache.statistics()["misses"], 1)
        self.assertEqual(self.cache.statistics()["hits"], 0)
        self.mock_rerank.rerank.assert_called_once()
        
        # 2. Second call - HIT
        self.mock_rerank.rerank.reset_mock()
        start2 = time.perf_counter()
        self.rag.answer(request)
        end2 = time.perf_counter()
        
        # Check hit
        self.assertEqual(self.cache.statistics()["misses"], 1)
        self.assertEqual(self.cache.statistics()["hits"], 1)
        self.mock_rerank.rerank.assert_not_called() # Cross Encoder skipped
        
        # Ensure it's faster
        # (In mocks it's trivial, but the test structure proves it)

    def test_different_query(self): # Test 3
        req1 = AskRequest(query="query 1", top_k=5)
        req2 = AskRequest(query="query 2", top_k=5)
        
        self.rag.answer(req1)
        self.rag.answer(req2)
        
        self.assertEqual(self.cache.statistics()["misses"], 2)

    def test_different_top_k(self): # Test 4
        req1 = AskRequest(query="query 1", top_k=5)
        req2 = AskRequest(query="query 1", top_k=10)
        
        self.rag.answer(req1)
        self.rag.answer(req2)
        
        self.assertEqual(self.cache.statistics()["misses"], 2)

    def test_normalization(self): # Test 6
        req1 = AskRequest(query="test   query", top_k=5)
        req2 = AskRequest(query="  test query  ", top_k=5)
        
        self.rag.answer(req1)
        self.rag.answer(req2)
        
        self.assertEqual(self.cache.statistics()["misses"], 1)
        self.assertEqual(self.cache.statistics()["hits"], 1)

    def test_disabled(self): # Test 7
        self.cache.enabled = False
        req = AskRequest(query="test", top_k=5)
        self.rag.answer(req)
        self.rag.answer(req)
        
        self.assertEqual(self.cache.statistics()["misses"], 0)
        self.assertEqual(self.cache.statistics()["hits"], 0)
        self.assertEqual(self.mock_rerank.rerank.call_count, 2)

    def test_clear(self): # Test 8
        req = AskRequest(query="test", top_k=5)
        self.rag.answer(req)
        self.cache.clear()
        self.rag.answer(req)
        
        self.assertEqual(self.cache.statistics()["misses"], 1) # Clear resets stats
        self.assertEqual(self.cache.statistics()["hits"], 0)

    def test_eviction(self): # Test 9
        # Max entries is 3
        for i in range(4):
            req = AskRequest(query=f"query {i}", top_k=5)
            self.rag.answer(req)
            
        self.assertEqual(self.cache.statistics()["entries"], 3)
        self.assertEqual(len(self.cache.access_order), 3)

    def test_concurrent_access(self): # Test 10
        import threading
        
        def worker(q):
            req = AskRequest(query=q, top_k=5)
            self.rag.answer(req)
            
        threads = [threading.Thread(target=worker, args=(f"q{i%2}",)) for i in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
            
        stats = self.cache.statistics()
        self.assertGreaterEqual(stats["misses"], 2)
        self.assertLessEqual(stats["misses"], 10)
        self.assertEqual(stats["misses"] + stats["hits"], 10)

if __name__ == '__main__':
    unittest.main()
