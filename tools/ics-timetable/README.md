# ICS Timetable

Offline, dependency-free CSV-to-iCalendar exporter for class schedules, workshops, or any finite list of timed events. Python 3.10+ and an IANA timezone database are required. No account, API, or calendar access is needed.

## Quick start

```sh
python ics_timetable.py examples/timetable.csv demo.ics
python ics_timetable.py examples/timetable.csv demo.ics --force
python ics_timetable.py examples/timetable.csv checked.ics --strict-conflicts
python -m unittest discover -s tests -v
```

The example intentionally contains one overlap. The default CLI reports each overlap and still exports; strict mode exits 3 before opening the destination. Input errors and existing-file errors exit 2. Open the resulting file in your calendar application's import dialog after reviewing it.

## CSV format

UTF-8 or UTF-8 with BOM, with required column names `title,start,end`. Optional columns are `timezone,id,location,description`. Quote fields containing commas or newlines using standard CSV quoting. Include a header row.

```csv
id,title,start,end,timezone,location,description
course-1,Reading group,2027-01-11T09:00,2027-01-11T10:00,Europe/Berlin,Room 1,"Bring a book"
```

- Start/end use ISO date-times with minutes, optional seconds, and optional explicit `Z` or `+/-HH:MM` offset. Explicit offsets take precedence over the zone column. Local datetimes use that row's IANA zone, then `--timezone` (UTC by default). Ambiguous daylight-saving times require an explicit offset; nonexistent local times are rejected.
- Events are exported in UTC, so calendar apps can display their own local timezone. No VTIMEZONE definitions are required.
- Provide distinct, stable IDs for each event to retain its UID across corrections. Without IDs, the title and UTC start/end determine its UID. Reuse an ID only to identify the same event, never for two separate events. DTSTAMP records export time, so separate exports need not have identical bytes.
- Text is escaped and content lines are folded at 75 UTF-8 octets using CRLF, including Unicode; duplicate event identities, malformed rows, and non-positive durations are rejected.
- The overlap check uses half-open time intervals across every event; adjacent events do not conflict. It has no awareness of different resources/participants.

## Limitations

This version deliberately handles timed one-off events only (no recurrence, alarms, attendees, or all-day events). On Windows where IANA data may be absent, installing the optional `tzdata` Python distribution in the same environment supplies it; explicit offsets work without it. Calendar-app import and deduplication behavior vary and were not validated against live accounts. No data leaves your computer.

MIT licensed. The included CSV is self-authored fictional sample data.
