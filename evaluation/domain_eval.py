from typing import Dict, List, Any, Optional
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from db.migrate import get_connection
from ingestion.embedding import EmbeddingService
from retrieval.vector_search import VectorSearchService
from retrieval.keyword_search import KeywordSearchService
from retrieval.hybrid_search import HybridSearchService
from retrieval.sibling_expansion import SiblingExpansionHybridSearchService
from retrieval.reranker import Reranker
from retrieval.cross_encoder import CrossEncoderService
from evaluation.domain_dataset import DomainDatasetLoader, DomainEvalQuery, validate_against_db
from evaluation.metrics import recall_at_k, precision_at_k, reciprocal_rank, mean_reciprocal_rank

class DomainRetrievalEvaluator:
    """
    Runs deterministic evaluation of Vector, Keyword, and Hybrid retrieval strategies
    against a defined domain-specific ground-truth dataset.
    """
    def __init__(self, dataset_path: str, conn=None, embedding_service: Optional[EmbeddingService] = None):
        self._conn_provided = conn is not None
        self.conn = conn or get_connection()
        self.conn.autocommit = True
        
        # Load dataset
        loader = DomainDatasetLoader(dataset_path)
        self.queries = loader.load()
        
        # Validate dataset against DB
        validate_against_db(self.queries, self.conn)
        
        self.embedding_service = embedding_service or EmbeddingService()
        self.vector_repo = __import__('retrieval.vector_search', fromlist=['VectorRepository']).VectorRepository(conn=self.conn)
        self.vector_service = VectorSearchService(embedding_service=self.embedding_service, repository=self.vector_repo)
        
        self.keyword_repo = __import__('retrieval.keyword_search', fromlist=['KeywordRepository']).KeywordRepository(conn=self.conn)
        self.keyword_service = KeywordSearchService(repository=self.keyword_repo)
        
        self.hybrid_service = HybridSearchService(
            vector_service=self.vector_service, 
            keyword_service=self.keyword_service
        )
        # M5: Sibling expansion wraps the base hybrid service to include all chunks
        # from each retrieved paper, improving first-stage candidate recall.
        self.sibling_hybrid_service = SiblingExpansionHybridSearchService(
            conn=self.conn,
            vector_service=self.vector_service,
            keyword_service=self.keyword_service,
        )
        self.cross_encoder = CrossEncoderService()
        self.reranker = Reranker(self.cross_encoder)

    def close(self):
        if not self._conn_provided and self.conn and not self.conn.closed:
            self.conn.close()

    def evaluate_strategy(self, strategy_name: str, queries: List[DomainEvalQuery], top_k: int = 10) -> Dict[str, float]:
        """Runs the specified strategy and computes aggregate metrics."""
        recalls_5 = []
        recalls_10 = []
        precisions_5 = []
        precisions_10 = []
        rrs = []

        for q in queries:
            try:
                self.conn.execute("SELECT 1")
            except Exception:
                import logging
                logging.warning("Reconnecting to database...")
                self.conn = __import__('db.migrate', fromlist=['get_connection']).get_connection()
                self.conn.autocommit = True
                self.vector_repo.conn = self.conn
                self.keyword_repo.conn = self.conn
                self.sibling_hybrid_service.conn = self.conn

            if strategy_name == "vector":
                results = self.vector_service.search(q.query_text, top_k=top_k)
            elif strategy_name == "keyword":
                results = self.keyword_service.search(q.query_text, top_k=top_k)
            elif strategy_name == "hybrid":
                results = self.hybrid_service.search(q.query_text, top_k=top_k)
            elif strategy_name == "hybrid+rerank":
                hybrid_results = self.hybrid_service.search(q.query_text, top_k=top_k * 2) # Fetch more for reranking
                results = self.reranker.rerank(q.query_text, hybrid_results, top_k=top_k)
            elif strategy_name == "hybrid+sibling":
                results = self.sibling_hybrid_service.search(q.query_text, top_k=top_k)
            elif strategy_name == "hybrid+sibling+rerank":
                # M5: Fetch deeper candidates via sibling expansion, then let the Cross-Encoder score them
                hybrid_results = self.sibling_hybrid_service.search(q.query_text, top_k=max(top_k * 4, 50))
                results = self.reranker.rerank(q.query_text, hybrid_results, top_k=top_k)
            else:
                raise ValueError(f"Unknown strategy: {strategy_name}")
                
            # For domain eval, we compare the actual retrieved Postgres chunk_id strings
            retrieved_chunk_ids = [str(r.chunk_id) for r in results]
            relevant_chunk_ids = [str(cid) for cid in q.relevant_chunk_ids]
            
            recalls_5.append(recall_at_k(retrieved_chunk_ids, relevant_chunk_ids, 5))
            recalls_10.append(recall_at_k(retrieved_chunk_ids, relevant_chunk_ids, 10))
            precisions_5.append(precision_at_k(retrieved_chunk_ids, relevant_chunk_ids, 5))
            precisions_10.append(precision_at_k(retrieved_chunk_ids, relevant_chunk_ids, 10))
            rrs.append(reciprocal_rank(retrieved_chunk_ids, relevant_chunk_ids))
            
        return {
            "Recall@5": sum(recalls_5) / len(recalls_5),
            "Recall@10": sum(recalls_10) / len(recalls_10),
            "Precision@5": sum(precisions_5) / len(precisions_5),
            "Precision@10": sum(precisions_10) / len(precisions_10),
            "MRR": mean_reciprocal_rank(rrs)
        }

    def run_all(self) -> Dict[str, Dict[str, float]]:
        """Executes full evaluation sequence safely."""
        # Important: Warm up the embedding model
        self.embedding_service.embed_text("warmup")
        
        results = {
            "Vector": self.evaluate_strategy("vector", self.queries, top_k=10),
            "Keyword": self.evaluate_strategy("keyword", self.queries, top_k=10),
            "Hybrid Baseline": self.evaluate_strategy("hybrid", self.queries, top_k=10),
            "Hybrid+Rerank Baseline": self.evaluate_strategy("hybrid+rerank", self.queries, top_k=10),
            "M5 Sibling Hybrid": self.evaluate_strategy("hybrid+sibling", self.queries, top_k=10),
            "M5 Sibling Hybrid + Rerank": self.evaluate_strategy("hybrid+sibling+rerank", self.queries, top_k=10)
        }
        return results

if __name__ == "__main__":
    dataset_path = str(Path(__file__).resolve().parent / "data" / "domain_queries.json")
    evaluator = DomainRetrievalEvaluator(dataset_path)
    results = evaluator.run_all()
    evaluator.close()
    
    print("--- DOMAIN RETRIEVAL EVALUATION ---")
    for strategy, metrics in results.items():
        print(f"\n{strategy}:")
        for metric, val in metrics.items():
            print(f"  {metric}: {val:.4f}")
