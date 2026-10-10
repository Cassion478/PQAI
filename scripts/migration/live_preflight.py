import os
import boto3
import psycopg
from psycopg.rows import dict_row

def main():
    print("Fetching live DATABASE_URL from SSM...")
    ssm = boto3.client('ssm', region_name='us-east-1')
    response = ssm.get_parameter(Name='/pqai/DATABASE_URL', WithDecryption=True)
    db_url = response['Parameter']['Value']

    print("Connecting to live database...")
    try:
        with psycopg.connect(db_url) as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                print("\n--- Live Database Preflight Counts ---")

                tables = ['papers', 'authors', 'categories', 'paper_authors', 'paper_categories', 'documents']
                for t in tables:
                    try:
                        cur.execute(f"SELECT count(*) FROM {t}")
                        count = cur.fetchone()['count']
                        print(f"{t}: {count}")
                    except Exception as e:
                        print(f"{t}: Error - {e}")
                        conn.rollback()

                # Chunks (scientific vs personal)
                try:
                    cur.execute("SELECT count(*) FROM chunks WHERE paper_id IS NOT NULL")
                    print(f"chunks (scientific): {cur.fetchone()['count']}")
                    cur.execute("SELECT count(*) FROM chunks WHERE document_id IS NOT NULL")
                    print(f"chunks (personal): {cur.fetchone()['count']}")
                except Exception as e:
                    print(f"chunks: Error - {e}")
                    conn.rollback()

                # Chunk embeddings (scientific vs personal)
                try:
                    cur.execute("SELECT count(*) FROM chunk_embeddings ce JOIN chunks c ON ce.chunk_id = c.id WHERE c.paper_id IS NOT NULL")
                    print(f"chunk_embeddings (scientific): {cur.fetchone()['count']}")
                    cur.execute("SELECT count(*) FROM chunk_embeddings ce JOIN chunks c ON ce.chunk_id = c.id WHERE c.document_id IS NOT NULL")
                    print(f"chunk_embeddings (personal): {cur.fetchone()['count']}")
                except Exception as e:
                    print(f"chunk_embeddings: Error - {e}")
                    conn.rollback()

                # Verify Dimensions
                try:
                    cur.execute("SELECT embedding_model, model_version, dimensions FROM chunk_embeddings LIMIT 1")
                    row = cur.fetchone()
                    if row:
                        print(f"\nLive Vector Schema: Model {row['embedding_model']}, Version {row['model_version']}, Dimensions {row['dimensions']}")
                    else:
                        print("\nLive Vector Schema: No existing embeddings to inspect dimensions.")
                except Exception as e:
                    print(f"dimensions: Error - {e}")
                    conn.rollback()

                print("\nPreflight check complete.")

    except Exception as e:
        print(f"Database connection failed: {e}")

    os.environ['LIVE_DATABASE_URL'] = db_url
    print("\nRunning import_corpus.py in --dry-run mode...")
    os.system("python scripts/migration/import_corpus.py")

if __name__ == '__main__':
    main()
