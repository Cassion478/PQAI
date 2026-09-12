import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import psycopg
from db.migrate import get_conn_info
import json
conn = psycopg.connect(get_conn_info())
cur = conn.cursor()
cur.execute("""
SELECT tablename, indexname, indexdef
FROM pg_indexes
WHERE tablename = 'chunk_embeddings';
""")
print("INDEXES ON CHUNKS:")
for r in cur.fetchall():
    print(r)

print("\nPGVECTOR VERSION:")
cur.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector';")
print(cur.fetchone())

conn.close()
