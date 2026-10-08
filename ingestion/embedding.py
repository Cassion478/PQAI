from fastembed import TextEmbedding
from typing import List, Dict, Any

class EmbeddingService:
    """
    Service for generating embeddings using local models via FastEmbed (ONNX).
    Provides reproducible, deterministic vectors without heavy PyTorch dependencies.
    """
    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5"):
        self.model_name = model_name
        self.model_version = "v1.5" # Documented version of BGE-small
        self.metric = "cosine" # BGE uses cosine similarity by default
        
        # Initialize model (will download weights on first run)
        self._model = TextEmbedding(model_name=self.model_name, threads=1)
        
        # Verify dimensionality programmatically rather than assuming
        sample_vector = next(self._model.embed(["test"]))
        self.dimensions = len(sample_vector)

    def get_metadata(self) -> Dict[str, Any]:
        """Returns metadata about the embedding model."""
        return {
            "embedding_model": self.model_name,
            "model_version": self.model_version,
            "dimensions": self.dimensions,
            "metric": self.metric
        }

    def embed_text(self, text: str) -> List[float]:
        """Embeds a single string into a dense vector."""
        if not text or not text.strip():
            raise ValueError("Input text cannot be empty.")
            
        # FastEmbed returns a generator of numpy arrays
        vector = next(self._model.embed([text]))
        
        if len(vector) != self.dimensions:
            raise ValueError(f"Output dimension mismatch. Expected {self.dimensions}, got {len(vector)}")
            
        return vector.tolist()

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """Embeds a list of strings into dense vectors."""
        if not texts or not any(t.strip() for t in texts):
            raise ValueError("Input text list cannot be empty or contain only empty strings.")
            
        vectors = self._model.embed(texts)
        result = []
        for v in vectors:
            if len(v) != self.dimensions:
                raise ValueError(f"Output dimension mismatch. Expected {self.dimensions}, got {len(v)}")
            result.append(v.tolist())
            
        return result
