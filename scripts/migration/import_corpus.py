import os
import json
import argparse
import psycopg
from psycopg.rows import dict_row

def load_json(filepath):
    with open(filepath, 'r', encoding='utf-8') as f:
        return json.load(f)

def main():
    parser = argparse.ArgumentParser(description="Import scientific corpus to live database")
    parser.add_argument("--db-url", type=str, help="Live Database URL (or set LIVE_DATABASE_URL env var)")
    parser.add_argument("--in-dir", type=str, default=r"C:\temp\pqai_export", help="Input directory containing JSON files")
    parser.add_argument("--live-write", action="store_true", help="Actually write to the database. Without this, runs in dry-run mode.")
    args = parser.parse_args()

    db_url = args.db_url or os.environ.get("LIVE_DATABASE_URL")
    if not db_url:
        print("Error: must provide --db-url or set LIVE_DATABASE_URL environment variable")
        return

    print(f"--- Configuration ---")
    print(f"Input Directory: {args.in_dir}")
    print(f"Mode: {'LIVE WRITE' if args.live_write else 'DRY RUN'}")
    print("-" * 20)

    # Load data
    try:
        categories = load_json(os.path.join(args.in_dir, "categories.json"))
        authors = load_json(os.path.join(args.in_dir, "authors.json"))
        papers = load_json(os.path.join(args.in_dir, "papers.json"))
        paper_categories = load_json(os.path.join(args.in_dir, "paper_categories.json"))
        paper_authors = load_json(os.path.join(args.in_dir, "paper_authors.json"))
        chunks = load_json(os.path.join(args.in_dir, "chunks.json"))
        chunk_embeddings = load_json(os.path.join(args.in_dir, "chunk_embeddings.json"))
    except Exception as e:
        print(f"Error loading export files: {e}")
        return

    print(f"Loaded {len(papers)} papers, {len(authors)} authors, {len(chunks)} chunks, {len(chunk_embeddings)} embeddings from export.")

    with psycopg.connect(db_url) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            # 1. Preflight checks
            print("\n[Preflight] Checking existing data in live database...")

            # Check existing papers
            arxiv_ids = [p['arxiv_id'] for p in papers if p.get('arxiv_id')]
            existing_papers = set()
            if arxiv_ids:
                cur.execute("SELECT arxiv_id FROM papers WHERE arxiv_id = ANY(%s)", (arxiv_ids,))
                existing_papers = {row['arxiv_id'] for row in cur.fetchall()}

            print(f"Found {len(existing_papers)} papers that already exist in the live database.")

            papers_to_insert = [p for p in papers if p['arxiv_id'] not in existing_papers]
            print(f"Papers to insert: {len(papers_to_insert)}")

            if not args.live_write:
                print("\n[DRY RUN] Would insert:")
                print(f"  - {len(categories)} categories (with ON CONFLICT DO NOTHING)")
                print(f"  - {len(authors)} authors (with ON CONFLICT DO UPDATE)")
                print(f"  - {len(papers_to_insert)} papers")
                # Filter related records for dry run logging
                valid_local_paper_ids = {p['id'] for p in papers_to_insert}
                chunks_to_insert = [c for c in chunks if c['paper_id'] in valid_local_paper_ids]
                embeddings_to_insert = [ce for ce in chunk_embeddings if ce['chunk_id'] in {c['id'] for c in chunks_to_insert}]
                print(f"  - {len(chunks_to_insert)} chunks")
                print(f"  - {len(embeddings_to_insert)} chunk_embeddings")
                print("\n[DRY RUN] Complete. No changes made. Run with --live-write to apply.")
                return

            print("\n[LIVE WRITE] Starting transaction...")
            try:
                with conn.transaction():
                    # 1. Categories
                    print(f"Inserting {len(categories)} categories...")
                    for cat in categories:
                        cur.execute("""
                            INSERT INTO categories (id, description)
                            VALUES (%(id)s, %(description)s)
                            ON CONFLICT (id) DO NOTHING
                        """, cat)

                    # 2. Authors
                    print(f"Inserting {len(authors)} authors...")
                    author_id_map = {}
                    for auth in authors:
                        cur.execute("""
                            INSERT INTO authors (id, name, created_at)
                            VALUES (%(id)s, %(name)s, %(created_at)s)
                            ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name
                            RETURNING id
                        """, auth)
                        returned_id = cur.fetchone()['id']
                        author_id_map[auth['id']] = returned_id

                    # 3. Papers
                    print(f"Inserting {len(papers_to_insert)} papers...")
                    paper_id_map = {}
                    for p in papers_to_insert:
                        cur.execute("""
                            INSERT INTO papers (id, arxiv_id, title, abstract, published_date, created_at)
                            VALUES (%(id)s, %(arxiv_id)s, %(title)s, %(abstract)s, %(published_date)s, %(created_at)s)
                            RETURNING id
                        """, p)
                        returned_id = cur.fetchone()['id']
                        paper_id_map[p['id']] = returned_id

                    # 4. Paper Categories
                    pc_to_insert = [pc for pc in paper_categories if pc['paper_id'] in paper_id_map]
                    print(f"Inserting {len(pc_to_insert)} paper_categories...")
                    for pc in pc_to_insert:
                        cur.execute("""
                            INSERT INTO paper_categories (paper_id, category_id, is_primary)
                            VALUES (%s, %s, %s)
                            ON CONFLICT (paper_id, category_id) DO NOTHING
                        """, (paper_id_map[pc['paper_id']], pc['category_id'], pc['is_primary']))

                    # 5. Paper Authors
                    pa_to_insert = [pa for pa in paper_authors if pa['paper_id'] in paper_id_map]
                    print(f"Inserting {len(pa_to_insert)} paper_authors...")
                    for pa in pa_to_insert:
                        # We must map both paper_id and author_id
                        mapped_author_id = author_id_map.get(pa['author_id'])
                        if mapped_author_id:
                            cur.execute("""
                                INSERT INTO paper_authors (paper_id, author_id, author_order)
                                VALUES (%s, %s, %s)
                                ON CONFLICT (paper_id, author_id) DO NOTHING
                            """, (paper_id_map[pa['paper_id']], mapped_author_id, pa.get('author_order')))

                    # 6. Chunks
                    chunks_to_insert = [c for c in chunks if c['paper_id'] in paper_id_map]
                    print(f"Inserting {len(chunks_to_insert)} chunks...")
                    chunk_id_map = {}
                    for c in chunks_to_insert:
                        # Ensure we don't accidentally pass document_id
                        cur.execute("""
                            INSERT INTO chunks (id, paper_id, chunk_index, content, token_count, chunking_strategy, created_at, page_numbers)
                            VALUES (%(id)s, %(mapped_paper_id)s, %(chunk_index)s, %(content)s, %(token_count)s, %(chunking_strategy)s, %(created_at)s, %(page_numbers)s)
                            RETURNING id
                        """, {**c, 'mapped_paper_id': paper_id_map[c['paper_id']]})
                        returned_id = cur.fetchone()['id']
                        chunk_id_map[c['id']] = returned_id

                    # 7. Chunk Embeddings
                    ce_to_insert = [ce for ce in chunk_embeddings if ce['chunk_id'] in chunk_id_map]
                    print(f"Inserting {len(ce_to_insert)} chunk embeddings...")
                    for ce in ce_to_insert:
                        cur.execute("""
                            INSERT INTO chunk_embeddings (id, chunk_id, embedding_model, model_version, dimensions, embedding, created_at)
                            VALUES (%(id)s, %(mapped_chunk_id)s, %(embedding_model)s, %(model_version)s, %(dimensions)s, %(embedding)s, %(created_at)s)
                            ON CONFLICT (chunk_id, embedding_model, model_version) DO NOTHING
                        """, {**ce, 'mapped_chunk_id': chunk_id_map[ce['chunk_id']]})

                print("\n[SUCCESS] Migration committed successfully!")
            except Exception as e:
                print(f"\n[ERROR] Migration failed during transaction. Changes rolled back. Error: {e}")
                raise

if __name__ == "__main__":
    main()
