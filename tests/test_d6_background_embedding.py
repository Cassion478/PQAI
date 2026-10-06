import pytest
from unittest.mock import MagicMock, patch
from ingestion.background_processing import process_document_background
from ingestion.document_embedder import DocumentEmbeddingProcessor

def test_process_document_background_reuses_embedding_service():
    """
    Ensures that the background processing path reuses the injected embedding service
    and passes it down to DocumentEmbeddingProcessor.
    """
    mock_pool = MagicMock()
    mock_conn = MagicMock()
    mock_pool.connection.return_value.__enter__.return_value = mock_conn

    # We want to mock DocumentEmbeddingProcessor to verify what it receives
    with patch('ingestion.background_processing.PDFParser') as MockParser, \
         patch('ingestion.background_processing.DocumentChunker') as MockChunker, \
         patch('ingestion.background_processing.DocumentRepository') as MockRepo, \
         patch('ingestion.background_processing.DocumentEmbeddingProcessor') as MockEmbedder, \
         patch('ingestion.background_processing.cleanup_temp_files'):

        # Setup mocks
        MockParser.return_value.parse.return_value = ("fake_hash", [])
        MockChunker.return_value.chunk_document.return_value = []
        MockChunker.return_value.strategy_name = "test_strat"
        mock_embedder_instance = MagicMock()
        mock_embedder_instance.meta = {"embedding_model": "test", "model_version": "v1"}
        MockEmbedder.return_value = mock_embedder_instance
        
        # We need repo to return False for get_unembedded_chunks to finish successfully
        mock_repo_instance = MagicMock()
        mock_repo_instance.get_unembedded_chunks.return_value = []
        MockRepo.return_value = mock_repo_instance

        mock_embedding_service = MagicMock()

        process_document_background(
            document_id="doc_123",
            temp_path="/tmp/fake.pdf",
            tmp_dir="/tmp/fake_dir",
            owner_token="token_123",
            pool=mock_pool,
            embedding_service=mock_embedding_service
        )

        # Verify DocumentEmbeddingProcessor was called with the injected service
        MockEmbedder.assert_called_once_with(mock_conn, embedding_service=mock_embedding_service)
