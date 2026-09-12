import psycopg, sys, json
from collections import defaultdict
sys.path.insert(0, '.')
from db.migrate import get_conn_info

conn = psycopg.connect(get_conn_info())
cur = conn.cursor()

# Get all chunks with paper and primary category
cur.execute("""
    SELECT c.id::text, c.content, p.title, p.arxiv_id, pc.category_id
    FROM chunks c
    JOIN papers p ON c.paper_id = p.id
    LEFT JOIN paper_categories pc ON pc.paper_id = p.id AND pc.is_primary = TRUE
    ORDER BY pc.category_id, p.title, c.id
""")
all_chunks = cur.fetchall()
print(f'Total chunks: {len(all_chunks)}')

by_cat = defaultdict(list)
for cid, content, title, arxiv_id, cat in all_chunks:
    cat = cat or 'unknown'
    by_cat[cat].append((cid, content, title, arxiv_id))

for cat in sorted(by_cat.keys()):
    items = by_cat[cat]
    papers = set(i[2] for i in items)
    print(f'\n=== {cat}: {len(items)} chunks from {len(papers)} papers ===')
    for cid, content, title, arxiv_id in items:
        print(f'  [{cid}]')
        print(f'  Paper: {title[:80]} ({arxiv_id})')
        print(f'  Content: {content[:400]}')
        print()

conn.close()
