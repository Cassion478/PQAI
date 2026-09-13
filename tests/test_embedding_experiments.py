import unittest
import sys
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evaluation.embedding_experiments import CANDIDATE_MODELS, EmbeddingExperimentRunner
from ingestion.embedding import EmbeddingService

class TestEmbeddingExperiments(unittest.TestCase):
    def test_candidate_models_config(self):
        self.assertGreaterEqual(len(CANDIDATE_MODELS), 2)
        baseline = CANDIDATE_MODELS[0]
        self.assertEqual(baseline["id"], "baseline_bge_small")
        self.assertEqual(baseline["name"], "BAAI/bge-small-en-v1.5")
        self.assertEqual(baseline["dimensions"], 384)

        for cfg in CANDIDATE_MODELS:
            self.assertIn("id", cfg)
            self.assertIn("name", cfg)
            self.assertIn("version", cfg)
            self.assertIn("dimensions", cfg)
            self.assertGreater(cfg["dimensions"], 0)

    def test_runner_initialization(self):
        runner = EmbeddingExperimentRunner()
        self.assertIsNotNone(runner.conn)
        self.assertTrue(Path(runner.dataset_path).exists())
        runner.close()

    def test_non_destructive_embedding_check(self):
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_conn.cursor.return_value.__enter__.return_value = mock_cursor
        mock_cursor.fetchall.return_value = [] # No missing chunks

        runner = EmbeddingExperimentRunner(conn=mock_conn)
        mock_service = MagicMock()
        mock_service.get_metadata.return_value = {
            "embedding_model": "BAAI/bge-small-en-v1.5",
            "model_version": "v1.5",
            "dimensions": 384
        }

        runner.ensure_model_embeddings(mock_service)
        mock_cursor.execute.assert_called()
        # Verify SELECT was executed and NO INSERT occurred since fetchall returned empty
        args = mock_cursor.execute.call_args[0][0]
        self.assertIn("SELECT", args)
        self.assertNotIn("INSERT", args)

if __name__ == "__main__":
    unittest.main()
