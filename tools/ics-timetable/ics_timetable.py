"""Turn a UTF-8 timetable CSV into an RFC 5545 iCalendar file."""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import re
import sys
import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

UTC = timezone.utc
NAMESPACE = uuid.UUID("4b36bd12-521a-4a05-8d52-89693eccf774")
REQUIRED = {"title", "start", "end"}
OPTIONAL = {"timezone", "id", "location", "description"}
DATE_TIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})?$")


@dataclass(frozen=True)
class Event:
    title: str
    start: datetime
    end: datetime
    uid: str
    location: str = ""
    description: str = ""
    row: int = 0


def parse_time(value: str, zone: str) -> datetime:
    if not DATE_TIME_RE.fullmatch(value):
        raise ValueError(f"invalid date-time {value!r} (use YYYY-MM-DDTHH:MM[:SS] with optional offset)")
    time = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if time.tzinfo is not None:
        return time.astimezone(UTC)
    try:
        tz = ZoneInfo(zone)
    except ZoneInfoNotFoundError as e:
        raise ValueError(f"unknown/unavailable timezone {zone!r}") from e
    candidates = set()
    for fold in (0, 1):
        instant = time.replace(tzinfo=tz, fold=fold).astimezone(UTC)
        if instant.astimezone(tz).replace(tzinfo=None) == time:
            candidates.add(instant)
    if not candidates:
        raise ValueError(f"nonexistent local time {value!r} in {zone}")
    if len(candidates) > 1:
        raise ValueError(f"ambiguous local time {value!r} in {zone}; use an explicit UTC offset")
    return candidates.pop()


def event_uid(event_id: str, title: str, start: datetime, end: datetime) -> str:
    natural_key = f"event:{title}\0{start.isoformat()}\0{end.isoformat()}"
    return str(uuid.uuid5(NAMESPACE, f"id:{event_id}" if event_id else natural_key)) + "@ics-timetable.local"


def escape_text(text: str) -> str:
    # Preserve tabs, convert every form of line break, and reject controls.
    if any(ord(c) < 32 and c not in "\r\n\t" or ord(c) == 127 for c in text):
        raise ValueError("unsupported control character in text")
    return (text.replace("\\", "\\\\").replace("\r\n", "\n").replace("\r", "\n")
            .replace("\n", "\\n").replace(";", "\\;").replace(",", "\\,"))


def load_csv(path: Path, default_zone: str = "UTC") -> list[Event]:
    events, seen = [], set()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        headers = reader.fieldnames or []
        if not REQUIRED.issubset(headers) or set(headers) - (REQUIRED | OPTIONAL) or len(headers) != len(set(headers)):
            raise ValueError("CSV must have title,start,end and optional timezone,id,location,description (no duplicate/unknown columns)")
        for raw in reader:
            row = reader.line_num
            try:
                if None in raw or any(v is None for v in raw.values()):
                    raise ValueError("row has wrong number of columns")
                title = raw["title"].strip()
                if not title:
                    raise ValueError("title cannot be blank")
                location, description = raw.get("location", ""), raw.get("description", "")
                for field in (title, location, description):
                    escape_text(field)
                zone = raw.get("timezone", "").strip() or default_zone
                start = parse_time(raw["start"].strip(), zone)
                end = parse_time(raw["end"].strip(), zone)
                if start >= end:
                    raise ValueError("end must be after start")
                uid = event_uid(raw.get("id", "").strip(), title, start, end)
                if uid in seen:
                    raise ValueError("duplicate event ID or identical title/start/end")
                seen.add(uid)
                events.append(Event(title, start, end, uid, location, description, row))
            except ValueError as exc:
                raise ValueError(f"CSV line {row}: {exc}") from exc
    return sorted(events, key=lambda e: (e.start, e.end, e.uid))


def conflicts(events: list[Event]) -> list[tuple[Event, Event]]:
    active, pairs = [], []
    for event in sorted(events, key=lambda e: (e.start, e.end, e.uid)):
        active = [item for item in active if item.end > event.start]
        pairs.extend((item, event) for item in active)
        active.append(event)
    return pairs


def fold_line(line: str) -> str:
    """Fold at 75 UTF-8 octets without splitting a code point."""
    chunks, current, size = [], "", 0
    for char in line:
        width = len(char.encode("utf-8"))
        if size + width > 75:
            chunks.append(current)
            current, size = " ", 1
        current += char
        size += width
    chunks.append(current)
    return "\r\n".join(chunks)


def timestamp(value: datetime) -> str:
    instant = value.astimezone(UTC)
    return (f"{instant.year:04d}{instant.month:02d}{instant.day:02d}T"
            f"{instant.hour:02d}{instant.minute:02d}{instant.second:02d}Z")


def render_ics(events: list[Event], stamp: datetime | None = None) -> bytes:
    stamp = stamp or datetime.now(UTC)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//ICS Timetable//CSV Export//EN",
             "CALSCALE:GREGORIAN"]
    for event in events:
        lines += ["BEGIN:VEVENT", "UID:" + event.uid, "DTSTAMP:" + timestamp(stamp),
                  "DTSTART:" + timestamp(event.start), "DTEND:" + timestamp(event.end),
                  "SUMMARY:" + escape_text(event.title)]
        if event.location:
            lines.append("LOCATION:" + escape_text(event.location))
        if event.description:
            lines.append("DESCRIPTION:" + escape_text(event.description))
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return ("\r\n".join(map(fold_line, lines)) + "\r\n").encode("utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("output", type=Path, help="output .ics file")
    parser.add_argument("--timezone", default="UTC", help="default IANA timezone for naive date-times")
    parser.add_argument("--strict-conflicts", action="store_true", help="fail without exporting when events overlap")
    parser.add_argument("--force", action="store_true", help="allow replacing an existing output file")
    parser.add_argument("--version", action="version", version="1.0.0")
    args = parser.parse_args(argv)
    try:
        if args.csv.resolve() == args.output.resolve():
            raise ValueError("input and output must be different files")
        events = load_csv(args.csv, args.timezone)
        if not events:
            raise ValueError("CSV has no events")
        pairs = conflicts(events)
        for a, b in pairs:
            print(f"Conflict: lines {a.row} ({a.title!r}) and {b.row} ({b.title!r}) overlap", file=sys.stderr)
        if pairs and args.strict_conflicts:
            print(f"{len(pairs)} conflict(s); no file written.", file=sys.stderr)
            return 3
        data = render_ics(events)
        with args.output.open("wb" if args.force else "xb") as stream:
            stream.write(data)
        print(f"Exported {len(events)} event(s) to {args.output}. {len(pairs)} conflict(s).")
        return 0
    except (OSError, ValueError, OverflowError, csv.Error) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
