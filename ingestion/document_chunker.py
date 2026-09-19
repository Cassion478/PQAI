import re
from typing import List
from ingestion.document_models import DocumentPage, DocumentChunk

class DocumentChunker:
    """
    Deterministically chunks page-aware documents into words, 
    preserving page metadata.
    """
    def __init__(self, target_words: int = 250, overlap_words: int = 30):
        if target_words <= 0:
            raise ValueError("target_words must be greater than 0")
        if overlap_words < 0 or overlap_words >= target_words:
            raise ValueError("overlap_words must satisfy 0 <= overlap_words < target_words")

        self.target_words = target_words
        self.overlap_words = overlap_words
        self.strategy_name = f"word_split_{target_words}_{overlap_words}"
    
    def chunk_document(self, document_id: str, pages: List[DocumentPage]) -> List[DocumentChunk]:
        """
        Chunks a list of DocumentPage objects deterministically based on words.
        Normalizes excessive whitespace automatically via split().
        """
        # 1. Flatten into words, tagging each word with its original page number.
        words_with_pages = []
        for page in pages:
            # Normalizing whitespace naturally handles pdf artifacts like trailing spaces.
            words = page.text.split()
            for word in words:
                words_with_pages.append((word, page.page_number))
                
        if not words_with_pages:
            return []

        chunks = []
        start = 0
        total_words = len(words_with_pages)
        chunk_index = 0
        
        while start < total_words:
            end = min(start + self.target_words, total_words)
            chunk_slice = words_with_pages[start:end]
            
            # Extract texts
            chunk_words = [item[0] for item in chunk_slice]
            
            # Extract unique pages sequentially (dict.fromkeys preserves order)
            chunk_pages = list(dict.fromkeys(item[1] for item in chunk_slice))
            
            chunks.append(DocumentChunk(
                document_id=document_id,
                chunk_index=chunk_index,
                text=" ".join(chunk_words),
                page_numbers=chunk_pages
            ))
            
            if end == total_words:
                break
                
            # Advance start by (target - overlap)
            step = self.target_words - self.overlap_words
            start += step
            chunk_index += 1
            
        return chunks
