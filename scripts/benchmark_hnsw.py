import time
import sys
import psycopg
import uuid
import random
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ingestion.embedding import EmbeddingService
from db.migrate import get_connection

def generate_random_vector(dim=384):
    v = np.random.rand(dim)
    return (v / np.linalg.norm(v)).tolist()

def benchmark():
    print("Initializing embedding service...")
    service = EmbeddingService()
    metadata = service.get_metadata()
    model = metadata['embedding_model']
    version = metadata['model_version']
    dim = metadata['dimensions']

    # CRITICAL: Validate dimension as a positive integer before SQL injection
    if not isinstance(dim, int) or dim <= 0 or dim > 10000:
        raise ValueError(f"Invalid dimension metadata for SQL construction: {dim}")

    print(f"Connecting to database to benchmark HNSW on {model} ({dim}d)...")
    conn = get_connection()
    conn.autocommit = True

    try:
        with conn.cursor() as cur:
            # 1. Setup Data
            print("Cleaning up benchmark data if any...")
            cur.execute("DELETE FROM papers WHERE arxiv_id = 'benchmark-paper'")
            
            cur.execute("INSERT INTO papers (arxiv_id, title, abstract) VALUES ('benchmark-paper', 'Bench', 'Bench') RETURNING id")
            paper_id = cur.fetchone()[0]

            print("Inserting 1000 dummy chunks and embeddings (this mimics a real paper)...")
            # We use fake random vectors for the benchmark to isolate PG performance rather than Python CPU time.
            chunk_data = []
            for i in range(1000):
                chunk_data.append((paper_id, i, f"Bench text {i}", "bench"))
                
            chunk_ids = []
            for item in chunk_data:
                cur.execute("""
                    INSERT INTO chunks (paper_id, chunk_index, content, chunking_strategy)
                    VALUES (%s, %s, %s, %s) RETURNING id
                """, item)
                chunk_ids.append(cur.fetchone()[0])
            
            print("Generating and inserting random vectors...")
            embed_data = []
            for c_id in chunk_ids:
                vec = generate_random_vector(dim)
                embed_data.append((c_id, model, version, dim, str(vec)))

            cur.executemany("""
                INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding)
                VALUES (%s, %s, %s, %s, %s)
            """, embed_data)

            # 2. Exact Search Benchmark (No Index)
            query_vec = generate_random_vector(dim)
            query_str = str(query_vec)
            
            print("Running EXACT nearest neighbor search...")
            start = time.time()
            cur.execute("""
                SELECT chunk_id 
                FROM chunk_embeddings 
                WHERE embedding_model = %s AND dimensions = %s
                ORDER BY embedding <=> %s::vector
                LIMIT 10
            """, (model, dim, query_str))
            exact_results = [row[0] for row in cur.fetchall()]
            exact_time = time.time() - start
            print(f"Exact search latency: {exact_time*1000:.2f} ms")

            # 3. Create HNSW Index
            # CRITICAL: We validate that a generic VECTOR column can be indexed with partial indexes!
            print("Creating partial HNSW index on generic VECTOR column...")
            index_name = "idx_chunk_embed_hnsw_bge_small"
            # Drop if exists
            cur.execute(f"DROP INDEX IF EXISTS {index_name}")
            
            # Create partial index
            cur.execute(f"""
                CREATE INDEX {index_name} ON chunk_embeddings 
                USING hnsw ((embedding::vector({dim})) vector_cosine_ops) 
                WHERE dimensions = {dim} AND embedding_model = '{model}';
            """)
            print("HNSW Index created successfully!")

            # 4. HNSW Search Benchmark
            # Analyze to update stats
            cur.execute("ANALYZE chunk_embeddings;")
            
            print("Running HNSW nearest neighbor search...")
            start = time.time()
            # Note: the query must cast to match the index definition, which requires injecting the dimension statically
            cur.execute(f"""
                SELECT chunk_id 
                FROM chunk_embeddings 
                WHERE embedding_model = %s AND dimensions = %s
                ORDER BY embedding::vector({dim}) <=> %s::vector
                LIMIT 10
            """, (model, dim, query_str))
            hnsw_results = [row[0] for row in cur.fetchall()]
            hnsw_time = time.time() - start
            print(f"HNSW search latency: {hnsw_time*1000:.2f} ms")

            # 5. Overlap / Recall measurement
            overlap = len(set(exact_results) & set(hnsw_results))
            print(f"Result overlap (Recall@10): {overlap}/10")

            # 6. Prove Index Usage via EXPLAIN
            cur.execute("SET enable_seqscan = off;")
            cur.execute("SET enable_bitmapscan = off;")
            cur.execute(f"""
                EXPLAIN 
                SELECT chunk_id 
                FROM chunk_embeddings 
                WHERE embedding_model = %s AND dimensions = %s
                ORDER BY embedding::vector({dim}) <=> %s::vector
                LIMIT 10
            """, (model, dim, query_str))
            plan = "\n".join([row[0] for row in cur.fetchall()])
            cur.execute("SET enable_seqscan = on;")
            print("EXPLAIN Plan:")
            print(plan)
            
            if "Index Scan using idx_chunk_embed_hnsw_bge_small" in plan:
                print("SUCCESS: PostgreSQL is utilizing the HNSW index.")
            else:
                print("WARNING: PostgreSQL did NOT use the HNSW index. This indicates a query/index mismatch.")

    finally:
        print("Cleaning up database...")
        with conn.cursor() as cur:
            cur.execute("DELETE FROM papers WHERE arxiv_id = 'benchmark-paper'")
            cur.execute("DROP INDEX IF EXISTS idx_chunk_embed_hnsw_bge_small")
        conn.close()

if __name__ == "__main__":
    benchmark()
