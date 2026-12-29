import datetime
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from config_compare import compare, load

CLI = Path(__file__).resolve().parents[1] / "config_compare.py"


class CompareTests(unittest.TestCase):
    def test_key_order_ignored(self):
        self.assertEqual(compare({"a": 1, "b": 2}, {"b": 2, "a": 1}), [])

    def test_default_no_values(self):
        self.assertEqual(compare({"a": "private"}, {"a": "different"}), [{"kind": "changed", "path": "/a"}])

    def test_paths_and_change_types(self):
        before = {"a/b": 1, "arr": ["x"], "old": False}
        after = {"a/b": 2, "arr": ["x", "y"], "x~z": None}
        self.assertEqual(compare(before, after), [
            {"kind": "changed", "path": "/a~1b"}, {"kind": "added", "path": "/arr/1"},
            {"kind": "removed", "path": "/old"}, {"kind": "added", "path": "/x~0z"}])

    def test_types_distinct(self):
        self.assertEqual(compare(True, 1), [{"kind": "changed", "path": ""}])
        self.assertEqual(compare(1, 1.0), [{"kind": "changed", "path": ""}])

    def test_secret_values_redacted(self):
        changes = compare({"apiKey": "old", "port": 3}, {"apiKey": "new", "port": 4}, show_values=True)
        self.assertEqual(changes[0], {"kind": "changed", "path": "/apiKey", "before": "[REDACTED]", "after": "[REDACTED]"})
        self.assertEqual(changes[1]["after"], 4)

    def test_removed_tree_redaction(self):
        changes = compare({"group": {"private_key": {"value": "secret"}, "port": 5}}, {}, show_values=True)
        self.assertEqual(changes[0]["before"], {"port": 5, "private_key": "[REDACTED]"})

    def test_secret_subpaths_hidden(self):
        changes = compare({"credentials": {"old-name": "a"}}, {"credentials": {"new-name": "b"}})
        self.assertEqual(changes, [{"kind": "changed", "path": "/credentials"}])

    def test_explicit_no_redact(self):
        self.assertEqual(compare({"token": "old"}, {"token": "new"}, show_values=True, redact=False)[0]["after"], "new")

    def test_date_and_nan(self):
        changes = compare(datetime.date(2027, 1, 2), datetime.date(2027, 1, 3), show_values=True)
        self.assertEqual(changes[0]["after"], {"$toml_type": "date", "value": "2027-01-03"})
        self.assertEqual(compare(float("nan"), float("nan")), [])

    def test_duplicate_keys_and_invalid_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "input.json"
            for raw in ('{"a": 1, "a": 2}', '{"n":NaN}', '{"n":1e1000}'):
                source.write_text(raw, encoding="utf-8")
                with self.assertRaises(ValueError):
                    load(source)

    def test_cli_exit_codes_and_json_toml(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "before.json", Path(tmp) / "after.toml"
            a.write_text('{"token":"local-secret-a","port":8}', encoding="utf-8")
            b.write_text('port=9\ntoken="local-secret-b"', encoding="utf-8")
            cmd = [sys.executable, str(CLI), str(a), str(b), "--format", "json"]
            run = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(run.returncode, 1, run.stderr)
            self.assertEqual(json.loads(run.stdout)["total"], 2)
            self.assertNotIn("local-secret", run.stdout)
            b.write_text('port=8\ntoken="local-secret-a"', encoding="utf-8")
            self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            b.write_text('invalid local-secret-b', encoding="utf-8")
            result = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("local-secret-b", result.stderr)

if __name__ == "__main__":
    unittest.main()
