import os
import sys
import unittest
import tempfile
import fitz  # PyMuPDF
import psycopg
from dotenv import load_dotenv
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ingestion.document_parser import PDFParser
from ingestion.document_models import DocumentIngestionResult
from ingestion.document_ingestion import DocumentIngestionService

class TestE2Ingestion(unittest.TestCase):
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
        self.temp_dir = tempfile.TemporaryDirectory()
        
        # Setup valid mock collection
        with self.conn.cursor() as cur:
            cur.execute("INSERT INTO users (username) VALUES ('e2_test_user') RETURNING id")
            self.user_id = cur.fetchone()[0]
            cur.execute("INSERT INTO collections (user_id, name) VALUES (%s, 'e2_test_collection') RETURNING id", (self.user_id,))
            self.collection_id = cur.fetchone()[0]

            cur.execute("INSERT INTO collections (user_id, name) VALUES (%s, 'e2_test_collection_2') RETURNING id", (self.user_id,))
            self.collection2_id = cur.fetchone()[0]
            
        self.service = DocumentIngestionService(self.conn)
        self.parser = PDFParser()

    def tearDown(self):
        self.conn.execute("ROLLBACK")
        self.temp_dir.cleanup()

    def _create_pdf(self, filename: str, texts: list, encrypt=False) -> str:
        filepath = os.path.join(self.temp_dir.name, filename)
        doc = fitz.open()
        for text in texts:
            page = doc.new_page()
            if text:
                page.insert_text((50, 50), text)
                
        if encrypt:
            doc.save(filepath, encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="secret")
        else:
            doc.save(filepath)
        doc.close()
        return filepath

    def _create_invalid_file(self, filename: str, content: bytes) -> str:
        filepath = os.path.join(self.temp_dir.name, filename)
        with open(filepath, 'wb') as f:
            f.write(content)
        return filepath

    def test_1_to_4_valid_pdf_extraction(self):
        # 1. Valid PDF succeeds
        # 2. Page count is correct
        # 3. Page numbers preserved
        # 4. Extracted text correct
        filepath = self._create_pdf("valid.pdf", ["Page 1 text", "Page 2 text"])
        res = self.service.ingest_pdf(filepath, self.collection_id)
        
        self.assertTrue(res.success)
        self.assertEqual(res.page_count, 2)
        self.assertEqual(len(res.pages), 2)
        self.assertEqual(res.pages[0].page_number, 1)
        self.assertEqual(res.pages[0].text, "Page 1 text")
        self.assertEqual(res.pages[1].page_number, 2)
        self.assertEqual(res.pages[1].text, "Page 2 text")

    def test_5_to_8_hashing_behavior(self):
        # 5. SHA-256 correct / 6. same content -> same hash
        filepath = self._create_pdf("hash1.pdf", ["Hash test"])
        hash1 = self.parser.get_content_hash(filepath)
    
        import shutil
        filepath_dup = os.path.join(self.temp_dir.name, "hash_dup.pdf")
        shutil.copy(filepath, filepath_dup)
        hash2 = self.parser.get_content_hash(filepath_dup)
        self.assertEqual(hash1, hash2)

        # 7. renamed file -> same hash
        renamed_path = os.path.join(self.temp_dir.name, "hash1_renamed.pdf")
        os.replace(filepath, renamed_path)
        hash3 = self.parser.get_content_hash(renamed_path)
        self.assertEqual(hash1, hash3)

        # 8. different content -> different hash
        filepath_diff = self._create_pdf("hash_diff.pdf", ["Hash test different"])
        hash4 = self.parser.get_content_hash(filepath_diff)
        self.assertNotEqual(hash1, hash4)

    def test_9_to_11_invalid_files(self):
        # 9. empty file rejected
        empty_path = self._create_invalid_file("empty.pdf", b"")
        res_empty = self.service.ingest_pdf(empty_path, self.collection_id)
        self.assertFalse(res_empty.success)
        self.assertIn("empty", res_empty.error_message.lower())

        # 10. non-PDF rejected
        txt_path = self._create_invalid_file("test.txt", b"Hello")
        res_txt = self.service.ingest_pdf(txt_path, self.collection_id)
        self.assertFalse(res_txt.success)
        self.assertIn("extension", res_txt.error_message.lower())

        # 11. corrupt PDF rejected
        corrupt_path = self._create_invalid_file("corrupt.pdf", b"Not a PDF header")
        res_corrupt = self.service.ingest_pdf(corrupt_path, self.collection_id)
        self.assertFalse(res_corrupt.success)
        self.assertIn("corrupt", res_corrupt.error_message.lower())

    def test_12_encrypted_pdf(self):
        # 12. encrypted PDF handled
        filepath = self._create_pdf("encrypted.pdf", ["Secret"], encrypt=True)
        res = self.service.ingest_pdf(filepath, self.collection_id)
        self.assertFalse(res.success)
        self.assertIn("encrypted", res.error_message.lower())

    def test_13_zero_page_or_empty_extraction(self):
        # 13. zero-page or empty text PDF handled
        filepath = self._create_pdf("empty_text.pdf", ["   ", ""]) # Whitespace only
        res = self.service.ingest_pdf(filepath, self.collection_id)
        self.assertFalse(res.success)
        self.assertIn("no extractable text", res.error_message.lower())

    def test_14_to_16_duplicate_policies(self):
        filepath = self._create_pdf("dup_test.pdf", ["Same content"])
        res1 = self.service.ingest_pdf(filepath, self.collection_id)
        self.assertTrue(res1.success)
    
        # 14. duplicate within same collection rejected
        res2 = self.service.ingest_pdf(filepath, self.collection_id)
        self.assertFalse(res2.success)
        self.assertIn("duplicate", res2.error_message.lower())
    
        # 15. same content in another collection allowed
        res3 = self.service.ingest_pdf(filepath, self.collection2_id)
        self.assertTrue(res3.success)
    
        # 16. same filename with different content allowed
        diff_path = self._create_invalid_file("dup_test.pdf", b"Diff but invalid")
        # To make it valid:
        diff_path_valid = self._create_pdf("dup_test_2.pdf", ["Different content"])
        os.replace(diff_path_valid, os.path.join(self.temp_dir.name, "dup_test.pdf"))
        # Using the same filename "dup_test.pdf" in a subfolder to bypass OS conflict
        sub_dir = os.path.join(self.temp_dir.name, "sub")
        os.mkdir(sub_dir)
        sub_path = self._create_pdf("dup_test.pdf", ["Different content"],)
        os.rename(sub_path, os.path.join(sub_dir, "dup_test.pdf"))

        res4 = self.service.ingest_pdf(os.path.join(sub_dir, "dup_test.pdf"), self.collection_id)
        self.assertTrue(res4.success)

    def test_17_missing_collection(self):
        # 17. missing collection rejected
        filepath = self._create_pdf("col_test.pdf", ["Valid"])
        res = self.service.ingest_pdf(filepath, '00000000-0000-0000-0000-000000000000')
        self.assertFalse(res.success)
        self.assertIn("collection does not exist", res.error_message.lower())

    def test_18_to_21_integrated_pipeline_database_safety(self):
        # 18. failed extraction leaves no document record
        corrupt_path = self._create_invalid_file("bad.pdf", b"Not a PDF")
        res = self.service.ingest_pdf(corrupt_path, self.collection_id)
        
        with self.conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM documents WHERE filename = 'bad.pdf'")
            self.assertEqual(cur.fetchone()[0], 0)

        # 19. successful extraction creates correct documents metadata
        valid_path = self._create_pdf("good.pdf", ["Success"])
        res2 = self.service.ingest_pdf(valid_path, self.collection_id)
        self.assertTrue(res2.success)
        
        with self.conn.cursor() as cur:
            cur.execute("SELECT filename FROM documents WHERE id = %s", (res2.document_id,))
            self.assertEqual(cur.fetchone()[0], "good.pdf")

            # 20. Integrated pipeline (E2+E3) creates chunks successfully
            cur.execute("SELECT count(*) FROM chunks WHERE document_id = %s", (res2.document_id,))
            self.assertGreater(cur.fetchone()[0], 0)

            # 21. scientific corpus untouched
            cur.execute("SELECT count(*) FROM papers")
            self.assertGreaterEqual(cur.fetchone()[0], 195)
