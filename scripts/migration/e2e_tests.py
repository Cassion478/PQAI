import os
import time
import requests
import json
import logging

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

API_URL = os.getenv("PQAI_API_URL")
if not API_URL:
    logging.error("PQAI_API_URL environment variable is missing. Cannot run tests.")
    exit(1)
# Streamlit connects to API_URL via ui/api_client.py

def run_tests():
    logging.info("Checking API Health...")
    resp = requests.get(f"{API_URL}/health")
    logging.info(f"Health: {resp.status_code} - {resp.text}")
    if resp.status_code != 200:
        logging.error("API is not healthy!")
        return False

    logging.info("Checking API Readiness...")
    resp = requests.get(f"{API_URL}/ready")
    logging.info(f"Ready: {resp.status_code} - {resp.text}")
    if resp.status_code != 200:
        logging.error("API is not ready!")
        return False

    logging.info("\n--- Phase D: Scientific Retrieval Tests ---")

    # Test 1: Simple scientific keyword
    query1 = "machine learning"
    logging.info(f"Query 1 (Keyword): '{query1}'")
    resp = requests.post(f"{API_URL}/search", json={"query": query1, "mode": "hybrid", "top_k": 3})
    data1 = resp.json() if resp.status_code == 200 else {}
    results1 = data1.get("results", [])
    logging.info(f"Results returned: {len(results1)}")
    for r in results1:
        logging.info(f"  - [{r.get('arxiv_id')}] {r.get('title')[:60]}... (Score: {r.get('score', 0):.3f})")

    # Test 2: Out of scope
    query2 = "how to bake a chocolate cake with frosting"
    logging.info(f"\nQuery 2 (Out of scope): '{query2}'")
    resp = requests.post(f"{API_URL}/search", json={"query": query2, "mode": "hybrid", "top_k": 3})
    data2 = resp.json() if resp.status_code == 200 else {}
    results2 = data2.get("results", [])
    logging.info(f"Results returned: {len(results2)}")

    # Test 3: RAG Answer
    query3 = "What are recent advancements in neural networks based on the retrieved papers?"
    logging.info(f"\n--- Phase E: RAG Answer Test ---")
    logging.info(f"Question: '{query3}'")
    resp = requests.post(f"{API_URL}/ask", json={"query": query3, "top_k": 3})
    if resp.status_code == 200:
        data3 = resp.json()
        logging.info(f"Answer snippet: {data3.get('answer', '')[:200]}...")
        citations = data3.get('citations', [])
        logging.info(f"Citations: {len(citations)}")
        for c in citations:
             logging.info(f"  - [{c.get('arxiv_id')}] {c.get('title')[:60]}...")
    else:
        logging.error(f"Ask failed: {resp.status_code} - {resp.text}")

    # Phase F: Personal isolation check (No auth, should fail)
    logging.info(f"\n--- Phase F: Personal Isolation Test ---")
    resp = requests.get(f"{API_URL}/personal/collections")
    logging.info(f"List collections (No Auth): {resp.status_code} (Expected 401/403)")

    return True

if __name__ == "__main__":
    run_tests()
