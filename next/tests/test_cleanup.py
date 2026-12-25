import unittest
from unittest.mock import patch
from cleanText import clear


class CleanupTest(unittest.TestCase):
    @patch("cleanText.replace_strings", side_effect=lambda t: t)
    def test_preserves_text(self, _):
        source = "Come,   traveler!\n\nI\u2019ll meet you at the caf\u00e9."
        self.assertEqual(clear(source), "Come, traveler!\n\nI\u2019ll meet you at the caf\u00e9.")

    @patch("cleanText.replace_strings", side_effect=lambda t: t)
    def test_removes_controls(self, _):
        self.assertEqual(clear("Hello\x00, friend."), "Hello, friend.")
