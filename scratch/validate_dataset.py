import json

with open('evaluation/data/domain_queries.json', 'rb') as f:
    raw = f.read()

nulls = raw.count(b'\x00')
print(f'File size: {len(raw)} bytes')
print(f'Null bytes: {nulls}')

data = json.loads(raw.decode('utf-8'))
print(f'Queries: {len(data)}')
for q in data:
    qid = q["query_id"]
    chunks = q["relevant_chunk_ids"]
    print(f'  {qid}: {len(chunks)} relevant chunk(s)')
