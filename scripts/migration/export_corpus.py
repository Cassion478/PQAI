import os
import json
import argparse
import psycopg
from psycopg.rows import dict_row
from decimal import Decimal
from datetime import date, datetime
import uuid

# Custom JSON encoder to handle UUIDs, Dates, and Decimals
class CustomJSONEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, uuid.UUID):
            return str(obj)
        if isinstance(obj, (date, datetime)):
            return obj.isoformat()
        if isinstance(obj, Decimal):
            return float(obj)
        return super().default(obj)

def export_table(conn, query, output_file, name):
    print(f"Exporting {name}...")
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(query)
        rows = cur.fetchall()

    # Write to file
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(rows, f, cls=CustomJSONEncoder, indent=2)
    print(f"Exported {len(rows)} rows to {output_file}")
    return len(rows)

def main():
    parser = argparse.ArgumentParser(description="Export scientific corpus from local database")
    parser.add_argument("--db-url", type=str, required=True, help="Local Database URL")
    parser.add_argument("--out-dir", type=str, default=r"C:\temp\pqai_export", help="Output directory outside the repository")
    args = parser.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)

    # Restrict permissions on Windows (basic)
    try:
        os.chmod(args.out_dir, 0o700)
    except Exception:
        pass

    counts = {}

    with psycopg.connect(args.db_url) as conn:
        counts['categories'] = export_table(
            conn,
            "SELECT * FROM categories",
            os.path.join(args.out_dir, "categories.json"),
            "categories"
        )
        counts['authors'] = export_table(
            conn,
            "SELECT * FROM authors",
            os.path.join(args.out_dir, "authors.json"),
            "authors"
        )
        counts['papers'] = export_table(
            conn,
            "SELECT * FROM papers",
            os.path.join(args.out_dir, "papers.json"),
            "papers"
        )
        counts['paper_categories'] = export_table(
            conn,
            "SELECT * FROM paper_categories",
            os.path.join(args.out_dir, "paper_categories.json"),
            "paper_categories"
        )
        counts['paper_authors'] = export_table(
            conn,
            "SELECT * FROM paper_authors",
            os.path.join(args.out_dir, "paper_authors.json"),
            "paper_authors"
        )
        counts['chunks'] = export_table(
            conn,
            "SELECT * FROM chunks WHERE paper_id IS NOT NULL",
            os.path.join(args.out_dir, "chunks.json"),
            "chunks"
        )
        counts['chunk_embeddings'] = export_table(
            conn,
            "SELECT ce.id, ce.chunk_id, ce.embedding_model, ce.model_version, ce.dimensions, ce.embedding::text as embedding, ce.created_at "
            "FROM chunk_embeddings ce "
            "JOIN chunks c ON ce.chunk_id = c.id "
            "WHERE c.paper_id IS NOT NULL",
            os.path.join(args.out_dir, "chunk_embeddings.json"),
            "chunk_embeddings"
        )

    print("\n--- Export Summary ---")
    for k, v in counts.items():
        print(f"{k}: {v}")

if __name__ == "__main__":
    main()
