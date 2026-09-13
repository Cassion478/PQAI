import unittest
from generation.rag_service import CitationValidator
from generation.context_builder import ContextBuilder
from unittest.mock import MagicMock
from api.schemas import SearchResultItem, SourceItem

class TestCitations(unittest.TestCase):
    def test_filter_invalid_citations(self):
        text = "Fact 1 [1]. Fact 2 [2]. Fake fact [3]."
        cleaned = CitationValidator.filter_invalid_citations(text, 2)
        self.assertEqual(cleaned, "Fact 1 [1]. Fact 2 [2]. Fake fact .")

        text2 = "All valid [1][2]."
        self.assertEqual(CitationValidator.filter_invalid_citations(text2, 2), text2)

        text3 = "Out of bounds [999]."
        self.assertEqual(CitationValidator.filter_invalid_citations(text3, 5), "Out of bounds .")

    def test_stream_filter(self):
        # Simulate a stream where a citation is broken across chunks
        chunks = ["Fact ", "[", "1", "]", " is true. Fact ", "[9", "9", "] is false."]

        filtered_chunks = list(CitationValidator.stream_filter(chunks, 5))
        reconstructed = "".join(filtered_chunks)

        self.assertEqual(reconstructed, "Fact [1] is true. Fact  is false.")

    def test_stream_filter_edge_cases(self):
        # Starts with citation
        chunks = ["[1] test ", "[2] test ", "[3]"]
        self.assertEqual("".join(CitationValidator.stream_filter(chunks, 2)), "[1] test [2] test ")

    def test_context_builder_budget_and_numbering(self):
        conn = MagicMock()
        # Setup mock db response
        cur = MagicMock()
        cur.fetchall.return_value = [
            ("chunk1", 0, "arxiv1", "Title 1"),
            ("chunk2", 1, "arxiv2", "Title 2"),
            ("chunk3", 0, "arxiv3", "Title 3")
        ]
        conn.cursor.return_value.__enter__.return_value = cur

        cb = ContextBuilder(conn)

        results = [
            SearchResultItem(chunk_id="chunk1", paper_id="p1", content="Content 1"),
            SearchResultItem(chunk_id="chunk2", paper_id="p2", content="Content 2 " * 5000), # Huge chunk
            SearchResultItem(chunk_id="chunk3", paper_id="p3", content="Content 3")
        ]

        # 1. Test source numbering and exact bounds
        # Budget = 1000 + 500 reserve = 1500 limit.
        # First chunk is small, second chunk is 5000 words (huge).
        # Should include chunk1, then hit budget and skip chunk3.
        # Wait, budget is enforced per chunk. If chunk2 exceeds budget, it breaks. So chunk3 is ignored.
        context_str, sources = cb.build(results, token_budget=1500)

        # Sources should be ordered deterministically
        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0].chunk_id, "chunk1")
        self.assertIn("--- Source [1] ---", context_str)
        self.assertNotIn("Source [2]", context_str)

        # 2. Test empty results
        c2, s2 = cb.build([], token_budget=100)
        self.assertEqual(c2, "No context available.")
        self.assertEqual(len(s2), 0)

if __name__ == '__main__':
    unittest.main()
