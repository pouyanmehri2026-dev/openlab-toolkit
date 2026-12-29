import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from log_scrub import scrub

CLI = Path(__file__).resolve().parents[1] / "log_scrub.py"


class ScrubTests(unittest.TestCase):
    def test_explicit_category(self):
        output, counts = scrub("demo@example.invalid 192.0.2.2 token=hello", {"email"})
        self.assertEqual(output, "[EMAIL] 192.0.2.2 token=hello")
        self.assertEqual(counts, {"email": 1})

    def test_ip_validation(self):
        result, counts = scrub("192.0.2.1:443, 2001:db8::1. 999.4.5.6 1.2.3.4.5", {"ip"})
        self.assertEqual(result, "[IP]:443, [IP]. 999.4.5.6 1.2.3.4.5")
        self.assertEqual(counts, {"ip": 2})

    def test_bracketed_ipv6(self):
        self.assertEqual(scrub("[2001:db8::a]:443", {"ip"})[0], "[[IP]]:443")

    def test_token_assignments(self):
        result, counts = scrub('"api_key": "dummy value", password=secret; token=word', {"token"})
        self.assertEqual(result, '"api_key": "[TOKEN]", password=[TOKEN]; token=[TOKEN]')
        self.assertEqual(counts, {"token": 3})

    def test_authorization_and_jwt(self):
        text = "Authorization: Bearer demo_test_only\nAuthorization: Basic not_a_real_credential\neyJdemo.payload.signature\nBearer local_example"
        result, counts = scrub(text, {"token"})
        self.assertEqual(result, "Authorization: [TOKEN]\nAuthorization: [TOKEN]\n[TOKEN]\nBearer [TOKEN]")
        self.assertEqual(counts, {"token": 4})

    def test_prefixed_token(self):
        demo = "ghp_" + "Z" * 25
        self.assertEqual(scrub(demo, {"token"}), ("[TOKEN]", {"token": 1}))

    def test_idempotent(self):
        result, counts = scrub('token="[TOKEN]" password=[TOKEN] Bearer [TOKEN] [EMAIL] [IP]', {"token", "ip", "email"})
        self.assertEqual(result, 'token="[TOKEN]" password=[TOKEN] Bearer [TOKEN] [EMAIL] [IP]')
        self.assertEqual(sum(counts.values()), 0)

    def test_mail_punctuation_and_repetition(self):
        result, counts = scrub("demo@example.invalid. demo@example.invalid!", {"email"})
        self.assertEqual(result, "[EMAIL]. [EMAIL]!")
        self.assertEqual(counts, {"email": 2})

    def test_unknown_rule(self):
        with self.assertRaises(ValueError):
            scrub("text", {"unknown"})

    def test_cli_preserves_input_and_line_endings(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, dest = Path(tmp) / "in.log", Path(tmp) / "out.log"
            source.write_bytes(b"mail=demo@example.invalid\r\nstatus=ok\r\n")
            cmd = [sys.executable, str(CLI), str(source), "-o", str(dest), "--redact", "all"]
            run = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(dest.read_bytes(), b"mail=[EMAIL]\r\nstatus=ok\r\n")
            self.assertEqual(source.read_bytes(), b"mail=demo@example.invalid\r\nstatus=ok\r\n")
            self.assertEqual(json.loads(run.stdout)["total"], 1)
            self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 2)
            self.assertEqual(subprocess.run([sys.executable, str(CLI), str(source), "-o", str(source), "--redact", "all"], capture_output=True).returncode, 2)

    def test_bad_encoding_creates_no_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, dest = Path(tmp) / "in.log", Path(tmp) / "out.log"
            source.write_bytes(b"\xff")
            run = subprocess.run([sys.executable, str(CLI), str(source), "-o", str(dest), "--redact", "all"], capture_output=True)
            self.assertEqual(run.returncode, 2)
            self.assertFalse(dest.exists())

if __name__ == "__main__":
    unittest.main()
