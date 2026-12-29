"""Deterministic, read-only command-line interface."""
import argparse
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import stat
import sys
from typing import List

from . import __version__
from .scanner import Finding, scan_text

DEFAULT_EXCLUDED = frozenset({".git", ".hg", ".svn", ".venv", "venv",
                              "node_modules", "__pycache__", ".pytest_cache"})
DEFAULT_MAX_BYTES = 2 * 1024 * 1024


@dataclass(frozen=True)
class Notice:
    path: str
    reason: str


@dataclass
class Report:
    files_scanned: int
    findings: List[Finding]
    skipped: List[Notice]
    errors: List[Notice]


def read_file(path: Path, report: Report, max_bytes: int, mixed_script: bool):
    try:
        # Never open devices, sockets, FIFOs or symlinks.
        mode = path.lstat().st_mode
        if stat.S_ISLNK(mode):
            report.skipped.append(Notice(str(path), "symlink"))
            return
        if not stat.S_ISREG(mode):
            report.skipped.append(Notice(str(path), "non-regular file"))
            return
        # The limit is enforced on bytes read, not only reported file size.
        with path.open("rb") as stream:
            data = stream.read(max_bytes + 1)
    except OSError as exc:
        report.errors.append(Notice(str(path), f"read failed (errno {exc.errno})"))
        return
    if len(data) > max_bytes:
        report.skipped.append(Notice(str(path), "size limit exceeded"))
        return
    if b"\0" in data:
        report.skipped.append(Notice(str(path), "NUL-containing / unsupported encoding"))
        return
    try:
        content = data.decode("utf-8")
    except UnicodeDecodeError:
        report.skipped.append(Notice(str(path), "not valid UTF-8"))
        return
    report.files_scanned += 1
    report.findings.extend(scan_text(content, str(path), mixed_script))


def scan_paths(paths, max_bytes, exclude_dirs, mixed_script):
    report = Report(0, [], [], [])
    seen = set()

    def visit(path: Path, explicit: bool = False):
        key = os.path.abspath(path)
        if key in seen:
            return
        seen.add(key)
        try:
            file_mode = path.lstat().st_mode
        except OSError as exc:
            report.errors.append(Notice(str(path), f"cannot access (errno {exc.errno})"))
            return
        if stat.S_ISDIR(file_mode):
            if not explicit and path.name in exclude_dirs:
                report.skipped.append(Notice(str(path), "excluded directory"))
                return
            try:
                children = sorted(path.iterdir(), key=lambda p: p.name)
            except OSError as exc:
                report.errors.append(Notice(str(path), f"cannot list (errno {exc.errno})"))
                return
            for child in children:
                visit(child)
        else:
            read_file(path, report, max_bytes, mixed_script)

    for path in paths:
        visit(Path(path), explicit=True)
    return report


def safe_path(path: str) -> str:
    # ASCII-only (including escape sequences for terminal controls, backslashes,
    # non-ASCII filenames and surrogate escapes from the filesystem).
    return json.dumps(path, ensure_ascii=True)


def positive_int(value):
    try:
        size = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a positive integer") from exc
    if size < 1 or size >= sys.maxsize:
        raise argparse.ArgumentTypeError("must be a positive integer smaller than sys.maxsize")
    return size


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="rtl-guard",
        description="Read-only scanner for bidi controls and selected mixed-script lookalikes.",
    )
    parser.add_argument("paths", nargs="+", help="files or directories")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--bidi-only", action="store_true", help="only detect bidi controls")
    parser.add_argument("--max-bytes", type=positive_int, default=DEFAULT_MAX_BYTES,
                        help="maximum file size (default: 2097152 bytes)")
    parser.add_argument("--exclude-dir", action="append", default=[], metavar="NAME",
                        help="additional directory basename to skip (repeatable)")
    parser.add_argument("--fail-on-skipped", action="store_true",
                        help="exit 2 if any path was skipped")
    args = parser.parse_args(argv)
    report = scan_paths(args.paths, args.max_bytes,
                        DEFAULT_EXCLUDED | set(args.exclude_dir), not args.bidi_only)

    if args.format == "json":
        print(json.dumps(asdict(report), indent=2, ensure_ascii=True))
    else:
        for finding in report.findings:
            extra = (f" resembles ASCII {finding.resembles!r}"
                     if finding.resembles else "")
            print(f"{safe_path(finding.path)}:{finding.line}:{finding.column}: "
                  f"{finding.rule} {finding.codepoint} {finding.name}{extra}")
        for notice in report.skipped:
            print(f"SKIP {safe_path(notice.path)}: {notice.reason}", file=sys.stderr)
        for notice in report.errors:
            print(f"ERROR {safe_path(notice.path)}: {notice.reason}", file=sys.stderr)
        print(f"Scanned {report.files_scanned} file(s); {len(report.findings)} finding(s); "
              f"{len(report.skipped)} skipped; {len(report.errors)} error(s).",
              file=sys.stderr)
    if report.errors or (args.fail_on_skipped and report.skipped):
        return 2
    return 1 if report.findings else 0
