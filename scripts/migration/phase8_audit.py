import os
import boto3
import psycopg
from psycopg.rows import dict_row

def main():
    print("Fetching live DATABASE_URL from SSM...")
    try:
        ssm = boto3.client('ssm', region_name='us-east-1')
        response = ssm.get_parameter(Name='/pqai/DATABASE_URL', WithDecryption=True)
        db_url = response['Parameter']['Value']
    except Exception as e:
        print(f"Failed to fetch credentials from AWS SSM: {e}")
        return

    print("Connecting to live database...")
    try:
        with psycopg.connect(db_url) as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                print("\n--- Live Database Preflight Counts ---")

                tables = ['papers', 'authors', 'categories', 'paper_authors', 'paper_categories', 'documents']
                for t in tables:
                    cur.execute(f"SELECT count(*) FROM {t}")
                    print(f"{t}: {cur.fetchone()['count']}")

                cur.execute("SELECT count(*) FROM chunks WHERE paper_id IS NOT NULL")
                print(f"chunks (scientific): {cur.fetchone()['count']}")
                cur.execute("SELECT count(*) FROM chunks WHERE document_id IS NOT NULL")
                print(f"chunks (personal): {cur.fetchone()['count']}")

                cur.execute("SELECT count(*) FROM chunk_embeddings ce JOIN chunks c ON ce.chunk_id = c.id WHERE c.paper_id IS NOT NULL")
                print(f"chunk_embeddings (scientific): {cur.fetchone()['count']}")
                cur.execute("SELECT count(*) FROM chunk_embeddings ce JOIN chunks c ON ce.chunk_id = c.id WHERE c.document_id IS NOT NULL")
                print(f"chunk_embeddings (personal): {cur.fetchone()['count']}")

                # 6. Null or duplicate arXiv identifiers
                cur.execute("SELECT count(*) FROM papers WHERE arxiv_id IS NULL")
                print(f"papers with null arxiv_id: {cur.fetchone()['count']}")
                cur.execute("SELECT arxiv_id, count(*) FROM papers GROUP BY arxiv_id HAVING count(*) > 1")
                dupes = cur.fetchall()
                print(f"papers with duplicate arxiv_id: {len(dupes)}")

                # 7. Chunks without valid paper/document references
                cur.execute("SELECT count(*) FROM chunks WHERE paper_id IS NULL AND document_id IS NULL")
                print(f"orphaned chunks: {cur.fetchone()['count']}")

                # 8. Scientific chunks missing embeddings
                cur.execute("SELECT count(*) FROM chunks c LEFT JOIN chunk_embeddings ce ON c.id = ce.chunk_id WHERE c.paper_id IS NOT NULL AND ce.id IS NULL")
                print(f"scientific chunks missing embeddings: {cur.fetchone()['count']}")

                # 9. Embeddings with unexpected dimensions or model metadata
                cur.execute("SELECT embedding_model, model_version, dimensions, count(*) FROM chunk_embeddings GROUP BY 1, 2, 3")
                print("Vector schemas:")
                for row in cur.fetchall():
                    print(f"  Model {row['embedding_model']}, Version {row['model_version']}, Dimensions {row['dimensions']} -> count: {row['count']}")

                # 10. Papers missing important metadata
                cur.execute("SELECT count(*) FROM papers WHERE title IS NULL OR abstract IS NULL OR title = '' OR abstract = ''")
                print(f"papers missing title or abstract: {cur.fetchone()['count']}")

    except Exception as e:
        print(f"Database connection or query failed: {e}")

if __name__ == '__main__':
    main()
