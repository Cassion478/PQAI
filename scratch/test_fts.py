import sys; sys.path.insert(0, '.')
import psycopg; from db.migrate import get_conn_info
conn = psycopg.connect(get_conn_info()); cur = conn.cursor()
query = "How can systems determine if a question is actually relevant to the provided image before attempting to answer it?"
cur.execute("SELECT websearch_to_tsquery('english', %s)", (query,))
print("websearch:", cur.fetchone()[0])

cur.execute("""
SELECT replace(plainto_tsquery('english', %s)::text, '&', '|')::tsquery
""", (query,))
print("OR query:", cur.fetchone()[0])
