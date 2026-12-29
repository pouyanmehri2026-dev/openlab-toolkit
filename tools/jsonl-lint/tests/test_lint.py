import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from jsonl_lint import lint, repair, load_schema

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = {"type":"object", "properties":{"id":{"type":"integer"}}, "required":["id"],
          "additionalProperties":False}


class Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.source = Path(self.temp.name) / "in.jsonl"
        self.dest = Path(self.temp.name) / "out.jsonl"

    def tearDown(self):
        self.temp.cleanup()

    def test_examples(self):
        report = lint(ROOT/"examples/events.jsonl", schema=load_schema(ROOT/"examples/events.schema.json"))
        self.assertEqual(report["valid_records"], 2)
        self.assertEqual(report["issue_counts"], {"blank_line":1,"invalid_json":1,"type_mismatch":1})

    def test_offsets(self):
        self.source.write_bytes(b'{"id":1}\r\n\n{"id":}\n')
        report = lint(self.source)
        self.assertEqual([(i["line"], i["byte_offset"]) for i in report["issues"]], [(2,10),(3,11)])
        self.assertEqual(report["issues"][1]["column"], 7)

    def test_boolean_and_extra(self):
        self.source.write_text('{"id":true,"secret-name":"secret-value"}\n')
        report = lint(self.source, schema=SCHEMA)
        self.assertEqual(report["issue_counts"], {"type_mismatch":1,"unexpected_property":1})
        self.assertNotIn("secret", json.dumps(report))

    def test_nested_pointer(self):
        self.source.write_text('{"a/b~c":[false]}\n')
        schema = {"type":"object","properties":{"a/b~c":{"type":"array","items":{"type":"number"}}}}
        self.assertEqual(lint(self.source, schema=schema)["issues"][0]["path"], "/a~1b~0c/0")

    def test_oversize_and_invalid_utf8_continue(self):
        self.source.write_bytes(b'"longlonglonglong"\n\xff\n42\n')
        report = lint(self.source, max_line_bytes=10, max_issues=1)
        self.assertEqual(report["valid_records"], 1)
        self.assertEqual(report["issues_omitted"], 1)
        self.assertEqual(report["issue_counts"], {"line_too_large":1,"invalid_utf8":1})

    def test_duplicate_and_nonfinite(self):
        self.source.write_text('{"a":1,"a":2}\nNaN\n1e1000\n')
        report = lint(self.source)
        self.assertEqual(report["issue_counts"], {"duplicate_key":1,"nonfinite_number":1})
        self.assertEqual(report["valid_records"], 1)

    def test_repair_optin(self):
        before = b'{"id":1}\r\n\ninvalid\n{"id":2}'
        self.source.write_bytes(before)
        with self.assertRaises(ValueError):
            repair(self.source,self.dest)
        blocked = repair(self.source,self.dest,drop_blank=True)
        self.assertFalse(blocked["output_created"])
        self.assertFalse(self.dest.exists())
        report = repair(self.source,self.dest,drop_blank=True,drop_invalid=True,schema=SCHEMA)
        self.assertTrue(report["output_created"])
        self.assertEqual(report["records_dropped"], 2)
        self.assertEqual(self.dest.read_bytes(), b'{"id":1}\r\n{"id":2}')
        self.assertEqual(self.source.read_bytes(), before)

    def test_no_overwrite(self):
        self.source.write_text('1\n')
        self.dest.write_text('KEEP')
        with self.assertRaises(FileExistsError):
            repair(self.source,self.dest,drop_invalid=True)
        with self.assertRaises(FileExistsError):
            repair(self.source,self.source,drop_invalid=True)
        self.assertEqual(self.dest.read_text(), 'KEEP')

    def test_schema_rejected(self):
        self.source.write_text('1\n')
        with self.assertRaises(ValueError):
            lint(self.source,schema={"type":"integer","minimum":0})

    def test_cli(self):
        res = subprocess.run([sys.executable,"-m","jsonl_lint","check","examples/events.jsonl",
                              "--schema","examples/events.schema.json"], cwd=ROOT,
                              capture_output=True,text=True)
        self.assertEqual(res.returncode,1)
        self.assertEqual(json.loads(res.stdout)["invalid_records"],3)

    def test_cli_repair(self):
        self.source.write_text('2\n\n')
        res = subprocess.run([sys.executable,"-m","jsonl_lint","repair",str(self.source),str(self.dest),
                              "--drop-blank"], cwd=ROOT,capture_output=True,text=True)
        self.assertEqual(res.returncode,0)
        self.assertTrue(json.loads(res.stdout)["output_created"])
        self.assertEqual(self.dest.read_text(),"2\n")
