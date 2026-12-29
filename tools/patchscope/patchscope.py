"""Summarize local unified Git diffs without interpreting code."""
from __future__ import annotations

import argparse
from dataclasses import dataclass, asdict
import json
from pathlib import Path
import re
import sys

HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?: .*)?$")
GIT_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|\S+')


@dataclass
class File:
    old_path: str
    path: str
    hunks: int = 0
    additions: int = 0
    deletions: int = 0
    binary: bool = False
    status: str = "modified"


def git_unquote(token):
    if not token.startswith('"'):
        return token
    if not token.endswith('"'):
        raise ValueError("unterminated quoted filename")
    data = bytearray()
    i = 1
    while i < len(token)-1:
        ch = token[i]
        if ch != "\\":
            data.extend(ch.encode("utf-8"))
            i += 1
            continue
        i += 1
        if token[i] in "01234567":
            octal = re.match(r"[0-7]{1,3}", token[i:])[0]
            data.append(int(octal, 8))
            i += len(octal)
        else:
            escapes = {"a": "\a", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v", '"': '"', "\\": "\\"}
            data.extend(escapes.get(token[i], token[i]).encode())
            i += 1
    return data.decode("utf-8", errors="replace")


def clean_path(value):
    value = git_unquote(value.strip())
    return value[2:] if value.startswith(("a/", "b/")) else value


def parse(text):
    """Return file sections; reject incomplete hunks and unsupported combined diffs."""
    files = []
    current = None
    old_left = new_left = 0
    binary_payload = False
    for number, line in enumerate(text.split("\n"), 1):
        line = line.rstrip("\r")
        if old_left or new_left:
            if line == r"\ No newline at end of file":
                continue
            if line.startswith(" "):
                old_left -= 1
                new_left -= 1
            elif line.startswith("+"):
                current.additions += 1
                new_left -= 1
            elif line.startswith("-"):
                current.deletions += 1
                old_left -= 1
            else:
                raise ValueError(f"line {number}: incomplete or malformed hunk")
            if min(old_left, new_left) < 0:
                raise ValueError(f"line {number}: hunk line count exceeded")
            continue
        if line.startswith(("diff --cc ", "diff --combined ", "@@@")):
            raise ValueError(f"line {number}: combined diffs are unsupported")
        if line.startswith("diff --git "):
            # Git leaves some space-containing paths unquoted. Prefer the
            # standard a/... b/... boundary, unless a quoted token is used.
            tail = line[len("diff --git "):]
            if tail.startswith('"'):
                first = GIT_TOKEN.match(tail)
                parts = [first[0], tail[first.end():].strip()] if first else []
            elif " b/" in tail:
                a, b = tail.split(" b/", 1)
                parts = [a, "b/"+b]
            elif ' "b/' in tail:
                a, b = tail.split(' "b/', 1)
                parts = [a, '"b/'+b]
            else:
                parts = GIT_TOKEN.findall(tail)
            if len(parts) != 2 or not all(parts):
                raise ValueError(f"line {number}: invalid diff header")
            current = File(clean_path(parts[0]), clean_path(parts[1]))
            files.append(current)
            binary_payload = False
        elif current is None:
            if line.strip():
                raise ValueError(f"line {number}: expected diff --git header")
        elif binary_payload:
            continue
        elif line.startswith("@@"):
            match = HUNK.match(line)
            if not match:
                raise ValueError(f"line {number}: invalid unified hunk header")
            old_left = int(match[2]) if match[2] is not None else 1
            new_left = int(match[4]) if match[4] is not None else 1
            current.hunks += 1
        elif line.startswith("new file mode "):
            current.status = "added"
        elif line.startswith("deleted file mode "):
            current.status = "deleted"
        elif line.startswith("rename from "):
            current.status = "renamed"
            current.old_path = git_unquote(line[len("rename from "):])
        elif line.startswith("rename to "):
            current.path = git_unquote(line[len("rename to "):])
        elif line.startswith("copy from "):
            current.status = "copied"
            current.old_path = git_unquote(line[len("copy from "):])
        elif line.startswith("copy to "):
            current.path = git_unquote(line[len("copy to "):])
        elif line.startswith("--- "):
            value = line[4:].split("\t", 1)[0]
            if value != "/dev/null":
                current.old_path = clean_path(value)
        elif line.startswith("+++ "):
            value = line[4:].split("\t", 1)[0]
            if value != "/dev/null":
                current.path = clean_path(value)
        elif line.startswith("Binary files ") or line == "GIT binary patch":
            current.binary = True
            binary_payload = line == "GIT binary patch"
        elif line.startswith(("+", "-", " ")):
            raise ValueError(f"line {number}: unexpected line outside a hunk")
    if old_left or new_left:
        raise ValueError("end of input: incomplete hunk")
    return files


def summarize(files, max_files=None, max_lines=None, max_file_lines=None):
    total = {"files": len(files), "hunks": sum(f.hunks for f in files),
             "additions": sum(f.additions for f in files),
             "deletions": sum(f.deletions for f in files),
             "binary_files": sum(f.binary for f in files)}
    warnings = []
    changes = total["additions"] + total["deletions"]
    if max_files is not None and len(files) > max_files:
        warnings.append(f"Changed file count {len(files)} exceeds {max_files}")
    if max_lines is not None and changes > max_lines:
        warnings.append(f"Changed line count {changes} exceeds {max_lines}")
    if max_file_lines is not None:
        for f in files:
            if f.additions + f.deletions > max_file_lines:
                warnings.append(f"{f.path}: {f.additions+f.deletions} changed lines exceeds {max_file_lines}")
    return {"totals": total, "files": [asdict(f) for f in files], "warnings": warnings}


def markdown(report):
    t = report["totals"]
    def safe(s):
        return re.sub(r"([\\`*_|<>#\[\]])", r"\\\1", str(s)).replace("\r", r"\r").replace("\n", r"\n")
    lines = ["# Diff review summary", "",
             f"{t['files']} file(s), {t['hunks']} hunk(s), +{t['additions']} / -{t['deletions']}, {t['binary_files']} binary file(s).", "",
             "| Path | Status | Hunks | Added | Removed |",
             "| --- | --- | ---: | ---: | ---: |"]
    for f in report["files"]:
        path = f["path"] if f["old_path"] == f["path"] else f"{f['old_path']} → {f['path']}"
        lines.append(f"| {safe(path)} | {f['status']}{' (binary)' if f['binary'] else ''} | {f['hunks']} | {f['additions']} | {f['deletions']} |")
    lines.extend(["", "## Thresholds", ""])
    lines.extend("- " + safe(w) for w in report["warnings"])
    if not report["warnings"]:
        lines.append("No configured thresholds exceeded.")
    lines.extend(["", "Counts reflect the supplied patch only; they are not a code-quality or security assessment."])
    return "\n".join(lines)


def nonnegative(s):
    v = int(s)
    if v < 0:
        raise argparse.ArgumentTypeError("must be nonnegative")
    return v


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("diff", nargs="?", default="-", help="UTF-8 diff file or '-' for stdin")
    p.add_argument("--format", choices=("markdown", "json"), default="markdown")
    p.add_argument("--max-files", type=nonnegative)
    p.add_argument("--max-lines", type=nonnegative)
    p.add_argument("--max-file-lines", type=nonnegative)
    p.add_argument("--fail-on-warning", action="store_true")
    args = p.parse_args(argv)
    try:
        text = sys.stdin.read() if args.diff == "-" else Path(args.diff).read_text(encoding="utf-8")
        report = summarize(parse(text), args.max_files, args.max_lines, args.max_file_lines)
    except (ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, ensure_ascii=False) if args.format == "json" else markdown(report))
    return int(bool(report["warnings"] and args.fail_on_warning))


if __name__ == "__main__":
    raise SystemExit(main())
