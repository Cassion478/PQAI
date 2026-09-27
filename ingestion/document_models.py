from dataclasses import dataclass, field
from typing import List, Optional

@dataclass
class DocumentPage:
    """Represents a single extracted page from a document, preserving page boundaries."""
    page_number: int
    text: str

@dataclass
class DocumentIngestionResult:
    """Standardized result of a document ingestion attempt."""
    success: bool
    filepath: str
    filename: str
    content_hash: Optional[str] = None
    document_id: Optional[str] = None
    owner_token: Optional[str] = None
    page_count: int = 0
    pages: List[DocumentPage] = field(default_factory=list)
    error_message: Optional[str] = None

@dataclass
class DocumentChunk:
    document_id: str
    chunk_index: int
    text: str
    page_numbers: List[int]
