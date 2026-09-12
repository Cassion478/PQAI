import logging
from typing import List, Tuple

# Sentence Transformers has heavy dependencies (PyTorch). We import it here
# to isolate it, and it will be downloaded dynamically on first run.
try:
    from sentence_transformers import CrossEncoder
except ImportError:
    CrossEncoder = None

logger = logging.getLogger("retrieval.cross_encoder")

class CrossEncoderService:
    """
    Isolated service for Neural Cross-Encoder Reranking.
    Loads the model once in memory and performs batched inference.
    """
    
    def __init__(self, model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"):
        self.model_name = model_name
        self.model = None
        
        if CrossEncoder is not None:
            logger.info(f"Loading Cross-Encoder model: {self.model_name}")
            # Max_length corresponds to the model's sequence length (typically 512 for MiniLM)
            self.model = CrossEncoder(self.model_name, max_length=512, default_activation_function=None)
            logger.info("Cross-Encoder model loaded successfully.")
        else:
            logger.warning("sentence-transformers not installed. CrossEncoderService will be a mock/stub.")

    def score_pairs(self, query: str, candidates: List[str]) -> List[float]:
        """
        Takes a query and a list of candidate strings.
        Returns a list of float scores representing relevance.
        The scores map 1-to-1 with the input candidates.
        """
        if not candidates:
            return []
            
        if self.model is None:
            # Fallback for testing/missing dependency
            # Just return dummy scores
            return [0.0] * len(candidates)
            
        # Construct [query, candidate] pairs
        pairs = [[query, text] for text in candidates]
        
        # Batched inference
        scores = self.model.predict(pairs)
        
        # sentence-transformers predict returns a numpy array, convert to list of floats
        return scores.tolist()
