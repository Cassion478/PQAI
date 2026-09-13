import threading
import re
import hashlib
import json
import os
import copy
from typing import Optional, List, Dict, Any

class RetrievalCache:
    """
    Deterministic, thread-safe, bounded LRU cache for retrieval/reranking results.
    """
    def __init__(self, max_entries: int = None):
        if max_entries is None:
            max_entries = int(os.getenv("RETRIEVAL_CACHE_MAX_ENTRIES", "1000"))
            
        self.enabled = os.getenv("CACHE_ENABLED", "true").lower() == "true"
        self.max_entries = max_entries
        self.cache: Dict[str, List[Any]] = {}
        self.access_order: List[str] = [] # For LRU
        self.lock = threading.Lock()
        
        # Statistics
        self.hits = 0
        self.misses = 0

    @staticmethod
    def normalize_query(query: str) -> str:
        """
        Deterministically normalizes a query.
        Collapses multiple spaces into one and strips leading/trailing whitespace.
        We do NOT lowercase because retrieval/semantic search can be case-sensitive.
        """
        if not query:
            return ""
        return re.sub(r'\s+', ' ', query).strip()

    @staticmethod
    def generate_key(normalized_query: str, top_k: int, candidate_k: int) -> str:
        """
        Generates a deterministic cache key.
        Includes candidate_k and top_k since they affect the retrieval and reranking depths.
        """
        key_data = {
            "query": normalized_query,
            "top_k": top_k,
            "candidate_k": candidate_k
        }
        # MD5 for deterministic short hash
        key_str = json.dumps(key_data, sort_keys=True)
        return hashlib.md5(key_str.encode("utf-8")).hexdigest()

    def get(self, key: str) -> Optional[List[Any]]:
        if not self.enabled:
            return None
            
        with self.lock:
            if key in self.cache:
                self.hits += 1
                # Move to end for LRU
                self.access_order.remove(key)
                self.access_order.append(key)
                # Return a deepcopy to prevent mutation
                return copy.deepcopy(self.cache[key])
            
            self.misses += 1
            return None

    def set(self, key: str, value: List[Any]):
        if not self.enabled:
            return

        with self.lock:
            if key in self.cache:
                self.access_order.remove(key)
            else:
                if len(self.cache) >= self.max_entries:
                    # Evict oldest
                    oldest_key = self.access_order.pop(0)
                    del self.cache[oldest_key]
                    
            self.access_order.append(key)
            self.cache[key] = copy.deepcopy(value)

    def contains(self, key: str) -> bool:
        with self.lock:
            return key in self.cache

    def clear(self):
        with self.lock:
            self.cache.clear()
            self.access_order.clear()
            self.hits = 0
            self.misses = 0

    def invalidate(self, key: str):
        with self.lock:
            if key in self.cache:
                del self.cache[key]
                self.access_order.remove(key)

    def statistics(self) -> Dict[str, Any]:
        with self.lock:
            return {
                "hits": self.hits,
                "misses": self.misses,
                "entries": len(self.cache),
                "max_entries": self.max_entries,
                "enabled": self.enabled
            }
