import os
import sys
import psycopg
from pathlib import Path
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

def get_connection():
    load_dotenv()
    db_user = os.getenv("DB_USER", "postgres")
    db_password = os.getenv("DB_PASSWORD", "")
    db_host = os.getenv("DB_HOST", "localhost")
    db_port = os.getenv("DB_PORT", "5432")
    db_name = os.getenv("DB_NAME", "paperquery_db")
    conn_info = f"dbname={db_name} user={db_user} password={db_password} host={db_host} port={db_port}"
    return psycopg.connect(conn_info)

def run_synthetic_tests():
    print("Starting synthetic schema tests...")
    conn = get_connection()
    try:
        # Start a transaction that we will unconditionally rollback at the end
        with conn.transaction():
            cur = conn.cursor()
            
            print("Verifying schema initialization...")
            cur.execute("SELECT EXISTS (SELECT FROM information_schema.tables WHERE table_name = 'categories')")
            if not cur.fetchone()[0]:
                print("FAIL: Schema is not initialized. Running migrations automatically...")
                # Fallback to run migrations if the environment failed to do so
                from db.migrate import run_migrations
                run_migrations()
                
                # Re-verify
                cur.execute("SELECT EXISTS (SELECT FROM information_schema.tables WHERE table_name = 'categories')")
                if not cur.fetchone()[0]:
                    raise RuntimeError("Database schema failed to initialize.")

            cur.execute("SELECT column_name, data_type FROM information_schema.columns WHERE table_name = 'categories'")
            columns = {row[0]: row[1] for row in cur.fetchall()}
            assert columns.get('id') == 'character varying', f"Unexpected 'id' type: {columns.get('id')}"
            assert columns.get('description') == 'text', f"Unexpected 'description' type: {columns.get('description')}"

            # 1. Insert Categories
            print("Testing: Inserting Categories...")
            cur.execute("INSERT INTO categories (id, description) VALUES (%s, %s)", ('cs.AI', 'Artificial Intelligence'))
            cur.execute("INSERT INTO categories (id, description) VALUES (%s, %s)", ('cs.DB', 'Databases'))
            
            # 2. Insert Authors
            print("Testing: Inserting Authors...")
            cur.execute("INSERT INTO authors (name) VALUES (%s) RETURNING id", ('Alan Turing',))
            author1_id = cur.fetchone()[0]
            cur.execute("INSERT INTO authors (name) VALUES (%s) RETURNING id", ('Edgar F. Codd',))
            author2_id = cur.fetchone()[0]
            
            # Test Author Duplicate constraint
            try:
                with conn.transaction(): # Nested transaction / savepoint
                    cur.execute("INSERT INTO authors (name) VALUES (%s)", ('Alan Turing',))
                print("FAIL: Expected duplicate author insert to fail!")
                sys.exit(1)
            except psycopg.IntegrityError:
                print("PASS: Duplicate author rejected.")

            # 3. Insert Papers
            print("Testing: Inserting Papers...")
            cur.execute("INSERT INTO papers (arxiv_id, title, abstract) VALUES (%s, %s, %s) RETURNING id", 
                        ('1234.5678', 'Synthetic Paper A', 'Abstract A'))
            paper1_id = cur.fetchone()[0]
            cur.execute("INSERT INTO papers (arxiv_id, title, abstract) VALUES (%s, %s, %s) RETURNING id", 
                        ('9876.5432', 'Synthetic Paper B', 'Abstract B'))
            paper2_id = cur.fetchone()[0]

            # 4. Junctions
            print("Testing: Inserting Junctions...")
            cur.execute("INSERT INTO paper_authors (paper_id, author_id, author_order) VALUES (%s, %s, %s)", (paper1_id, author1_id, 1))
            cur.execute("INSERT INTO paper_authors (paper_id, author_id, author_order) VALUES (%s, %s, %s)", (paper2_id, author2_id, 1))
            
            cur.execute("INSERT INTO paper_categories (paper_id, category_id, is_primary) VALUES (%s, %s, %s)", (paper1_id, 'cs.AI', True))
            cur.execute("INSERT INTO paper_categories (paper_id, category_id, is_primary) VALUES (%s, %s, %s)", (paper2_id, 'cs.DB', True))

            # 5. Chunks
            print("Testing: Inserting Chunks...")
            cur.execute("INSERT INTO chunks (paper_id, chunk_index, content, chunking_strategy) VALUES (%s, %s, %s, %s) RETURNING id",
                        (paper1_id, 0, 'This is chunk 0 of paper A.', 'fixed_1000'))
            chunk1_id = cur.fetchone()[0]
            
            # Test Chunk Unique constraint
            try:
                with conn.transaction():
                    cur.execute("INSERT INTO chunks (paper_id, chunk_index, content, chunking_strategy) VALUES (%s, %s, %s, %s)",
                                (paper1_id, 0, 'Duplicate index!', 'fixed_1000'))
                print("FAIL: Expected duplicate chunk insert to fail!")
                sys.exit(1)
            except psycopg.IntegrityError:
                print("PASS: Duplicate chunk index/strategy rejected.")

            # 6. Chunk Embeddings (Testing Vector Constraint)
            print("Testing: Inserting Embeddings...")
            cur.execute("""
                INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding) 
                VALUES (%s, %s, %s, %s, %s)
            """, (chunk1_id, 'test_model', 'v1', 3, '[0.1, 0.2, 0.3]'))
            
            # Test invalid dimension enforcement
            try:
                with conn.transaction():
                    cur.execute("""
                        INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding) 
                        VALUES (%s, %s, %s, %s, %s)
                    """, (chunk1_id, 'test_model2', 'v1', 3, '[0.1, 0.2]'))
                print("FAIL: Expected embedding dimension mismatch to fail!")
                sys.exit(1)
            except psycopg.IntegrityError:
                print("PASS: Invalid embedding dimension rejected.")

            # Test UNIQUE(chunk_id, embedding_model, model_version) constraint
            try:
                with conn.transaction():
                    cur.execute("""
                        INSERT INTO chunk_embeddings (chunk_id, embedding_model, model_version, dimensions, embedding) 
                        VALUES (%s, %s, %s, %s, %s)
                    """, (chunk1_id, 'test_model', 'v1', 3, '[0.9, 0.8, 0.7]'))
                print("FAIL: Expected duplicate embedding identity to fail!")
                sys.exit(1)
            except psycopg.IntegrityError:
                print("PASS: Duplicate embedding identity rejected.")

            # 7. Datasets & Dataset Papers
            print("Testing: Inserting Datasets and Scopes...")
            cur.execute("INSERT INTO datasets (name, version) VALUES (%s, %s) RETURNING id", ('Test Dataset', '1.0'))
            dataset_id = cur.fetchone()[0]
            cur.execute("INSERT INTO dataset_papers (dataset_id, paper_id) VALUES (%s, %s)", (dataset_id, paper1_id))
            cur.execute("INSERT INTO dataset_papers (dataset_id, paper_id) VALUES (%s, %s)", (dataset_id, paper2_id))

            # 8. Experiments & Query Logs
            print("Testing: Inserting Experiments and Query Logs...")
            cur.execute("INSERT INTO experiments (dataset_id, name) VALUES (%s, %s) RETURNING id", (dataset_id, 'Test Experiment'))
            experiment_id = cur.fetchone()[0]
            cur.execute("INSERT INTO query_logs (experiment_id, query_text) VALUES (%s, %s)", (experiment_id, 'What is AI?'))
            cur.execute("INSERT INTO query_logs (query_text) VALUES (%s)", ('This is a normal operational query without an experiment.',))

            # 9. Test CASCADE / RESTRICT
            print("Testing: Foreign Key CASCADE & RESTRICT behaviors...")
            try:
                with conn.transaction():
                    cur.execute("DELETE FROM categories WHERE id = 'cs.AI'")
                print("FAIL: Expected deleting category mapped to paper to fail (RESTRICT)!")
                sys.exit(1)
            except psycopg.IntegrityError:
                print("PASS: Category deletion restricted.")
                
            try:
                with conn.transaction():
                    cur.execute("DELETE FROM authors WHERE id = %s", (author1_id,))
                print("FAIL: Expected deleting author mapped to paper to fail (RESTRICT)!")
                sys.exit(1)
            except psycopg.IntegrityError:
                print("PASS: Author deletion restricted.")
                
            # Cascade test: Deleting paper should delete its chunks, embeddings, and dataset mappings
            cur.execute("DELETE FROM papers WHERE id = %s", (paper1_id,))
            cur.execute("SELECT COUNT(*) FROM chunks WHERE paper_id = %s", (paper1_id,))
            if cur.fetchone()[0] != 0:
                print("FAIL: Chunks were not deleted on CASCADE.")
                sys.exit(1)
            cur.execute("SELECT COUNT(*) FROM dataset_papers WHERE paper_id = %s", (paper1_id,))
            if cur.fetchone()[0] != 0:
                print("FAIL: Dataset mappings were not deleted on CASCADE.")
                sys.exit(1)
            print("PASS: Deleting paper cascaded successfully.")

            print("All synthetic tests completed successfully!")
            
            # Explicit rollback to keep database clean
            raise Exception("TRIGGER_ROLLBACK")
            
    except Exception as e:
        if str(e) == "TRIGGER_ROLLBACK":
            print("Rolling back transaction to leave database clean.")
        else:
            print(f"UNEXPECTED ERROR: {e}")
            sys.exit(1)
    finally:
        conn.close()

if __name__ == "__main__":
    run_synthetic_tests()
