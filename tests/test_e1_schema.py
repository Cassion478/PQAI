import unittest
import psycopg
import os
from dotenv import load_dotenv

class TestE1Schema(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        load_dotenv()
        pw = os.getenv("DB_PASSWORD", "")
        cls.conn = psycopg.connect(f"dbname=paperquery_db user=postgres password={pw} host=localhost port=5432")
        cls.conn.autocommit = False  # We'll rollback any test inserts

    @classmethod
    def tearDownClass(cls):
        cls.conn.rollback()
        cls.conn.close()

    def setUp(self):
        # Start a transaction for each test
        self.conn.execute("BEGIN")

    def tearDown(self):
        self.conn.execute("ROLLBACK")

    def test_tables_exist(self):
        """Test that users, collections, and documents tables exist."""
        with self.conn.cursor() as cur:
            tables = ['users', 'collections', 'documents']
            for table in tables:
                cur.execute(
                    "SELECT EXISTS (SELECT FROM information_schema.tables WHERE table_name = %s)", 
                    (table,)
                )
                self.assertTrue(cur.fetchone()[0], f"Table {table} does not exist.")

    def test_chunks_columns(self):
        """Test that chunks.document_id exists and chunks.paper_id is nullable."""
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT column_name, is_nullable FROM information_schema.columns WHERE table_name = 'chunks' AND column_name IN ('paper_id', 'document_id')"
            )
            cols = {row[0]: row[1] for row in cur.fetchall()}
            self.assertIn('document_id', cols)
            self.assertIn('paper_id', cols)
            self.assertEqual(cols['paper_id'], 'YES', "paper_id should be nullable.")
            self.assertEqual(cols['document_id'], 'YES', "document_id should be nullable.")

    def test_xor_constraint(self):
        """Test that a chunk cannot have both or neither paper_id and document_id."""
        with self.conn.cursor() as cur:
            # Insert a dummy paper
            cur.execute("INSERT INTO papers (arxiv_id, title, abstract) VALUES ('test_arxiv', 'Test Title', 'Test Abstract') RETURNING id")
            paper_id = cur.fetchone()[0]

            # Insert dummy user, collection, document
            cur.execute("INSERT INTO users (username) VALUES ('test_user') RETURNING id")
            user_id = cur.fetchone()[0]

            cur.execute("INSERT INTO collections (user_id, name) VALUES (%s, 'test_collection') RETURNING id", (user_id,))
            collection_id = cur.fetchone()[0]

            cur.execute(
                "INSERT INTO documents (collection_id, filepath, filename, content_hash, status) VALUES (%s, 'path/file.pdf', 'file.pdf', 'testhash', 'READY') RETURNING id",
                (collection_id,)
            )
            document_id = cur.fetchone()[0]

            # 8. Scientific chunk (paper_id = X, document_id = NULL)
            try:
                cur.execute("INSERT INTO chunks (paper_id, document_id, chunk_index, content, chunking_strategy) VALUES (%s, NULL, 0, 'content', 'test')", (paper_id,))
            except Exception as e:
                self.fail(f"Failed to insert valid scientific chunk: {e}")
            
            # 9. Personal chunk (paper_id = NULL, document_id = X)
            try:
                cur.execute("INSERT INTO chunks (paper_id, document_id, chunk_index, content, chunking_strategy) VALUES (NULL, %s, 1, 'content', 'test')", (document_id,))
            except Exception as e:
                self.fail(f"Failed to insert valid personal chunk: {e}")

            # 10. Both (paper_id = X, document_id = Y) -> should fail
            with self.assertRaises(psycopg.Error):
                with self.conn.transaction():
                    cur.execute("INSERT INTO chunks (paper_id, document_id, chunk_index, content, chunking_strategy) VALUES (%s, %s, 2, 'content', 'test')", (paper_id, document_id))
            
            # 11. Neither (paper_id = NULL, document_id = NULL) -> should fail
            with self.assertRaises(psycopg.Error):
                with self.conn.transaction():
                    cur.execute("INSERT INTO chunks (paper_id, document_id, chunk_index, content, chunking_strategy) VALUES (NULL, NULL, 3, 'content', 'test')")

    def test_foreign_keys(self):
        """Test collections reference valid users and documents reference valid collections."""
        with self.conn.cursor() as cur:
            # 12. Collections reference valid users
            with self.assertRaises(psycopg.Error):
                with self.conn.transaction():
                    # Fake user_id
                    cur.execute("INSERT INTO collections (user_id, name) VALUES ('00000000-0000-0000-0000-000000000000', 'test')")

            # 13. Documents reference valid collections
            with self.assertRaises(psycopg.Error):
                with self.conn.transaction():
                    # Fake collection_id
                    cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status) VALUES ('00000000-0000-0000-0000-000000000000', 'path', 'name', 'hash', 'READY')")

    def test_deletion_behavior(self):
        """Test appropriate deletion behavior works (ON DELETE CASCADE)."""
        with self.conn.cursor() as cur:
            # Insert hierarchy
            cur.execute("INSERT INTO users (username) VALUES ('test_user_del') RETURNING id")
            user_id = cur.fetchone()[0]

            cur.execute("INSERT INTO collections (user_id, name) VALUES (%s, 'test_col') RETURNING id", (user_id,))
            collection_id = cur.fetchone()[0]

            cur.execute(
                "INSERT INTO documents (collection_id, filepath, filename, content_hash, status) VALUES (%s, 'path', 'file', 'hash', 'READY') RETURNING id",
                (collection_id,)
            )
            document_id = cur.fetchone()[0]

            cur.execute(
                "INSERT INTO chunks (document_id, chunk_index, content, chunking_strategy) VALUES (%s, 0, 'test', 'test') RETURNING id",
                (document_id,)
            )
            chunk_id = cur.fetchone()[0]

            # Delete user
            cur.execute("DELETE FROM users WHERE id = %s", (user_id,))
            
            # Verify cascade deletion
            cur.execute("SELECT count(*) FROM chunks WHERE id = %s", (chunk_id,))
            self.assertEqual(cur.fetchone()[0], 0, "Chunk should have been deleted on user deletion.")

    def test_data_preservation(self):
        """Verify baseline data counts to ensure scientific corpus was untouched."""
        with self.conn.cursor() as cur:
            # Note: We rollback after every test, so these counts reflect the actual DB state
            # plus any uncommitted inserts from OTHER tests, but since we use transactions
            # per test, it should be clean.
            cur.execute("SELECT count(*) FROM papers")
            self.assertGreaterEqual(cur.fetchone()[0], 195)

            cur.execute("SELECT count(*) FROM chunks WHERE paper_id IS NOT NULL")
            self.assertGreaterEqual(cur.fetchone()[0], 351)

if __name__ == '__main__':
    unittest.main()
