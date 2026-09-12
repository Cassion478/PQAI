import psycopg, sys
from collections import defaultdict
sys.path.insert(0, '.')
from db.migrate import get_conn_info

conn = psycopg.connect(get_conn_info())
cur = conn.cursor()

# Get all chunks with paper info
cur.execute("""
    SELECT c.id::text, c.content, p.title, p.arxiv_id
    FROM chunks c
    JOIN papers p ON c.paper_id = p.id
    ORDER BY p.title, c.id
""")
all_chunks = cur.fetchall()
print(f'Total chunks: {len(all_chunks)}')

# Get chunks by category
cur.execute("""
    SELECT p.title, p.arxiv_id, cat.name, c.id::text, c.content
    FROM papers p
    JOIN categories cat ON cat.paper_id = p.id
    JOIN chunks c ON c.paper_id = p.id
    ORDER BY cat.name, p.title
""")
cat_rows = cur.fetchall()

by_cat = defaultdict(list)
for title, arxiv_id, cat, cid, content in cat_rows:
    by_cat[cat].append((title, arxiv_id, cid, content))

for cat in sorted(by_cat.keys()):
    items = by_cat[cat]
    papers = set(i[0] for i in items)
    print(f'\n=== {cat}: {len(items)} chunks from {len(papers)} papers ===')
    for title, arxiv_id, cid, content in items[:3]:
        print(f'  [{cid}] {title[:70]} ({arxiv_id})')
        print(f'    Content[:250]: {content[:250]}')
        print()

conn.close()
