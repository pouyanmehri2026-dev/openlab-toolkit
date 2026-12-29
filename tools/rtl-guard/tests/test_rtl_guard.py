import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from rtl_guard.scanner import scan_text


class TextTests(unittest.TestCase):
    def test_all_bidi_controls(self):
        points = (0x061C, 0x200E, 0x200F, 0x202A, 0x202B, 0x202C,
                  0x202D, 0x202E, 0x2066, 0x2067, 0x2068, 0x2069)
        result = scan_text("".join(chr(point) for point in points))
        self.assertEqual([x.codepoint for x in result],
                         [f"U+{point:04X}" for point in points])
        self.assertEqual([x.column for x in result], list(range(1, 13)))
        self.assertTrue(all(x.rule == "RG001" for x in result))

    def test_rtl_and_joiners_not_inherently_suspicious(self):
        self.assertEqual(scan_text("\u0633\u0644\u0627\u0645 \u0645\u06cc\u200c\u0631\u0648\u0645 "
                                   "\u0639\u0631\u0628\u064a \u05e9\u05dc\u05d5\u05dd \u200d"), [])

    def test_mixed_cyrillic_word(self):
        f, = scan_text("p\u0430ssword")
        self.assertEqual((f.rule, f.column, f.resembles), ("RG002", 2, "a"))

    def test_mixed_greek_word(self):
        f, = scan_text("c\u03BFde")
        self.assertEqual((f.codepoint, f.column, f.resembles), ("U+03BF", 2, "o"))

    def test_pure_scripts_and_separate_words(self):
        self.assertEqual(scan_text("code \u0441\u043b\u043e\u0432\u043e "
                                   "\u0391\u0392\u0395"), [])

    def test_no_flag_accented_latin(self):
        self.assertEqual(scan_text("caf\u00e9"), [])

    def test_codepoint_locations_crlf_cr_lf(self):
        result = scan_text("a\r\n\U0001F642\u202e\rb\u200f\n\u2069")
        self.assertEqual([(x.line, x.column) for x in result], [(2, 2), (3, 2), (4, 1)])

    def test_bidi_only(self):
        result = scan_text("x\u0430 \u202e", mixed_script=False)
        self.assertEqual([x.rule for x in result], ["RG001"])

    def test_findings_sorted_and_path_propagates(self):
        result = scan_text("x\u0430 \u202e c\u03bf", "fixture")
        self.assertEqual([x.column for x in result], [2, 4, 7])
        self.assertTrue(all(x.path == "fixture" for x in result))

    def test_empty_text(self):
        self.assertEqual(scan_text(""), [])


class CLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.root = Path(__file__).resolve().parents[1]

    def write(self, name, data):
        path = self.directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def cli(self, *args):
        return subprocess.run([sys.executable, "-m", "rtl_guard", *map(str, args)],
                              cwd=self.root, capture_output=True, text=True, timeout=10)

    def test_version(self):
        result = self.cli("--version")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "0.1.0")

    def test_clean_exit_and_json(self):
        p = self.write("safe.py", b"print('hello')\n")
        result = self.cli(p, "--format", "json")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout),
                         {"files_scanned": 1, "findings": [], "skipped": [], "errors": []})

    def test_findings_exit_and_no_writes(self):
        data = "example\u202e\np\u0430ssword".encode("utf-8")
        p = self.write("fixture.txt", data)
        result = self.cli(p)
        self.assertEqual(result.returncode, 1)
        self.assertIn("RG001 U+202E", result.stdout)
        self.assertIn("RG002 U+0430", result.stdout)
        self.assertNotIn("\u202e", result.stdout)
        self.assertEqual(p.read_bytes(), data)

    def test_json_is_parseable_and_ascii(self):
        p = self.write("a.txt", "a\u202eb".encode("utf-8"))
        result = self.cli(p, "--format", "json")
        self.assertEqual(result.returncode, 1)
        self.assertTrue(result.stdout.isascii())
        f, = json.loads(result.stdout)["findings"]
        self.assertEqual((f["line"], f["column"], f["codepoint"]), (1, 2, "U+202E"))

    def test_skipped_file_strict_option(self):
        p = self.write("binary.bin", b"\x00\x01")
        result = self.cli(p, "--format", "json")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(len(json.loads(result.stdout)["skipped"]), 1)
        self.assertEqual(self.cli(p, "--fail-on-skipped").returncode, 2)

    def test_invalid_utf8_skipped(self):
        p = self.write("legacy.txt", b"\xff")
        result = self.cli(p, "--format", "json")
        self.assertEqual(json.loads(result.stdout)["skipped"][0]["reason"], "not valid UTF-8")

    def test_size_limit(self):
        p = self.write("big.txt", b"1234567")
        result = self.cli(p, "--max-bytes", "6", "--format", "json")
        self.assertEqual(json.loads(result.stdout)["skipped"][0]["reason"], "size limit exceeded")
        self.assertEqual(self.cli(p, "--max-bytes", "7").returncode, 0)

    def test_missing_path_exit_2(self):
        result = self.cli(self.directory / "missing", "--format", "json")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(len(json.loads(result.stdout)["errors"]), 1)

    def test_invalid_size(self):
        self.assertEqual(self.cli(self.directory, "--max-bytes", "0").returncode, 2)

    def test_huge_size_rejected(self):
        self.assertEqual(self.cli(self.directory, "--max-bytes", str(sys.maxsize)).returncode, 2)

    def test_excluded_dirs_and_explicit_root(self):
        self.write(".git/bad", "\u202e".encode())
        self.write("ignored/bad", "\u202e".encode())
        self.write("visible.txt", b"ok")
        result = self.cli(self.directory, "--exclude-dir", "ignored", "--format", "json")
        payload = json.loads(result.stdout)
        self.assertEqual(payload["files_scanned"], 1)
        self.assertEqual(len(payload["skipped"]), 2)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(self.cli(self.directory / ".git").returncode, 1)

    def test_symlink_skipped(self):
        p = self.write("target.txt", "\u202e".encode())
        link = self.directory / "link.txt"
        try:
            link.symlink_to(p)
        except OSError:
            self.skipTest("symlinks unsupported")
        result = self.cli(link, "--format", "json")
        self.assertEqual(result.returncode, 0)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["files_scanned"], 0)
        self.assertEqual(payload["skipped"][0]["reason"], "symlink")

    def test_escaped_filename(self):
        try:
            p = self.write("danger\u202e.txt", "\u202e".encode())
        except OSError:
            self.skipTest("Unicode filename unsupported")
        result = self.cli(p)
        self.assertIn(r"\u202e", result.stdout)
        self.assertNotIn("\u202e", result.stdout)

    def test_duplicate_path_no_double_count(self):
        p = self.write("file.txt", "\u202e".encode())
        result = self.cli(p, self.directory, "--format", "json")
        payload = json.loads(result.stdout)
        self.assertEqual(payload["files_scanned"], 1)
        self.assertEqual(len(payload["findings"]), 1)

    def test_bidi_only_arg(self):
        p = self.write("file.txt", "p\u0430ssword".encode())
        self.assertEqual(self.cli(p, "--bidi-only").returncode, 0)


if __name__ == "__main__":
    unittest.main()
