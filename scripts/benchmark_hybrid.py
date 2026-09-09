import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ingestion.embedding import EmbeddingService
from retrieval.vector_search import VectorSearchService
from retrieval.keyword_search import KeywordSearchService
from retrieval.hybrid_search import HybridSearchService

def benchmark():
    print("Initializing Hybrid Benchmark...")
    embedding_svc = EmbeddingService()
    vector_svc = VectorSearchService(embedding_service=embedding_svc)
    keyword_svc = KeywordSearchService()
    hybrid_svc = HybridSearchService(vector_service=vector_svc, keyword_service=keyword_svc)
    
    query = "database index performance"
    top_k = 10
    
    print("Warming up embedding model...")
    # Warmup pass to ensure ONNX model is loaded and cached
    _ = embedding_svc.embed_text("warmup")
    
    print("\nRunning Measurements...")
    
    # 1. Embedding Latency
    t0 = time.perf_counter()
    _ = embedding_svc.embed_text(query)
    embed_latency = (time.perf_counter() - t0) * 1000

    # 2. Vector Search (Total: Embed + DB)
    t0 = time.perf_counter()
    v_results = vector_svc.search(query, top_k)
    v_total_latency = (time.perf_counter() - t0) * 1000
    v_db_latency = v_total_latency - embed_latency # Approximate DB time
    
    # 3. Keyword Search (DB only)
    t0 = time.perf_counter()
    k_results = keyword_svc.search(query, top_k)
    k_latency = (time.perf_counter() - t0) * 1000
    
    # 4. Hybrid Search (Total: Embed + Vector DB + Keyword DB + Fusion)
    t0 = time.perf_counter()
    h_results = hybrid_svc.search(query, top_k)
    h_total_latency = (time.perf_counter() - t0) * 1000
    
    fusion_latency = h_total_latency - (v_total_latency + k_latency)
    
    print("\n--- SYNTHETIC BENCHMARK RESULTS ---")
    print(f"Embedding Generation (Warm) : {embed_latency:.2f} ms")
    print(f"Vector DB Retrieval         : {v_db_latency:.2f} ms (Approx)")
    print(f"Keyword DB Retrieval        : {k_latency:.2f} ms")
    print(f"RRF Fusion Logic (Python)   : {max(0, fusion_latency):.2f} ms")
    print(f"-----------------------------------")
    print(f"Total Vector Latency        : {v_total_latency:.2f} ms")
    print(f"Total Keyword Latency       : {k_latency:.2f} ms")
    print(f"Total Hybrid Latency        : {h_total_latency:.2f} ms")
    print(f"(Note: This is a synthetic non-production baseline benchmark.)")
    
    # Overlap Analysis
    v_ids = {r.chunk_id for r in v_results}
    k_ids = {r.chunk_id for r in k_results}
    
    overlap_vk = len(v_ids.intersection(k_ids))
    print(f"\nOverlap between Vector and Keyword Top-10: {overlap_vk}/10")
    
if __name__ == "__main__":
    benchmark()
