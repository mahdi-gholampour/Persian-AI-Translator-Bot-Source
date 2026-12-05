import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from message_utils import split_message


class MessageUtilsTest(unittest.TestCase):
    def test_short(self):
        self.assertEqual(split_message("سلام"), ["سلام"])

    def test_long_and_lossless(self):
        text = ("hello world\n" * 1000) + "پایان"
        chunks = split_message(text, 100)
        self.assertEqual("".join(chunks), text)
        self.assertTrue(all(0 < len(c) <= 100 for c in chunks))

    def test_unbroken_text(self):
        self.assertEqual(split_message("abcdef", 2), ["ab", "cd", "ef"])

    def test_invalid_limit(self):
        with self.assertRaises(ValueError):
            split_message("text", 0)


if __name__ == "__main__":
    unittest.main()
