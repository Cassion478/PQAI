import sys; sys.path.insert(0, '.')
import psycopg; from db.migrate import get_conn_info
conn = psycopg.connect(get_conn_info()); cur = conn.cursor()
cur.execute("SELECT paper_id, chunk_index, chunking_strategy FROM chunks WHERE id = '92327c59-6d5a-49a6-8332-4678c5f0b394'")
paper_id, chunk_index, strat = cur.fetchone()
print(f"Paper: {paper_id}, Index: {chunk_index}, Strategy: {strat}")
cur.execute("SELECT content FROM chunks WHERE paper_id = %s ORDER BY chunk_index", (paper_id,))
for i, r in enumerate(cur.fetchall()):
    print(f"\n--- Chunk {i} ---")
    print(r[0])
