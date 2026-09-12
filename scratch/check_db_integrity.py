import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import psycopg
from db.migrate import get_conn_info

conn = psycopg.connect(get_conn_info())
cur = conn.cursor()

def get_count(table):
    cur.execute(f"SELECT COUNT(*) FROM {table}")
    return cur.fetchone()[0]

papers = get_count("papers")
chunks = get_count("chunks")
embeddings = get_count("chunk_embeddings")
authors = get_count("authors")
categories = get_count("categories")

cur.execute("SELECT COUNT(arxiv_id) - COUNT(DISTINCT arxiv_id) FROM papers")
duplicates = cur.fetchone()[0]

cur.execute("SELECT COUNT(*) FROM chunks c LEFT JOIN papers p ON c.paper_id = p.id WHERE p.id IS NULL")
orphan_chunks = cur.fetchone()[0]

cur.execute("SELECT COUNT(*) FROM chunk_embeddings ce LEFT JOIN chunks c ON ce.chunk_id = c.id WHERE c.id IS NULL")
orphan_embeddings = cur.fetchone()[0]

cur.execute("SELECT COUNT(*) FROM papers p LEFT JOIN chunks c ON p.id = c.paper_id WHERE c.id IS NULL")
papers_no_chunks = cur.fetchone()[0]

cur.execute("SELECT COUNT(*) FROM chunks c LEFT JOIN chunk_embeddings ce ON c.id = ce.chunk_id WHERE ce.chunk_id IS NULL")
chunks_no_embeddings = cur.fetchone()[0]

cur.execute("SELECT DISTINCT dimensions FROM chunk_embeddings")
dims = [r[0] for r in cur.fetchall()]

cur.execute("SELECT COUNT(*) FROM papers WHERE title IS NULL OR trim(title) = ''")
empty_titles = cur.fetchone()[0]

cur.execute("SELECT COUNT(*) FROM papers WHERE abstract IS NULL OR trim(abstract) = ''")
empty_abstracts = cur.fetchone()[0]

print("=== DATABASE INTEGRITY ===")
print(f"Papers: {papers}")
print(f"Chunks: {chunks}")
print(f"Embeddings: {embeddings}")
print(f"Authors: {authors}")
print(f"Categories: {categories}")
print(f"Duplicates: {duplicates}")
print(f"Orphan Chunks: {orphan_chunks}")
print(f"Orphan Embeddings: {orphan_embeddings}")
print(f"Papers w/o Chunks: {papers_no_chunks}")
print(f"Chunks w/o Embeddings: {chunks_no_embeddings}")
print(f"Dimensions: {dims}")
print(f"Empty Titles: {empty_titles}")
print(f"Empty Abstracts: {empty_abstracts}")

conn.close()
