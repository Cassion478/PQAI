import logging
from unittest.mock import MagicMock, patch
from ingestion.background_processing import process_document_background

def test_background_diagnostic_logging(caplog):
    mock_pool = MagicMock()
    mock_conn = MagicMock()
    mock_pool.connection.return_value.__enter__.return_value = mock_conn
    mock_repo = MagicMock()
    
    mock_conn.transaction.side_effect = Exception("Simulated Chunking Error")
    
    with patch("ingestion.background_processing.PDFParser") as mock_parser_cls, \
         patch("ingestion.background_processing.DocumentChunker") as mock_chunker_cls, \
         patch("ingestion.background_processing.DocumentRepository", return_value=mock_repo):
        
        mock_parser = mock_parser_cls.return_value
        mock_parser.parse.return_value = ("fake_hash", [])
        mock_chunker = mock_chunker_cls.return_value
        mock_chunker.chunk_document.return_value = []
        
        with caplog.at_level(logging.ERROR):
            process_document_background(
                document_id="test-doc-id",
                temp_path="fake/path.pdf",
                tmp_dir="fake",
                owner_token="test-owner-token",
                pool=mock_pool
            )
            
            # Verify status update was called to FAILED
            mock_repo.update_document_status.assert_called_with("test-doc-id", "FAILED", owner_token="test-owner-token")
            
            # Currently it uses logger.error(f"... {e}")
            assert "Simulated Chunking Error" in caplog.text
