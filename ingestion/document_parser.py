import os
import hashlib
import logging
from typing import Tuple, List

import fitz  # PyMuPDF

from ingestion.document_models import DocumentPage

logger = logging.getLogger("document_parser")

MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024  # 50 MB

class PDFParser:
    """MVP parser for PDF documents strictly returning page-aware extraction."""
    
    @staticmethod
    def get_content_hash(filepath: str) -> str:
        """Deterministic SHA-256 hash of actual file bytes."""
        sha256 = hashlib.sha256()
        with open(filepath, 'rb') as f:
            for chunk in iter(lambda: f.read(4096), b''):
                sha256.update(chunk)
        return sha256.hexdigest()

    def parse(self, filepath: str) -> Tuple[str, List[DocumentPage]]:
        """
        Validates, hashes, and parses a PDF.
        Returns (content_hash, pages).
        Raises ValueError or FileNotFoundError for invalid states.
        """
        # 1. Validation
        if not os.path.exists(filepath):
            raise FileNotFoundError("File does not exist.")
        if not os.path.isfile(filepath):
            raise ValueError("Path is not a regular file.")
        if not filepath.lower().endswith('.pdf'):
            raise ValueError("File extension must be .pdf")
        
        size = os.path.getsize(filepath)
        if size == 0:
            raise ValueError("File is empty.")
        if size > MAX_FILE_SIZE_BYTES:
            raise ValueError(f"File exceeds maximum size of {MAX_FILE_SIZE_BYTES} bytes.")

        # 2. Hashing
        content_hash = self.get_content_hash(filepath)

        # 3. Extraction
        try:
            doc = fitz.open(filepath)
        except Exception as e:
            logger.error(f"PyMuPDF failed to open file: {e}")
            raise ValueError("Invalid or corrupt PDF file.")

        if doc.needs_pass or doc.is_encrypted:
            doc.close()
            raise ValueError("PDF is encrypted or password-protected.")
        
        if doc.page_count == 0:
            doc.close()
            raise ValueError("PDF has zero pages.")

        pages = []
        total_text_length = 0

        for i in range(doc.page_count):
            page = doc[i]
            # Basic cleanup: strip outer whitespace
            text = page.get_text().strip()
            total_text_length += len(text)
            pages.append(DocumentPage(page_number=i+1, text=text))

        doc.close()

        if total_text_length == 0:
            raise ValueError("PDF contains no extractable text (possibly scanned or image-only).")

        return content_hash, pages
