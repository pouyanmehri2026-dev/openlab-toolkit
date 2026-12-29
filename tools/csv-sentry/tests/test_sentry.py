import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from csv_sentry import scan, load_schema

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = {"columns": {"id": {"type": "integer"}, "note": {"nullable": True}}}


class TestSentry(unittest.TestCase):
    def helper(self, data, **kwargs):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "data.csv"
            path.write_bytes(data.encode("utf-8"))
            return scan(path, **kwargs)

    def test_examples(self):
        report = scan(ROOT/"examples/orders.csv", schema=load_schema(ROOT/"examples/orders.schema.json"))
        self.assertEqual(report["issue_count"], 3)
        self.assertEqual(report["rows_scanned"], 4)
        self.assertEqual(report["issue_counts"], {"type_mismatch": 2, "null_not_allowed": 1})

    def test_quoted_multiline(self):
        report = self.helper('id,note\n1,"hi\nthere"\nno,private\n', schema=SCHEMA)
        self.assertEqual(report["issues"], [{"code":"type_mismatch","row":2,"line":4,"column":"id"}])
        self.assertNotIn("private", json.dumps(report))

    def test_limit_no_value_leak(self):
        report = self.helper("id\nsecret1\nsecret2\nsecret3\n", schema=SCHEMA, max_rows=2, max_issues=1)
        self.assertEqual(report["rows_scanned"], 2)
        self.assertEqual(report["issue_count"], 3)
        self.assertEqual(report["issues_omitted"], 2)
        self.assertTrue(report["scan_may_be_incomplete"])
        self.assertNotIn("secret", json.dumps(report))

    def test_width(self):
        report = self.helper("a,b\n1,2,3\n4,5\n")
        self.assertEqual(report["issue_counts"], {"row_width":1})
        self.assertEqual(report["valid_width_rows"], 1)

    def test_missing_extra(self):
        report = self.helper("x\n1\n", schema={"columns":{"a":{}}, "allow_extra":False})
        self.assertEqual(report["issue_counts"], {"missing_column":1,"extra_column":1})

    def test_duplicate_header(self):
        with self.assertRaises(ValueError):
            self.helper("a,a\n1,2\n")

    def test_date_bom(self):
        report = self.helper("\ufeffdate\n2024-02-29\n2025-02-29\n")
        self.assertEqual(report["columns"]["date"]["types"], {"date":1,"string":1})

    def test_malformed(self):
        report = self.helper('a,b\n"unfinished,2\n')
        self.assertEqual(report["issue_counts"], {"malformed_csv":1})
        self.assertTrue(report["scan_may_be_incomplete"])

    def test_invalid_schema(self):
        with self.assertRaises(ValueError):
            self.helper("a\n1\n", schema={"columns":{"a":{"typo":1}}})

    def test_cli(self):
        result = subprocess.run([sys.executable, "-m", "csv_sentry", "validate",
                                 "examples/orders.csv", "--schema", "examples/orders.schema.json"],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["issue_count"], 3)

    def test_cli_error(self):
        result = subprocess.run([sys.executable, "-m", "csv_sentry", "profile", "missing-file.csv"],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
