from typing import Dict, List, Any
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import psycopg

from db.migrate import get_connection
from ingestion.embedding import EmbeddingService
from retrieval.vector_search import VectorSearchService
from retrieval.keyword_search import KeywordSearchService
from retrieval.hybrid_search import HybridSearchService
from retrieval.reranker import Reranker
from retrieval.cross_encoder import CrossEncoderService
from evaluation.dataset import SYNTHETIC_CORPUS, EVAL_QUERIES, EvalDocument, EvalQuery
from evaluation.metrics import recall_at_k, precision_at_k, reciprocal_rank, mean_reciprocal_rank

class RetrievalEvaluator:
    """
    Runs deterministic evaluation of Vector, Keyword, and Hybrid retrieval strategies
    against a defined ground-truth dataset.
    """
    def __init__(self, conn=None):
        self._conn_provided = conn is not None
        self.conn = conn or get_connection()
        self.conn.autocommit = True
        
        self.embedding_service = EmbeddingService()
        self.vector_repo = __import__('retrieval.vector_search', fromlist=['VectorRepository']).VectorRepository(conn=self.conn)
        self.vector_service = VectorSearchService(embedding_service=self.embedding_service, repository=self.vector_repo)
        
        self.keyword_repo = __import__('retrieval.keyword_search', fromlist=['KeywordRepository']).KeywordRepository(conn=self.conn)
        self.keyword_service = KeywordSearchService(repository=self.keyword_repo)
        
        self.hybrid_service = HybridSearchService(
            vector_service=self.vector_service, 
            keyword_service=self.keyword_service
        )
        self.cross_encoder = CrossEncoderService()
        self.reranker = Reranker(self.cross_encoder)
        
        self.paper_id = None
        # Maps doc_id (e.g. "doc-semantic") -> actual Postgres chunk_id UUID
        self.doc_to_chunk: Dict[str, str] = {}
        # Maps chunk_id UUID -> doc_id
        self.chunk_to_doc: Dict[str, str] = {}

    def close(self):
        if not self._conn_provided and self.conn and not self.conn.closed:
            self.conn.close()

    def load_dataset(self):
        """Loads the synthetic corpus into the DB and captures the generated chunk IDs."""
        meta = self.embedding_service.get_metadata()
        model = meta['embedding_model']
        version = meta['model_version']
        dim = meta['dimensions']

        with self.conn.cursor() as cur:
            # Create a dedicated paper to house our eval chunks
            cur.execute("INSERT INTO papers (arxiv_id, title, abstract) VALUES ('eval-paper-1', 'Eval', 'Eval Dataset') RETURNING id")
            self.paper_id = cur.fetchone()[0]
            
            # Insert chunks
            texts = [doc.content for doc in SYNTHETIC_CORPUS]
            doc_ids = [doc.doc_id for doc in SYNTHETIC_CORPUS]
            
            # Get embeddings in batch
            vectors = self.embedding_service.embed_batch(texts)
            
            for i, (doc_id, text, vec) in enumerate(zip(doc_ids, texts, vectors)):
                cur.execute(
                    "INSERT INTO chunks (paper_id, chunk_index, chunking_strategy, content) VALUES (%s, %s, %s, %s) RETURNING id",
                    (self.paper_id, i, 'eval', text)
                )
                chunk_id = cur.fetchone()[0]
                
                self.doc_to_chunk[doc_id] = str(chunk_id)
                self.chunk_to_doc[str(chunk_id)] = doc_id
                
                cur.execute("""
                    INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding)
                    VALUES (%s, %s, %s, %s, %s)
                """, (chunk_id, model, version, dim, str(vec)))

    def cleanup_dataset(self):
        """Removes the evaluation dataset from the DB."""
        if self.paper_id:
            with self.conn.cursor() as cur:
                cur.execute("DELETE FROM papers WHERE id = %s", (self.paper_id,))
            self.doc_to_chunk.clear()
            self.chunk_to_doc.clear()
            self.paper_id = None

    def evaluate_strategy(self, strategy_name: str, queries: List[EvalQuery], top_k: int = 10) -> Dict[str, float]:
        """Runs the specified strategy and computes aggregate metrics."""
        recalls_5 = []
        recalls_10 = []
        precisions_5 = []
        precisions_10 = []
        rrs = []

        for q in queries:
            if strategy_name == "vector":
                results = self.vector_service.search(q.query_text, top_k=top_k)
            elif strategy_name == "keyword":
                results = self.keyword_service.search(q.query_text, top_k=top_k)
            elif strategy_name == "hybrid":
                results = self.hybrid_service.search(q.query_text, top_k=top_k)
            elif strategy_name == "hybrid+rerank":
                hybrid_results = self.hybrid_service.search(q.query_text, top_k=top_k * 2) # Fetch more for reranking
                results = self.reranker.rerank(q.query_text, hybrid_results, top_k=top_k)
            else:
                raise ValueError(f"Unknown strategy: {strategy_name}")
                
            # Convert retrieved chunk UUIDs back to doc_ids to compare with ground truth
            retrieved_doc_ids = [
                self.chunk_to_doc[r.chunk_id] 
                for r in results 
                if r.chunk_id in self.chunk_to_doc # Ignore existing DB data not from eval set
            ]
            
            recalls_5.append(recall_at_k(retrieved_doc_ids, q.relevant_doc_ids, 5))
            recalls_10.append(recall_at_k(retrieved_doc_ids, q.relevant_doc_ids, 10))
            precisions_5.append(precision_at_k(retrieved_doc_ids, q.relevant_doc_ids, 5))
            precisions_10.append(precision_at_k(retrieved_doc_ids, q.relevant_doc_ids, 10))
            rrs.append(reciprocal_rank(retrieved_doc_ids, q.relevant_doc_ids))
            
        return {
            "Recall@5": sum(recalls_5) / len(recalls_5),
            "Recall@10": sum(recalls_10) / len(recalls_10),
            "Precision@5": sum(precisions_5) / len(precisions_5),
            "Precision@10": sum(precisions_10) / len(precisions_10),
            "MRR": mean_reciprocal_rank(rrs)
        }

    def run_all(self) -> Dict[str, Dict[str, float]]:
        """Executes full evaluation sequence safely."""
        try:
            # Important: Warm up the embedding model
            self.embedding_service.embed_text("warmup")
            self.load_dataset()
            
            results = {
                "Vector": self.evaluate_strategy("vector", EVAL_QUERIES, top_k=10),
                "Keyword": self.evaluate_strategy("keyword", EVAL_QUERIES, top_k=10),
                "Hybrid": self.evaluate_strategy("hybrid", EVAL_QUERIES, top_k=10),
                "Hybrid+Rerank": self.evaluate_strategy("hybrid+rerank", EVAL_QUERIES, top_k=10)
            }
            return results
        finally:
            self.cleanup_dataset()

if __name__ == "__main__":
    evaluator = RetrievalEvaluator()
    results = evaluator.run_all()
    evaluator.close()
    
    print("--- SYNTHETIC RETRIEVAL EVALUATION ---")
    for strategy, metrics in results.items():
        print(f"\\n{strategy}:")
        for metric, val in metrics.items():
            print(f"  {metric}: {val:.4f}")
