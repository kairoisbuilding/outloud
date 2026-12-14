import unittest
from outloud import clean, halves, sentences


class Text(unittest.TestCase):
    def test_code_and_tables_are_not_read(self):
        self.assertEqual(clean("Fixed it.\n```py\nprint(1)\n```\n| a | b |\n|---|---|\n| 1 | 2 |\nTests pass."), "Fixed it. Tests pass.")

    def test_unclosed_code_block(self):
        self.assertEqual(clean("Here:\n```\nrm x"), "Here:")

    def test_links_keep_their_words(self):
        self.assertEqual(clean("See [the docs](https://x.y/z) or https://x.y now."), "See the docs or now.")

    def test_markdown_marks_go(self):
        self.assertEqual(clean("## **Done**\n- one\n- `two`\n1. three"), "Done. one. two. three.")

    def test_snake_case_survives(self):
        self.assertEqual(clean("Renamed max_tokens."), "Renamed max_tokens.")

    def test_emoji_go(self):
        self.assertEqual(clean("Shipped 🚀 ✅"), "Shipped.")

    def test_sentences(self):
        self.assertEqual(sentences("One. Two? Version 1.2 is out!"), ["One.", "Two?", "Version 1.2 is out!"])

    def test_halves_cut_at_a_comma_and_lose_nothing(self):
        s = "a long first part, then a long second part"
        self.assertEqual(halves(s), ("a long first part,", "then a long second part"))


if __name__ == "__main__":
    unittest.main()
