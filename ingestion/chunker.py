from typing import List

class Chunker:
    def __init__(self, chunk_size: int = 1000, overlap: int = 100):
        self.chunk_size = chunk_size
        self.overlap = overlap
        self.strategy_name = f"char_split_{chunk_size}_{overlap}"

    def chunk_text(self, text: str) -> List[str]:
        if text is None or text == "":
            return []
        
        chunks = []
        start = 0
        text_length = len(text)
        
        while start < text_length:
            end = min(start + self.chunk_size, text_length)
            chunks.append(text[start:end])
            if end == text_length:
                break
            start += self.chunk_size - self.overlap
            
        return chunks
