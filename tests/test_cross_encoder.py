import unittest
from unittest.mock import MagicMock, patch

from retrieval.cross_encoder import CrossEncoderService

class TestCrossEncoderService(unittest.TestCase):

    @patch('retrieval.cross_encoder.CrossEncoder')
    def test_initialization(self, mock_cross_encoder):
        mock_cross_encoder.return_value = MagicMock()
        service = CrossEncoderService("fake-model")
        self.assertEqual(service.model_name, "fake-model")
        mock_cross_encoder.assert_called_once_with("fake-model", max_length=512, default_activation_function=None)
        
    @patch('retrieval.cross_encoder.CrossEncoder')
    def test_score_pairs(self, mock_cross_encoder):
        mock_model = MagicMock()
        import numpy as np
        # Return mocked scores as numpy array (which sentence-transformers does)
        mock_model.predict.return_value = np.array([5.5, -2.1, 8.9])
        mock_cross_encoder.return_value = mock_model
        
        service = CrossEncoderService("fake-model")
        query = "test query"
        candidates = ["chunk 1", "chunk 2", "chunk 3"]
        
        scores = service.score_pairs(query, candidates)
        
        # Verify inference call
        mock_model.predict.assert_called_once_with([
            ["test query", "chunk 1"],
            ["test query", "chunk 2"],
            ["test query", "chunk 3"],
        ])
        
        self.assertEqual(scores, [5.5, -2.1, 8.9])
        
    @patch('retrieval.cross_encoder.CrossEncoder')
    def test_empty_candidates(self, mock_ce):
        service = CrossEncoderService("fake-model")
        service.model = MagicMock()
        scores = service.score_pairs("query", [])
        self.assertEqual(scores, [])
        service.model.predict.assert_not_called()
