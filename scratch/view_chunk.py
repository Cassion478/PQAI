import sys; sys.path.insert(0, '.')
import psycopg; from db.migrate import get_conn_info
conn = psycopg.connect(get_conn_info()); cur = conn.cursor()
cur.execute("SELECT content FROM chunks WHERE id = 'fa45b5f9-5235-4cab-9843-1328c8e01f52'")
print(cur.fetchone()[0])
