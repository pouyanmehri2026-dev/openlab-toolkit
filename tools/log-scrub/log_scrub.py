"""Local, opt-in log redaction. No third-party dependencies."""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
import re
import stat
import sys
from pathlib import Path

__version__ = "1.0.0"
MAX_BYTES = 32 * 1024 * 1024
RULES = ("token", "email", "ip")

# Intentionally conservative coverage of common ASCII email syntax.
_EMAIL = re.compile(r"(?<![\w.%+\-])(?a:[A-Za-z0-9.!#$%&'*+/?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+)(?![\w@\-])")
_IPV4 = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w]|\.\d)", re.ASCII)
_IPV6 = re.compile(r"(?<![\w:])(?:[0-9A-Fa-f.]*:){2,}[0-9A-Fa-f.%_~\-]*(?![\w:])")
_BEARER = re.compile(r"(?i)(\bbearer[ \t]+)([A-Za-z0-9_~+./=\-]+)")
# Named assignments include common secret keys; preserve the key and whitespace.
_ASSIGN = re.compile(r'''(?ix)(\b(?:api[_-]?key|access[_-]?token|refresh[_-]?token|auth[_-]?token|token|password|passwd|secret|client[_-]?secret|authorization)["']?[ \t]*[:=][ \t]*)(?:"(?:\\.|[^"\\\r\n])*"|'(?:\\.|[^'\\\r\n])*'|\[(?:TOKEN|EMAIL|IP)\]|(?:bearer|basic)[ \t]+[A-Za-z0-9_~+./=\-]+|[^\s,;\]}]+)''')
_JWT = re.compile(r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+(?![A-Za-z0-9_-])")
_PREFIX = re.compile(r"(?<![A-Za-z0-9_-])(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,}|xox[baprs]-[A-Za-z0-9-]{15,}|AKIA[A-Z0-9]{16})(?![A-Za-z0-9_-])")


def scrub(text: str, selected: set[str]) -> tuple[str, dict[str, int]]:
    """Return redacted text and occurrence counts, never original matches."""
    unknown = selected.difference(RULES)
    if unknown:
        raise ValueError("unknown redaction category")
    counts = {rule: 0 for rule in RULES if rule in selected}
    if "token" in selected:
        # Authorization: Bearer X is processed as one assignment. Other bearer
        # strings are processed separately. Contextual quoted values retain quotes.
        def assignment(match: re.Match[str]) -> str:
            prefix = match[1]
            value = match[0][len(prefix):]
            if value.strip(chr(34) + chr(39)) == "[TOKEN]":
                return match[0]
            counts["token"] += 1
            quote = value[:1] if value[:1] in ("'", '"') else ""
            return prefix + quote + "[TOKEN]" + quote

        text = _ASSIGN.sub(assignment, text)
        text, n = _BEARER.subn(lambda m: m[1] + "[TOKEN]", text)
        counts["token"] += n
        for regex in (_JWT, _PREFIX):
            text, n = regex.subn("[TOKEN]", text)
            counts["token"] += n
    if "email" in selected:
        text, counts["email"] = _EMAIL.subn("[EMAIL]", text)
    if "ip" in selected:
        def address(match: re.Match[str]) -> str:
            candidate = match[0]
            # Keep sentence punctuation; validate the rest using stdlib parser.
            stripped = candidate.rstrip(".")
            try:
                ipaddress.ip_address(stripped)
            except ValueError:
                return candidate
            counts["ip"] += 1
            return "[IP]" + candidate[len(stripped):]

        text = _IPV6.sub(address, text)
        text = _IPV4.sub(address, text)
    return text, counts


def _read(path: Path) -> bytes:
    if not path.is_file():
        raise ValueError("source must be a regular file")
    with path.open("rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise ValueError("source must be a regular file")
        data = handle.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("source exceeds the 32 MiB limit")
    return data


def _write_new(path: Path, data: bytes) -> None:
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
    except BaseException:
        # Never mistake a partial output for a successful scrub.
        path.unlink(missing_ok=True)
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="UTF-8 input log (never edited)")
    parser.add_argument("--output", "-o", required=True, type=Path, help="new output file; never overwritten")
    parser.add_argument("--redact", choices=(*RULES, "all"), nargs="+", required=True, help="explicit categories to redact")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    rules = set(RULES) if "all" in args.redact else set(args.redact)
    try:
        raw = _read(args.source)
        result, counts = scrub(raw.decode("utf-8"), rules)
        _write_new(args.output, result.encode("utf-8"))
    except UnicodeError:
        print("error: input must be valid UTF-8", file=sys.stderr)
        return 2
    except FileExistsError:
        print("error: output already exists; nothing overwritten", file=sys.stderr)
        return 2
    except OSError:
        print("error: unable to read source or create output", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"redactions": counts, "total": sum(counts.values())}, sort_keys=True))
    print("Warning: heuristic redaction only. Review output before sharing; privacy is not guaranteed.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
