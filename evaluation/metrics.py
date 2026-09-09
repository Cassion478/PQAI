from typing import List, Set

def _validate_inputs(retrieved_ids: List[str], relevant_ids: List[str], k: int = None):
    if relevant_ids is None or retrieved_ids is None:
        raise ValueError("retrieved_ids and relevant_ids cannot be None")
    if k is not None and k <= 0:
        raise ValueError("K must be a positive integer")

def recall_at_k(retrieved_ids: List[str], relevant_ids: List[str], k: int) -> float:
    """Recall@K = relevant_documents_retrieved_at_K / total_relevant_documents"""
    _validate_inputs(retrieved_ids, relevant_ids, k)
    if not relevant_ids:
        return 0.0 # If there are no relevant documents, recall is 0 by definition (or undefined, we choose 0.0 safely)
        
    retrieved_at_k = set(retrieved_ids[:k])
    relevant_set = set(relevant_ids)
    
    hits = len(retrieved_at_k.intersection(relevant_set))
    return float(hits) / len(relevant_set)

def precision_at_k(retrieved_ids: List[str], relevant_ids: List[str], k: int) -> float:
    """Precision@K = relevant_documents_retrieved_at_K / min(K, total_retrieved)"""
    _validate_inputs(retrieved_ids, relevant_ids, k)
    
    retrieved_at_k = retrieved_ids[:k]
    actual_k = len(retrieved_at_k)
    
    if actual_k == 0:
        return 0.0
        
    relevant_set = set(relevant_ids)
    hits = sum(1 for doc_id in retrieved_at_k if doc_id in relevant_set)
    
    # We use actual_k instead of k if the system returned fewer than K results
    return float(hits) / actual_k

def reciprocal_rank(retrieved_ids: List[str], relevant_ids: List[str]) -> float:
    """RR = 1 / rank_of_first_relevant_result. 0 if none found."""
    _validate_inputs(retrieved_ids, relevant_ids)
    
    relevant_set = set(relevant_ids)
    
    for idx, doc_id in enumerate(retrieved_ids):
        if doc_id in relevant_set:
            return 1.0 / (idx + 1.0)
            
    return 0.0

def mean_reciprocal_rank(reciprocal_ranks: List[float]) -> float:
    """MRR = mean(reciprocal_rank across queries)"""
    if not reciprocal_ranks:
        return 0.0
    return sum(reciprocal_ranks) / len(reciprocal_ranks)
