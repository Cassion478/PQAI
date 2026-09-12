import os
import json
import httpx
import time
from typing import List, Dict

API_URL = "http://127.0.0.1:8000/ask"
DATASET_PATH = "evaluation/data/domain_queries.json"

def load_queries() -> List[Dict]:
    with open(DATASET_PATH, 'r', encoding='utf-8') as f:
        data = f.read().replace('\x00', '')
        return json.loads(data)

def evaluate_rag():
    print("--- RAG LATENCY AND BASIC EVALUATION ---")
    queries = load_queries()
    # Test on a small subset to avoid huge token bills and time
    test_queries = queries[:5]

    total_latency = 0
    
    for i, q in enumerate(test_queries):
        start_time = time.time()
        try:
            response = httpx.post(API_URL, json={"query": q["query_text"], "top_k": 3}, timeout=60.0)
            response.raise_for_status()
            data = response.json()
            latency = time.time() - start_time
            total_latency += latency
            
            print(f"[{i+1}/{len(test_queries)}] Query: {q['query_text']}")
            print(f"Latency: {latency:.2f}s")
            print(f"Sources Used: {len(data['sources'])}")
            print(f"Answer snippet: {data['answer'][:100]}...\n")
            
        except Exception as e:
            print(f"Failed query: {q['query_text']}")
            print(f"Error: {e}\n")

    if len(test_queries) > 0:
        avg_latency = total_latency / len(test_queries)
        print(f"Average RAG Latency: {avg_latency:.2f}s")
    
if __name__ == "__main__":
    evaluate_rag()
