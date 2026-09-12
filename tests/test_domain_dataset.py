import unittest
import json
import os
import tempfile
from evaluation.domain_dataset import DomainDatasetLoader, DomainEvalQuery

class TestDomainDataset(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dataset_path = os.path.join(self.temp_dir.name, "test_queries.json")

    def tearDown(self):
        self.temp_dir.cleanup()

    def write_json(self, data):
        with open(self.dataset_path, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def test_load_valid_dataset(self):
        data = [
            {
                "query_id": "q1",
                "query_text": "test query",
                "relevant_chunk_ids": ["uuid-1", "uuid-2"]
            }
        ]
        self.write_json(data)
        loader = DomainDatasetLoader(self.dataset_path)
        queries = loader.load()
        self.assertEqual(len(queries), 1)
        self.assertEqual(queries[0].query_id, "q1")
        self.assertEqual(queries[0].query_text, "test query")
        self.assertEqual(queries[0].relevant_chunk_ids, ["uuid-1", "uuid-2"])

    def test_load_nonexistent_file(self):
        loader = DomainDatasetLoader("does_not_exist.json")
        with self.assertRaises(FileNotFoundError):
            loader.load()

    def test_load_empty_dataset(self):
        self.write_json([])
        loader = DomainDatasetLoader(self.dataset_path)
        with self.assertRaises(ValueError) as context:
            loader.load()
        self.assertIn("cannot be empty", str(context.exception))

    def test_load_duplicate_query_id(self):
        data = [
            {"query_id": "q1", "query_text": "a", "relevant_chunk_ids": ["uuid-1"]},
            {"query_id": "q1", "query_text": "b", "relevant_chunk_ids": ["uuid-2"]}
        ]
        self.write_json(data)
        loader = DomainDatasetLoader(self.dataset_path)
        with self.assertRaises(ValueError) as context:
            loader.load()
        self.assertIn("Duplicate query_id", str(context.exception))

    def test_load_missing_query_text(self):
        data = [
            {"query_id": "q1", "relevant_chunk_ids": ["uuid-1"]}
        ]
        self.write_json(data)
        loader = DomainDatasetLoader(self.dataset_path)
        with self.assertRaises(ValueError) as context:
            loader.load()
        self.assertIn("Missing or empty 'query_text'", str(context.exception))

    def test_load_missing_relevant_targets(self):
        data = [
            {"query_id": "q1", "query_text": "a"}
        ]
        self.write_json(data)
        loader = DomainDatasetLoader(self.dataset_path)
        with self.assertRaises(ValueError) as context:
            loader.load()
        self.assertIn("Missing or invalid 'relevant_chunk_ids'", str(context.exception))

    def test_load_duplicate_chunk_ids(self):
        data = [
            {"query_id": "q1", "query_text": "a", "relevant_chunk_ids": ["uuid-1", "uuid-1"]}
        ]
        self.write_json(data)
        loader = DomainDatasetLoader(self.dataset_path)
        with self.assertRaises(ValueError) as context:
            loader.load()
        self.assertIn("Duplicate relevant chunk_id", str(context.exception))

    def test_load_malformed_json(self):
        with open(self.dataset_path, "w", encoding="utf-8") as f:
            f.write("not json")
        loader = DomainDatasetLoader(self.dataset_path)
        with self.assertRaises(ValueError):
            loader.load()

    def test_load_null_bytes_in_file(self):
        """Regression test: PowerShell UTF-16LE append could corrupt the file with null bytes."""
        # Write a valid JSON file then manually append null bytes (simulating PowerShell corruption)
        data = [{"query_id": "q1", "query_text": "a", "relevant_chunk_ids": ["uuid-1"]}]
        with open(self.dataset_path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        with open(self.dataset_path, "ab") as f:
            f.write(b"\x00\n\x00")  # Simulate null bytes appended by UTF-16LE output
        loader = DomainDatasetLoader(self.dataset_path)
        with self.assertRaises(ValueError) as context:
            loader.load()
        self.assertIn("null bytes", str(context.exception))

if __name__ == '__main__':
    unittest.main()
