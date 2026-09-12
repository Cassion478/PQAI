import json, sys
sys.path.insert(0, '.')
import psycopg
from db.migrate import get_conn_info

with open('evaluation/data/domain_queries.json', 'rb') as f:
    data = json.loads(f.read().decode('utf-8'))

conn = psycopg.connect(get_conn_info())
cur = conn.cursor()

# Get all chunk IDs in DB
cur.execute("SELECT id::text FROM chunks")
db_chunks = set(r[0] for r in cur.fetchall())

all_ok = True
for q in data:
    qid = q["query_id"]
    for cid in q["relevant_chunk_ids"]:
        if cid not in db_chunks:
            print(f"MISSING CHUNK: {qid} -> {cid}")
            all_ok = False

if all_ok:
    print(f"All chunk IDs valid: {sum(len(q['relevant_chunk_ids']) for q in data)} total relevant chunks across {len(data)} queries")

conn.close()
