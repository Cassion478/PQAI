import uuid
from fastapi.testclient import TestClient
from api.app import app, get_current_user
import logging

client = TestClient(app)

def test_upload_diagnostic_logging(caplog):
    # Mock auth
    app.dependency_overrides[get_current_user] = lambda: str(uuid.uuid4())
    
    # Mock pool to raise an exception
    from unittest.mock import patch, MagicMock
    with patch("api.app.services") as mock_services:
        mock_pool = MagicMock()
        mock_pool.connection.side_effect = Exception("Test Database Exception")
        mock_services.get.return_value = mock_pool
        
        pdf_content = b"%PDF-1.4\n%%EOF\n"
        
        with caplog.at_level(logging.ERROR):
            res = client.post(
                f"/personal/collections/{uuid.uuid4()}/documents",
                files={"file": ("test.pdf", pdf_content, "application/pdf")}
            )
            
            assert res.status_code == 500
            data = res.json()
            assert data["detail"] == "Failed to initialize document processing."
            assert "Test Database Exception" not in str(data)
            
            # Verify it was logged
            assert "Unexpected error in upload endpoint" in caplog.text
            assert "Test Database Exception" in caplog.text
