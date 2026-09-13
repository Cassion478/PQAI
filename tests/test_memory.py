import unittest
from generation.memory import ConversationMemory
import os

class TestMemory(unittest.TestCase):
    def setUp(self):
        # Force a small limit for testing bounds
        os.environ["CONVERSATION_MAX_TURNS"] = "3"
        self.memory = ConversationMemory()

    def test_session_creation_and_storage(self): # Test 1 & 2
        self.memory.add_turn("s1", "Q1", "A1")
        history = self.memory.get_history("s1")
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["user"], "Q1")
        self.assertEqual(history[0]["assistant"], "A1")

    def test_bounded_history(self): # Test 3
        self.memory.add_turn("s2", "Q1", "A1")
        self.memory.add_turn("s2", "Q2", "A2")
        self.memory.add_turn("s2", "Q3", "A3")
        self.memory.add_turn("s2", "Q4", "A4")

        history = self.memory.get_history("s2")
        self.assertEqual(len(history), 3) # Max is 3
        self.assertEqual(history[0]["user"], "Q2")
        self.assertEqual(history[2]["user"], "Q4")

    def test_empty_and_clear(self):
        self.assertEqual(self.memory.get_history("new_session"), [])
        self.memory.add_turn("s3", "Q", "A")
        self.memory.clear_session("s3")
        self.assertEqual(self.memory.get_history("s3"), [])

if __name__ == '__main__':
    unittest.main()
