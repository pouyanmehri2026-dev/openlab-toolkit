import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from chessstudy import PGNError, load_pgn, parse_pgn, search, study_cards, summarize
from chessstudy.core import MAX_BYTES

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "study.pgn"


class ParserTests(unittest.TestCase):
    def test_sample(self):
        games = load_pgn(SAMPLE)
        self.assertEqual(len(games), 3)
        self.assertEqual(games[0].moves, ("e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "d3", "Nf6"))

    def test_headerless_games(self):
        self.assertEqual([g.result for g in parse_pgn("1.e4 e5 1-0\n1.d4 d5 *")], ["1-0", "*"])

    def test_comments_variations_nags_and_annotations(self):
        games = parse_pgn("1.e4! $1 (1. d4 {not main} d5 (1...Nf6)) e5 ; ignored\n2.Nf3!? Nc6 *")
        self.assertEqual(games[0].moves, ("e4", "e5", "Nf3", "Nc6"))

    def test_escaped_tags(self):
        game = parse_pgn(r'[White "A \"Quoted\" \\ Path"] 1. e4 *')[0]
        self.assertEqual(game.headers["White"], 'A "Quoted" \\ Path')

    def test_bom_and_percent_line(self):
        games = parse_pgn("\ufeff% ignored text\n1. e4 *")
        self.assertEqual(games[0].moves, ("e4",))

    def test_result_mismatch(self):
        with self.assertRaisesRegex(PGNError, "disagree"):
            parse_pgn('[Result "1-0"] 1. e4 0-1')

    def test_missing_result(self):
        with self.assertRaisesRegex(PGNError, "missing result"):
            parse_pgn("1. e4")

    def test_duplicate_tag(self):
        with self.assertRaisesRegex(PGNError, "duplicate"):
            parse_pgn('[White "A"] [White "B"] *')

    def test_malformed_tag(self):
        with self.assertRaisesRegex(PGNError, "Malformed tag"):
            parse_pgn("[White A] 1. e4 *")

    def test_bad_token(self):
        with self.assertRaisesRegex(PGNError, "unsupported SAN"):
            parse_pgn("1. dragon *")

    def test_unclosed_comment(self):
        with self.assertRaisesRegex(PGNError, "Unclosed brace"):
            parse_pgn("1. e4 { unfinished")

    def test_unclosed_variation(self):
        with self.assertRaisesRegex(PGNError, "Unclosed variation"):
            parse_pgn("1. e4 (d4 *")

    def test_unmatched_variation(self):
        with self.assertRaisesRegex(PGNError, "Unmatched"):
            parse_pgn("1. e4 ) *")

    def test_excessive_nesting(self):
        with self.assertRaisesRegex(PGNError, "nesting"):
            parse_pgn("1. e4 " + "(" * 257)

    def test_castling_normalization_and_promotion_syntax(self):
        self.assertEqual(parse_pgn("1. 0-0 e1=Q+ 2. 0-0-0 *")[0].moves, ("O-O", "e1=Q+", "O-O-O"))

    def test_not_legal_validation(self):
        # The tool must never imply that these syntactically valid but illegal
        # opening moves have been checked against the board.
        self.assertEqual(parse_pgn("1. e8=Q *")[0].moves, ("e8=Q",))

    def test_empty(self):
        self.assertEqual(parse_pgn(" {comment}\n"), [])

    def test_oversized_input(self):
        with self.assertRaisesRegex(PGNError, "exceeds"):
            parse_pgn("x" * (MAX_BYTES + 1))

    def test_bad_encoding(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "bad.pgn"
            file.write_bytes(b"\xff")
            with self.assertRaisesRegex(PGNError, "not UTF-8"):
                load_pgn(file)

    def test_large_file_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "big.pgn"
            file.write_bytes(b" " * (MAX_BYTES + 1))
            with self.assertRaisesRegex(PGNError, "exceeds"):
                load_pgn(file)


class ReportsTests(unittest.TestCase):
    def setUp(self):
        self.games = load_pgn(SAMPLE)

    def test_search_combines_filters(self):
        self.assertEqual(len(search(self.games, player="PRACTICE WHITE", opening="italian", result="*")), 2)
        self.assertEqual(search(self.games, player="nobody"), [])

    def test_summary(self):
        summary = summarize(self.games)
        self.assertEqual(summary["games"], 3)
        self.assertEqual(summary["recorded_plies"], 24)
        self.assertEqual(summary["opening_prefixes"][0]["games"], 2)

    def test_cards_multiple_answers(self):
        card = study_cards(self.games)[1]
        self.assertEqual(card["recorded_answers"], [{"move": "O-O", "games": 1}, {"move": "d3", "games": 1}])

    def test_excluded_games(self):
        games = parse_pgn('[FEN "x"] 1. e4 e5 *\n[Variant "Chess960"] 1. e4 e5 *\n1. e4 *')
        self.assertEqual(summarize(games, 2)["opening_prefixes"], [])
        self.assertEqual(summarize(games, 2)["opening_excluded_games"], 3)
        self.assertEqual(study_cards(games, 1), [])

    def test_invalid_prefix_length(self):
        for function in (summarize, study_cards):
            with self.assertRaises(ValueError):
                function(self.games, 0)

    def test_all_results(self):
        summary = summarize(parse_pgn("1.e4 1-0 1.e4 0-1 1.e4 1/2-1/2 1.e4 *"), 1)
        self.assertEqual(summary["results"], {"1-0":1,"0-1":1,"1/2-1/2":1,"*":1})


class CLITests(unittest.TestCase):
    def invoke(self, *args):
        return subprocess.run([sys.executable, "-B", "-m", "chessstudy", *args],
                              cwd=ROOT, capture_output=True, text=True, timeout=10)

    def test_summary_cli(self):
        response = self.invoke("summary", str(SAMPLE))
        self.assertEqual(response.returncode, 0, response.stderr)
        self.assertEqual(json.loads(response.stdout)["games"], 3)

    def test_cards_cli(self):
        response = self.invoke("cards", str(SAMPLE), "--plies", "4")
        self.assertEqual(response.returncode, 0)
        self.assertEqual(len(json.loads(response.stdout)[0]["prompt"]), 4)

    def test_search_cli(self):
        response = self.invoke("search", str(SAMPLE), "--opening", "Italian")
        self.assertEqual(len(json.loads(response.stdout)), 2)

    def test_invalid_args(self):
        response = self.invoke("cards", str(SAMPLE), "--plies", "0")
        self.assertEqual(response.returncode, 2)

    def test_missing_file(self):
        response = self.invoke("summary", "does-not-exist.pgn")
        self.assertEqual(response.returncode, 2)
        self.assertIn("regular file", response.stderr)

if __name__ == "__main__":
    unittest.main()
