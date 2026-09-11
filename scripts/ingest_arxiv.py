import sys
import os
import argparse
import logging
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from psycopg_pool import ConnectionPool
from db.migrate import get_conn_info
from ingestion.pipeline import IngestionPipeline

# Setup basic logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

def main():
    parser = argparse.ArgumentParser(description="Ingest papers from arXiv.")
    parser.add_argument("--query", type=str, required=True, help="arXiv search query (e.g., 'cat:cs.AI')")
    parser.add_argument("--max-results", type=int, default=5, help="Maximum number of papers to ingest")
    args = parser.parse_args()

    pool = ConnectionPool(
        conninfo=get_conn_info(),
        min_size=1,
        max_size=5,
        open=True,
        check=ConnectionPool.check_connection
    )

    try:
        pipeline = IngestionPipeline(pool=pool)
        result = pipeline.run(query=args.query, max_results=args.max_results)
        print("\n--- Ingestion Report ---")
        for k, v in result.items():
            print(f"{k}: {v}")
    finally:
        pool.close()

if __name__ == "__main__":
    main()
