"""
Phase 9: Embedding Experiments Framework
Provides structured, reproducible benchmarking across candidate embedding models.
Safety Guarantee: Does NOT delete or overwrite existing baseline embeddings in PostgreSQL.
"""

import logging
from typing import Dict, List, Any, Optional
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from db.migrate import get_connection
from ingestion.embedding import EmbeddingService
from evaluation.domain_eval import DomainRetrievalEvaluator

logger = logging.getLogger("evaluation.embedding_experiments")

# Target candidate models for Phase 9 experiments
CANDIDATE_MODELS = [
    {
        "id": "baseline_bge_small",
        "name": "BAAI/bge-small-en-v1.5",
        "version": "v1.5",
        "dimensions": 384,
        "description": "Production Baseline (BGE Small 384d)"
    },
    {
        "id": "exp1_minilm_l6",
        "name": "sentence-transformers/all-MiniLM-L6-v2",
        "version": "v1.0",
        "dimensions": 384,
        "description": "Experiment 1: Sentence-Transformers All-MiniLM-L6-v2 (384d)"
    },
    {
        "id": "exp2_bge_base",
        "name": "BAAI/bge-base-en-v1.5",
        "version": "v1.5",
        "dimensions": 768,
        "description": "Experiment 2: BAAI BGE Base (768d)"
    }
]

class EmbeddingExperimentRunner:
    """
    Orchestrates indexing and retrieval evaluation for candidate embedding models.
    """
    def __init__(self, dataset_path: Optional[str] = None, conn=None):
        self._conn_provided = conn is not None
        self.conn = conn or get_connection()
        self.conn.autocommit = True
        self.dataset_path = dataset_path or str(Path(__file__).resolve().parent / "data" / "domain_queries.json")

    def ensure_model_embeddings(self, service: EmbeddingService):
        """
        Populates missing embeddings in PostgreSQL for the given model.
        Safe & Non-destructive: Inserts new model vectors into chunk_embeddings without altering existing rows.
        """
        meta = service.get_metadata()
        model_name = meta["embedding_model"]
        version = meta["model_version"]
        dims = meta["dimensions"]

        with self.conn.cursor() as cur:
            # Get list of chunk IDs missing embeddings for this specific model/version
            cur.execute("""
                SELECT c.id, c.content
                FROM chunks c
                LEFT JOIN chunk_embeddings ce 
                       ON c.id = ce.chunk_id 
                      AND ce.embedding_model = %s 
                      AND ce.model_version = %s
                WHERE ce.id IS NULL
            """, (model_name, version))
            missing_chunks = cur.fetchall()

            if not missing_chunks:
                logger.info(f"Embeddings for {model_name} ({version}) are fully indexed.")
                return

            logger.info(f"Generating embeddings for {len(missing_chunks)} chunks using {model_name}...")
            
            # Batch embedding generation
            batch_size = 50
            for i in range(0, len(missing_chunks), batch_size):
                batch = missing_chunks[i:i+batch_size]
                chunk_ids = [row[0] for row in batch]
                texts = [row[1] for row in batch]
                
                vectors = service.embed_batch(texts)
                
                # Check connection before inserting
                try:
                    self.conn.execute("SELECT 1")
                except Exception:
                    self.conn = get_connection()
                    self.conn.autocommit = True

                # Insert embeddings
                with self.conn.cursor() as cur:
                    for chunk_id, vec in zip(chunk_ids, vectors):
                        cur.execute("""
                            INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding)
                            VALUES (%s, %s, %s, %s, %s::vector)
                            ON CONFLICT (chunk_id, embedding_model, model_version) DO NOTHING
                        """, (chunk_id, model_name, version, dims, str(vec)))

    def run_experiment(self, candidate_config: Dict[str, Any]) -> Dict[str, Any]:
        """Runs evaluation for a single embedding model candidate."""
        service = EmbeddingService(model_name=candidate_config["name"])
        # Set explicitly if version differs
        service.model_version = candidate_config["version"]

        # 1. Ensure embeddings exist in database
        self.ensure_model_embeddings(service)

        # 2. Run domain evaluation
        evaluator = DomainRetrievalEvaluator(
            dataset_path=self.dataset_path,
            conn=self.conn,
            embedding_service=service
        )
        
        eval_results = evaluator.run_all()

        return {
            "experiment_id": candidate_config["id"],
            "model_name": candidate_config["name"],
            "model_version": candidate_config["version"],
            "dimensions": candidate_config["dimensions"],
            "description": candidate_config["description"],
            "metrics": eval_results
        }

    def run_all_experiments(self) -> List[Dict[str, Any]]:
        """Runs evaluation sequence across all candidate models."""
        results = []
        for config in CANDIDATE_MODELS:
            logger.info(f"Running experiment: {config['id']} ({config['name']})")
            res = self.run_experiment(config)
            results.append(res)
        return results

    def close(self):
        if not self._conn_provided and self.conn and not self.conn.closed:
            self.conn.close()

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    runner = EmbeddingExperimentRunner()
    all_results = runner.run_all_experiments()
    runner.close()

    print("\n================ EMBEDDING EXPERIMENTS COMPARISON ================")
    for res in all_results:
        print(f"\nModel: {res['model_name']} ({res['dimensions']}d)")
        print(f"Description: {res['description']}")
        vec_m = res["metrics"]["Vector"]
        hyb_m = res["metrics"]["M5 Sibling Hybrid + Rerank"]
        print(f"  Vector Search: Recall@5={vec_m['Recall@5']:.4f}, Recall@10={vec_m['Recall@10']:.4f}, Precision@5={vec_m['Precision@5']:.4f}, MRR={vec_m['MRR']:.4f}")
        print(f"  Hybrid+Rerank: Recall@5={hyb_m['Recall@5']:.4f}, Recall@10={hyb_m['Recall@10']:.4f}, Precision@5={hyb_m['Precision@5']:.4f}, MRR={hyb_m['MRR']:.4f}")
