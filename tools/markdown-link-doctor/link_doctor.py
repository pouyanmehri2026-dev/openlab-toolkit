"""Offline local-link checks for Markdown repositories."""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import unquote, urlsplit

MARKDOWN = {".md", ".markdown"}
SKIP = {".git", ".venv", "venv", "node_modules", "__pycache__"}
INLINE = re.compile(r"(?<!\\)\]\(\s*")
REFERENCE_DEF = re.compile(r"^\s{0,3}\[([^\]]+)\]:\s*(.+)")
REFERENCE_USE = re.compile(r"(?<!\\)\[([^\]\n]+)\]\[([^\]\n]*)\]")
ATX = re.compile(r"^\s{0,3}#{1,6}(?:\s+|$)(.*)")
SETEXT = re.compile(r"^\s{0,3}(?:=+|-+)\s*$")
HTML_ID = re.compile(r"""<(?:a|h[1-6])\b[^>]*\b(?:id|name)\s*=\s*["']([^"']+)["']""", re.I)


@dataclass(frozen=True)
class Issue:
    file: str
    line: int
    target: str
    kind: str


def visible_lines(text, *, mask_inline=True):
    """Mask fenced and inline code, preserving line indices."""
    fence = None
    for line in text.splitlines():
        m = re.match(r"^\s{0,3}(`{3,}|~{3,})(.*)$", line)
        if fence:
            if m and m[1][0] == fence[0] and len(m[1]) >= len(fence) and not m[2].strip():
                fence = None
            yield ""
        elif m:
            fence = m[1]
            yield ""
        elif line.startswith(("    ", "\t")):
            yield ""
        elif mask_inline:
            yield re.sub(r"(`+)(.*?)\1", lambda m: " " * len(m[0]), line)
        else:
            yield line


def destination(s, start=0):
    """Return a Markdown destination, supporting balanced parentheses."""
    i = start
    if i < len(s) and s[i] == "<":
        end = s.find(">", i + 1)
        return s[i+1:end] if end >= 0 else None
    out = []
    depth = 0
    while i < len(s):
        ch = s[i]
        if ch == "\\" and i + 1 < len(s) and s[i+1] in "()<> \\":
            out.append(s[i+1])
            i += 2
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            if depth == 0:
                break
            depth -= 1
        elif ch.isspace() and not depth:
            break
        out.append(ch)
        i += 1
    return "".join(out) if depth == 0 else None


def links(text):
    lines = list(visible_lines(text))
    definitions = {}
    for number, line in enumerate(lines, 1):
        m = REFERENCE_DEF.match(line)
        if m:
            target = destination(m[2].lstrip())
            definitions.setdefault(" ".join(m[1].casefold().split()), target)
            if target:
                yield number, target
    for number, line in enumerate(lines, 1):
        if REFERENCE_DEF.match(line):
            continue
        for match in INLINE.finditer(line):
            if "[" not in line[:match.start()]:
                continue
            target = destination(line, match.end())
            if target:
                yield number, target
        for match in REFERENCE_USE.finditer(line):
            key = " ".join((match[2] or match[1]).casefold().split())
            if key not in definitions:
                yield number, None, "[" + key + "]"


def slug(text):
    text = re.sub(r"\s+#+\s*$", "", text.strip())
    text = re.sub(r"!?(\[([^\]]+)\])\([^)]*\)", r"\2", text)
    text = re.sub(r"<[^>]*>", "", text).lower()
    return "".join("-" if c.isspace() else c for c in text
                   if c in "-_" or c.isspace() or unicodedata.category(c)[0] in "LMN")


def anchors(text):
    found, generated = set(), set()
    previous = ""
    for line in visible_lines(text, mask_inline=False):
        found.update(HTML_ID.findall(line))
        m = ATX.match(line)
        title = m[1] if m else previous if SETEXT.match(line) and previous else None
        if title:
            base = slug(title)
            candidate, suffix = base, 1
            while candidate in generated:
                candidate = f"{base}-{suffix}"
                suffix += 1
            generated.add(candidate)
            found.add(candidate)
        previous = line.strip() if line.strip() and not m and not SETEXT.match(line) else ""
    return found


def inside(root, target):
    return target == root or root in target.parents


def check(root):
    root = Path(root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("root must be a directory")
    issues, cache = [], {}
    files = 0
    for current, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not (Path(current)/d).is_symlink())
        for name in sorted(names):
            source = Path(current)/name
            if source.suffix.lower() not in MARKDOWN or source.is_symlink():
                continue
            display = source.relative_to(root).as_posix()
            try:
                if not source.is_file():
                    continue
                text = source.read_text(encoding="utf-8-sig")
            except (OSError, UnicodeError):
                issues.append(Issue(display, 0, "", "unreadable"))
                continue
            files += 1
            for record in links(text):
                line, raw = record[:2]
                if raw is None:
                    issues.append(Issue(display, line, record[2], "undefined_reference"))
                    continue
                try:
                    parsed = urlsplit(raw)
                    if parsed.scheme or parsed.netloc or raw.startswith("//"):
                        continue
                    path = unquote(parsed.path)
                    if "\\" in path:
                        raise ValueError("backslashes are not portable")
                    target = (root/path.lstrip("/") if path.startswith("/") else source.parent/path) if path else source
                    target = target.resolve()
                    kind = None
                    if not inside(root, target):
                        kind = "outside_root"
                    elif not target.exists():
                        kind = "missing_path"
                    elif parsed.fragment and target.is_file() and target.suffix.lower() in MARKDOWN:
                        if target not in cache:
                            cache[target] = anchors(target.read_text(encoding="utf-8-sig"))
                        if unquote(parsed.fragment) not in cache[target]:
                            kind = "missing_anchor"
                    if kind:
                        issues.append(Issue(display, line, raw, kind))
                except (ValueError, RuntimeError, OSError, UnicodeError):
                    issues.append(Issue(display, line, raw, "invalid_target"))
    return files, issues


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", default=".")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    try:
        count, issues = check(args.root)
    except (ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps({"files_checked": count, "issues": [asdict(i) for i in issues]}, indent=2, ensure_ascii=False))
    else:
        for i in issues:
            print(f"{i.file}:{i.line}: {i.kind}: {i.target}")
        print(f"Checked {count} Markdown files; {len(issues)} issue(s).")
    return int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())
