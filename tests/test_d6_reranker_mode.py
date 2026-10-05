import pytest
from unittest.mock import patch, MagicMock
from retrieval.reranker import Reranker
from retrieval.hybrid_search import HybridResult

def test_reranker_enabled_true():
    # When cross-encoder is provided
    mock_cross_encoder = MagicMock()
    mock_cross_encoder.score_pairs.return_value = [0.9, 0.1]
    
    reranker = Reranker(mock_cross_encoder)
    
    candidates = [
        HybridResult(chunk_id="chunk2", paper_id="p1", content="test2", rrf_score=0.8),
        HybridResult(chunk_id="chunk1", paper_id="p1", content="test1", rrf_score=0.2)
    ]
    
    results = reranker.rerank("query", candidates, top_k=2)
    
    # It should have called score_pairs
    mock_cross_encoder.score_pairs.assert_called_once()
    assert results[0].chunk_id == "chunk2"
    assert results[0].rerank_score == 0.9

def test_reranker_enabled_false_uses_rrf():
    # When cross-encoder is None
    reranker = Reranker(None)
    
    candidates = [
        HybridResult(chunk_id="chunk1", paper_id="p1", content="test1", rrf_score=0.3),
        HybridResult(chunk_id="chunk2", paper_id="p1", content="test2", rrf_score=0.9),
    ]
    
    results = reranker.rerank("query", candidates, top_k=2)
    
    # It should sort by rrf_score (passed through as rerank_score)
    assert results[0].chunk_id == "chunk2"
    assert results[0].rerank_score == 0.9
    assert results[1].chunk_id == "chunk1"
    assert results[1].rerank_score == 0.3
import sys

def test_strict_lazy_import():
    import importlib
    
    # Reload the modules to start fresh
    if 'retrieval.reranker' in sys.modules:
        del sys.modules['retrieval.reranker']
    if 'retrieval.cross_encoder' in sys.modules:
        del sys.modules['retrieval.cross_encoder']
    
    # Importing reranker should not eagerly import cross_encoder
    import retrieval.reranker
    
    assert 'retrieval.cross_encoder' not in sys.modules
