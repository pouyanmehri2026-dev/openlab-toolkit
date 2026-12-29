import contextlib
import io
import json
from pathlib import Path
import unittest
from patchscope import main, markdown, parse, summarize

SAMPLE = (Path(__file__).parent.parent/"examples/sample.diff").read_text()


class Tests(unittest.TestCase):
    def test_sample(self):
        r = summarize(parse(SAMPLE))
        self.assertEqual(r["totals"], {"files": 2, "hunks": 2, "additions": 3, "deletions": 1, "binary_files": 0})

    def test_status(self):
        self.assertEqual(parse(SAMPLE)[1].status, "added")

    def test_empty(self):
        self.assertEqual(parse(""), [])

    def test_rename(self):
        f, = parse("diff --git a/old file b/new file\nsimilarity index 100%\nrename from old file\nrename to new file\n")
        self.assertEqual((f.old_path, f.path, f.status, f.hunks), ("old file", "new file", "renamed", 0))

    def test_binary(self):
        f, = parse("diff --git a/a.png b/a.png\nBinary files a/a.png and b/a.png differ\n")
        self.assertTrue(f.binary)

    def test_quoted(self):
        f, = parse('diff --git "a/\\303\\251.txt" "b/\\303\\251.txt"\n')
        self.assertEqual(f.path, "é.txt")

    def test_mixed_quoted_paths(self):
        f, = parse('diff --git "a/old\\303\\251" b/new file\n')
        self.assertEqual((f.old_path, f.path), ("oldé", "new file"))

    def test_content_header_lookalike(self):
        f, = parse("diff --git a/a b/a\n@@ -1 +1 @@\n--- removed\n+++ added\n")
        self.assertEqual((f.additions, f.deletions, f.path), (1, 1, "a"))

    def test_no_newline_marker(self):
        f, = parse("diff --git a/a b/a\n@@ -1 +1 @@\n-old\n\\ No newline at end of file\n+new\n\\ No newline at end of file\n")
        self.assertEqual((f.additions, f.deletions), (1, 1))

    def test_bad_diff(self):
        for text in ("unrelated", "diff --git a/a b/a\n@@ -1 +1 @@\n-old", "diff --cc a\n"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse(text)

    def test_thresholds(self):
        self.assertEqual(len(summarize(parse(SAMPLE), 1, 3, 2)["warnings"]), 3)
        self.assertEqual(summarize(parse(SAMPLE), 2, 4, 3)["warnings"], [])

    def test_markdown(self):
        self.assertIn("| docs/readme.md | modified | 1 | 2 | 1 |", markdown(summarize(parse(SAMPLE))))

    def test_cli_json(self):
        out = io.StringIO()
        fixture = str(Path(__file__).parent.parent/"examples/sample.diff")
        with contextlib.redirect_stdout(out):
            self.assertEqual(main([fixture, "--format", "json", "--max-files", "1", "--fail-on-warning"]), 1)
        self.assertEqual(json.loads(out.getvalue())["totals"]["files"], 2)


if __name__ == "__main__":
    unittest.main()
