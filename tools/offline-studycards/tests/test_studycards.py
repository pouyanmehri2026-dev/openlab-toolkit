import json
from datetime import date
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from studycards import due_cards, find, grade, import_csv, load_deck, make_card, merge, parse_day, save_deck

ROOT = Path(__file__).resolve().parents[1]
TODAY = date(2027, 1, 1)


class StudyCardsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "deck.json"
        self.card = make_card("باران", "Rain", TODAY)

    def test_unicode_roundtrip(self):
        save_deck(self.path, [self.card])
        self.assertEqual(load_deck(self.path), [self.card])
        self.assertIn("باران", self.path.read_text(encoding="utf-8"))

    def test_atomic_failure(self):
        save_deck(self.path, [self.card])
        original = self.path.read_bytes()
        with patch("studycards.os.replace", side_effect=OSError("test failure")):
            with self.assertRaises(OSError):
                save_deck(self.path, [])
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_corrupt_storage(self):
        self.path.write_text('{"schema": 1, "cards": [null]}')
        with self.assertRaises(ValueError):
            load_deck(self.path)

    def test_duplicate_storage(self):
        save_deck(self.path, [self.card, self.card])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            load_deck(self.path)

    def test_schedule_initial(self):
        for rating, interval in [("again", 1), ("hard", 1), ("good", 3), ("easy", 5)]:
            with self.subTest(rating=rating):
                self.assertEqual(grade(self.card, rating, TODAY).interval, interval)

    def test_schedule_progression(self):
        first = grade(self.card, "good", TODAY)
        second = grade(first, "easy", date(2027, 1, 4))
        self.assertEqual(second.due, "2027-01-13")
        self.assertEqual(second.reviews, 2)

    def test_again(self):
        self.assertEqual(grade(self.card, "again", TODAY).lapses, 1)

    def test_no_early_review(self):
        with self.assertRaisesRegex(ValueError, "not due"):
            grade(self.card, "good", date(2026, 12, 31))

    def test_due_sorting(self):
        cards = [make_card("B", "x", TODAY), make_card("A", "x", TODAY), make_card("C", "x", date(2027, 1, 2))]
        self.assertEqual([x.id for x in due_cards(cards, TODAY)], sorted(c.id for c in cards[:2]))

    def test_duplicate_preserves_review(self):
        reviewed = grade(self.card, "good", TODAY)
        result, added = merge([reviewed], [self.card, self.card])
        self.assertEqual((result, added), ([reviewed], 0))

    def test_lookup(self):
        self.assertEqual(find([self.card], self.card.id[:10]), self.card)
        with self.assertRaises(ValueError):
            find([self.card], "unknown")

    def test_empty_card(self):
        with self.assertRaises(ValueError):
            make_card(" ", "valid", TODAY)

    def test_csv_import(self):
        self.assertEqual(len(import_csv(ROOT / "examples/cards.csv", TODAY)), 5)

    def test_invalid_date(self):
        with self.assertRaises(ValueError):
            parse_day("20270101")

    def test_cli(self):
        cli = [sys.executable, "-B", str(ROOT / "studycards.py"), "--deck", str(self.path), "--today", TODAY.isoformat()]
        def run(*args, input=None):
            return subprocess.run(cli + list(args), text=True, capture_output=True, input=input)
        self.assertEqual(run("init").returncode, 0)
        self.assertEqual(run("init").returncode, 2)
        self.assertEqual(run("import", str(ROOT / "examples/cards.csv")).returncode, 0)
        self.assertIn("skipped 5", run("import", str(ROOT / "examples/cards.csv")).stdout)
        self.assertIn("Due: 5", run("stats").stdout)
        self.assertEqual(run("review", "--limit", "1", input="\ngood\n").returncode, 0)
        self.assertIn("Due: 4", run("stats").stdout)
        chosen = due_cards(load_deck(self.path), TODAY)[0]
        self.assertEqual(run("grade", chosen.id, "again").returncode, 0)
        self.assertIn("Due: 3", run("stats").stdout)
        self.assertEqual(run("grade", chosen.id, "good").returncode, 2)


if __name__ == "__main__":
    unittest.main()
