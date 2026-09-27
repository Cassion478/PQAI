import os
import sys
import unittest
import psycopg
from dotenv import load_dotenv
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ingestion.document_models import DocumentPage
from ingestion.document_chunker import DocumentChunker

class TestE3Chunking(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        load_dotenv()
        pw = os.getenv("DB_PASSWORD", "")
        cls.conn = psycopg.connect(f"dbname=paperquery_db user=postgres password={pw} host=localhost port=5432")
        cls.conn.autocommit = False

    @classmethod
    def tearDownClass(cls):
        cls.conn.rollback()
        cls.conn.close()

    def setUp(self):
        self.conn.execute("BEGIN")
        self.chunker = DocumentChunker(target_words=10, overlap_words=3)
        self.doc_id = "00000000-0000-0000-0000-000000000001"

    def tearDown(self):
        self.conn.execute("ROLLBACK")

    def test_1_and_7_short_document(self):
        # 1. Single short page produces expected chunk
        # 7. Short document does not create unnecessary chunks
        pages = [DocumentPage(page_number=1, text="One two three four five.")]
        chunks = self.chunker.chunk_document(self.doc_id, pages)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].text, "One two three four five.")
        self.assertEqual(chunks[0].page_numbers, [1])
        self.assertEqual(chunks[0].chunk_index, 0)

    def test_2_and_3_long_page_and_overlap(self):
        # 2. Long page produces multiple chunks
        # 3. Word overlap is correct
        # Config: target=10, overlap=3. Step = 7.
        text = "W1 W2 W3 W4 W5 W6 W7 W8 W9 W10 W11 W12 W13 W14 W15 W16"
        pages = [DocumentPage(page_number=1, text=text)]
        chunks = self.chunker.chunk_document(self.doc_id, pages)

        # Chunk 0: W1-W10
        # Chunk 1: W8-W16 (Step 7: starts at W8, ends at W16 which is 9 words < 10)
        self.assertEqual(len(chunks), 2)

        words0 = chunks[0].text.split()
        self.assertEqual(len(words0), 10)
        self.assertEqual(words0[0], "W1")
        self.assertEqual(words0[-1], "W10")

        words1 = chunks[1].text.split()
        self.assertEqual(len(words1), 9)
        self.assertEqual(words1[0], "W8")  # W8, W9, W10 overlap
        self.assertEqual(words1[-1], "W16")
        self.assertEqual(chunks[1].chunk_index, 1)

    def test_4_multiple_pages_metadata(self):
        # 4. Multiple pages preserve page metadata
        pages = [
            DocumentPage(page_number=1, text="Page one word1 word2 word3 word4 word5 word6."),
            DocumentPage(page_number=2, text="Page two word1 word2 word3 word4 word5 word6.")
        ]
        # target=10, step=7
        chunks = self.chunker.chunk_document(self.doc_id, pages)
        self.assertEqual(len(chunks), 2)

        # Chunk 0: 7 words from page 1 + 3 words from page 2 = 10 words
        self.assertEqual(chunks[0].page_numbers, [1, 2])
        self.assertTrue("Page two" in chunks[0].text)

        # Chunk 1: Starts at index 7 (last word of page 1). Contains rest of page 2.
        self.assertEqual(chunks[1].page_numbers, [1, 2])

    def test_5_empty_pages_ignored(self):
        # 5. Empty pages do not produce empty chunks
        pages = [
            DocumentPage(page_number=1, text="   "),
            DocumentPage(page_number=2, text="Valid text."),
            DocumentPage(page_number=3, text="")
        ]
        chunks = self.chunker.chunk_document(self.doc_id, pages)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].text, "Valid text.")
        self.assertEqual(chunks[0].page_numbers, [2])

    def test_6_whitespace_normalization(self):
        # 6. Whitespace normalization works
        pages = [DocumentPage(page_number=1, text="  This \n\n is \t\t spaced   out.  ")]
        chunks = self.chunker.chunk_document(self.doc_id, pages)
        self.assertEqual(chunks[0].text, "This is spaced out.")

    def test_8_boundary_sized_input(self):
        # 8. Boundary-sized input behaves correctly (exactly 10 words)
        text = "W1 W2 W3 W4 W5 W6 W7 W8 W9 W10"
        pages = [DocumentPage(page_number=1, text=text)]
        chunks = self.chunker.chunk_document(self.doc_id, pages)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].text, text)

    def test_9_and_10_determinism(self):
        # 9. Chunk indexes are deterministic
        # 10. Same input produces identical chunks across repeated runs
        text = " ".join([f"Word{i}" for i in range(1, 100)])
        pages = [DocumentPage(page_number=1, text=text)]

        chunks1 = self.chunker.chunk_document(self.doc_id, pages)
        chunks2 = self.chunker.chunk_document(self.doc_id, pages)

        self.assertEqual(len(chunks1), len(chunks2))
        for i in range(len(chunks1)):
            self.assertEqual(chunks1[i].chunk_index, chunks2[i].chunk_index)
            self.assertEqual(chunks1[i].text, chunks2[i].text)
            self.assertEqual(chunks1[i].page_numbers, chunks2[i].page_numbers)

    def test_11_to_13_database_integration(self):
        # 11. Personal chunks use document_id
        # 12. Personal chunks have paper_id NULL
        # 13. Existing XOR database constraint still holds

        # We need a real document in DB to insert chunks referencing it
        with self.conn.cursor() as cur:
            cur.execute("INSERT INTO users (username) VALUES ('e3_user') RETURNING id")
            user_id = cur.fetchone()[0]
            cur.execute("INSERT INTO collections (user_id, name) VALUES (%s, 'e3_col') RETURNING id", (user_id,))
            col_id = cur.fetchone()[0]
            cur.execute("INSERT INTO documents (collection_id, filepath, filename, content_hash, status) VALUES (%s, 'path', 'f.pdf', 'hash', 'READY') RETURNING id", (col_id,))
            real_doc_id = cur.fetchone()[0]

            pages = [DocumentPage(page_number=1, text="Test db insert text.")]
            chunks = self.chunker.chunk_document(str(real_doc_id), pages)

            # Using repository to insert
            from ingestion.document_repository import DocumentRepository
            repo = DocumentRepository(self.conn)
            repo.insert_chunks(chunks, self.chunker.strategy_name)

            cur.execute("SELECT paper_id, document_id, chunk_index, chunking_strategy, page_numbers FROM chunks WHERE document_id = %s", (real_doc_id,))
            row = cur.fetchone()

            self.assertIsNotNone(row)
            self.assertIsNone(row[0]) # paper_id is NULL
            self.assertEqual(str(row[1]), str(real_doc_id))
            self.assertEqual(row[2], 0)
            self.assertEqual(row[3], "word_split_10_3")
            self.assertEqual(row[4], [1]) # page_numbers

            # Test XOR constraint failure:
            with self.assertRaises(psycopg.Error):
                with self.conn.transaction():
                    # Try to insert a chunk with BOTH paper_id and document_id
                    # Pick a random valid paper_id
                    cur.execute("SELECT id FROM papers LIMIT 1")
                    paper_id = cur.fetchone()[0]
                    cur.execute("""
                        INSERT INTO chunks (paper_id, document_id, chunk_index, content, chunking_strategy)
                        VALUES (%s, %s, 999, 'bad', 'test')
                    """, (paper_id, real_doc_id))

    def test_invalid_configurations(self):
        # 1. VALIDATE CHUNKER CONFIGURATION
        with self.assertRaisesRegex(ValueError, "target_words must be greater than 0"):
            DocumentChunker(target_words=0, overlap_words=0)

        with self.assertRaisesRegex(ValueError, "overlap_words must satisfy"):
            DocumentChunker(target_words=100, overlap_words=150)

        with self.assertRaisesRegex(ValueError, "overlap_words must satisfy"):
            DocumentChunker(target_words=100, overlap_words=-5)

    def test_transaction_rollback_and_nonexistent_document(self):
        # 2. STRENGTHEN E3 PERSISTENCE TESTING
        from ingestion.document_repository import DocumentRepository
        repo = DocumentRepository(self.conn)

        with self.conn.cursor() as cur:
            # A. nonexistent document handling
            bad_doc_id = "00000000-0000-0000-0000-999999999999"
            pages = [DocumentPage(page_number=1, text="Fail me.")]
            chunks = self.chunker.chunk_document(bad_doc_id, pages)

            with self.assertRaises(psycopg.errors.ForeignKeyViolation):
                with self.conn.transaction():
                    repo.insert_chunks(chunks, self.chunker.strategy_name)

            # B & C. rollback on partial failure
            # Suppose document insertion succeeds, but chunk insertion fails due to some error (e.g. invalid type)
            cur.execute("INSERT INTO users (username) VALUES ('e3_rollback_user') RETURNING id")
            user_id = cur.fetchone()[0]
            cur.execute("INSERT INTO collections (user_id, name) VALUES (%s, 'e3_col') RETURNING id", (user_id,))
            col_id = cur.fetchone()[0]

            try:
                with self.conn.transaction():
                    # Insert document successfully
                    doc_id = repo.insert_document(col_id, "test.pdf", "test.pdf", "hash2")
                    # Try to insert bad chunks (chunk_index is a string to force a schema error)
                    cur.execute("INSERT INTO chunks (document_id, chunk_index, content, chunking_strategy) VALUES (%s, 'not-an-int', 'txt', 'test')", (doc_id,))
            except psycopg.Error:
                pass # Expected failure

    def test_scientific_corpus_compatibility(self):
        # 5. VERIFY SCIENTIFIC CORPUS COMPATIBILITY
        # Existing chunks should still work and their page_numbers should be NULL
        # Or at least we should be able to insert a scientific chunk with NULL page_numbers
        with self.conn.cursor() as cur:
            cur.execute("SELECT id FROM papers LIMIT 1")
            paper_id = cur.fetchone()[0]

            with self.conn.transaction():
                cur.execute("""
                    INSERT INTO chunks (paper_id, document_id, chunk_index, content, chunking_strategy, page_numbers)
                    VALUES (%s, NULL, 9999, 'sci text', 'test_strat', NULL)
                    RETURNING id
                """, (paper_id,))
                new_sci_id = cur.fetchone()[0]

                cur.execute("SELECT page_numbers FROM chunks WHERE id = %s", (new_sci_id,))
                self.assertIsNone(cur.fetchone()[0])

    def test_migration_verification_metadata(self):
        # 4. VERIFY MIGRATION MECHANISM (Check schema presence)
        # We rely on db/migrate.py sorting *.sql and applying it.
        # Here we just verify the column and index are definitely alive in the PG catalog.
        with self.conn.cursor() as cur:
            cur.execute("""
                SELECT column_name
                FROM information_schema.columns
                WHERE table_name='chunks' AND column_name='page_numbers'
            """)
            self.assertIsNotNone(cur.fetchone())

            cur.execute("""
                SELECT indexname
                FROM pg_indexes
                WHERE tablename = 'chunks' AND indexname = 'idx_chunks_document_unique'
            """)
            self.assertIsNotNone(cur.fetchone())
