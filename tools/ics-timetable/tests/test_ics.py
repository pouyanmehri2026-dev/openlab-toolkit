import csv
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ics_timetable import conflicts, event_uid, escape_text, fold_line, load_csv, parse_time, render_ics

ROOT = Path(__file__).resolve().parents[1]
UTC = timezone.utc


class TimetableTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "in.csv"

    def write(self, rows):
        with self.path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["title", "start", "end", "timezone", "id", "location", "description"])
            writer.writerows(rows)

    def test_timezone(self):
        self.assertEqual(parse_time("2027-01-11T09:00", "Europe/Berlin"), datetime(2027, 1, 11, 8, tzinfo=UTC))

    def test_summer_timezone(self):
        self.assertEqual(parse_time("2027-07-11T09:00", "Europe/Berlin"), datetime(2027, 7, 11, 7, tzinfo=UTC))

    def test_dst_gaps(self):
        with self.assertRaisesRegex(ValueError, "nonexistent"):
            parse_time("2027-03-28T02:30", "Europe/Berlin")

    def test_dst_ambiguity(self):
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            parse_time("2027-10-31T02:30", "Europe/Berlin")
        self.assertEqual(parse_time("2027-10-31T02:30+01:00", "Europe/Berlin").hour, 1)

    def test_invalid_date(self):
        with self.assertRaises(ValueError):
            parse_time("2027-01-01", "UTC")

    def test_escaping(self):
        self.assertEqual(escape_text("سلام, test;\\\r\nnext"), "سلام\\, test\\;\\\\\\nnext")

    def test_controls(self):
        with self.assertRaises(ValueError):
            escape_text("bad\x00")

    def test_folding_utf8(self):
        line = "SUMMARY:" + "سلام" * 50
        folded = fold_line(line)
        self.assertTrue(all(len(item.encode()) <= 75 for item in folded.split("\r\n")))
        self.assertEqual(folded.replace("\r\n ", ""), line)

    def test_uid_stability(self):
        start = parse_time("2027-01-01T10:00Z", "UTC")
        end = parse_time("2027-01-01T11:00Z", "UTC")
        self.assertEqual(event_uid("same", "x", start, end), event_uid("same", "new", end, start))
        self.assertNotEqual(event_uid("", "x", start, end), event_uid("", "y", start, end))

    def test_duplicate_ids(self):
        self.write([["A", "2027-01-01T09:00", "2027-01-01T10:00", "UTC", "x", "", ""],
                    ["B", "2027-01-01T10:00", "2027-01-01T11:00", "UTC", "x", "", ""]])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            load_csv(self.path)

    def test_bad_interval(self):
        self.write([["A", "2027-01-01T10:00", "2027-01-01T09:00", "UTC", "x", "", ""]])
        with self.assertRaisesRegex(ValueError, "after start"):
            load_csv(self.path)

    def test_conflict_touching_excluded(self):
        self.write([["A", "2027-01-01T09:00", "2027-01-01T10:00", "UTC", "a", "", ""],
                    ["B", "2027-01-01T10:00", "2027-01-01T11:00", "UTC", "b", "", ""]])
        self.assertEqual(conflicts(load_csv(self.path)), [])

    def test_example_and_render(self):
        events = load_csv(ROOT / "examples/timetable.csv")
        self.assertEqual(len(conflicts(events)), 1)
        data = render_ics(events, datetime(2027, 1, 1, tzinfo=UTC))
        self.assertEqual(data.count(b"BEGIN:VEVENT"), 3)
        self.assertIn(b"DTSTART:20270111T080000Z\r\n", data)
        self.assertIn("تمرین زبان".encode(), data)
        self.assertTrue(data.endswith(b"END:VCALENDAR\r\n"))

    def test_cli_export_and_strict(self):
        output = Path(self.temp.name) / "demo.ics"
        command = [sys.executable, str(ROOT / "ics_timetable.py"), str(ROOT / "examples/timetable.csv"), str(output)]
        rejected = subprocess.run(command + ["--strict-conflicts"], capture_output=True)
        self.assertEqual(rejected.returncode, 3)
        self.assertFalse(output.exists())
        exported = subprocess.run(command, capture_output=True)
        self.assertEqual(exported.returncode, 0)
        self.assertIn(b"BEGIN:VCALENDAR", output.read_bytes())
        self.assertEqual(subprocess.run(command, capture_output=True).returncode, 2)


if __name__ == "__main__":
    unittest.main()
