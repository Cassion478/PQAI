import sys; from pathlib import Path; sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import time
from retrieval.cross_encoder import CrossEncoderService

print("=== Latency Benchmark ===")
t0 = time.time()
service = CrossEncoderService()
t1 = time.time()
print(f"Cold start time: {t1 - t0:.4f}s")

query = "test query"
base_cand = "This is a candidate text that is reasonably long to simulate a chunk. " * 10

for size in [10, 20, 40, 50]:
    cands = [base_cand] * size
    # warmup
    service.score_pairs(query, cands)
    
    start = time.time()
    for _ in range(5):
        service.score_pairs(query, cands)
    end = time.time()
    print(f"Warm latency ({size} candidates): {(end - start) / 5:.4f}s")
