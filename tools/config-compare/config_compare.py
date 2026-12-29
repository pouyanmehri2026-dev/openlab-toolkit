"""Compare local JSON and TOML settings without displaying values by default."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import re
import sys
import tomllib
from pathlib import Path
from typing import Any

__version__ = "1.0.0"
MAX_BYTES = 16 * 1024 * 1024
SECRET = re.compile(r"password|passwd|passphrase|token|secret|apikey|accesskey|privatekey|credential|authorization|cookie|clientkey", re.I)
MISSING = object()


def likely_secret(key: str) -> bool:
    normalized = re.sub(r"[^a-zA-Z0-9]", "", key)
    return bool(SECRET.search(normalized)) or normalized.lower() in {"auth", "pwd", "key"}


def pointer(path: tuple[str, ...]) -> str:
    """RFC 6901 JSON Pointer. Empty string identifies the document root."""
    return "".join("/" + p.replace("~", "~0").replace("/", "~1") for p in path)


def _duplicate_safe(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate JSON keys are ambiguous")
        out[key] = value
    return out


def _nonfinite(_: str) -> None:
    raise ValueError("non-finite JSON numbers are not supported")


def _finite_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("non-finite JSON numbers are not supported")
    return number


def load(path: Path) -> Any:
    if not path.is_file():
        raise ValueError("input must be a regular file")
    with path.open("rb") as handle:
        raw = handle.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("input exceeds 16 MiB limit")
    suffix = path.suffix.lower()
    if suffix == ".json":
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_duplicate_safe, parse_constant=_nonfinite, parse_float=_finite_float)
    if suffix == ".toml":
        return tomllib.loads(raw.decode("utf-8"))
    raise ValueError("only .json and .toml are supported")


def _equal(a: Any, b: Any) -> bool:
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_equal(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, float) and math.isnan(a):
        return math.isnan(b)
    return a == b


def _visible(value: Any, redact: bool) -> Any:
    if isinstance(value, dict):
        return {key: "[REDACTED]" if redact and likely_secret(key) else _visible(item, redact) for key, item in sorted(value.items())}
    if isinstance(value, list):
        return [_visible(item, redact) for item in value]
    if isinstance(value, (dt.datetime, dt.date, dt.time)):
        return {"$toml_type": type(value).__name__, "value": value.isoformat()}
    if isinstance(value, float) and not math.isfinite(value):
        return {"$toml_type": "float", "value": str(value)}
    return value


def compare(before: Any, after: Any, *, show_values: bool = False, redact: bool = True) -> list[dict[str, Any]]:
    """Return changes in deterministic key/index order, without mutating inputs."""
    changes: list[dict[str, Any]] = []

    def record(a: Any, b: Any, path: tuple[str, ...], sensitive: bool) -> None:
        kind = "added" if a is MISSING else "removed" if b is MISSING else "changed"
        change: dict[str, Any] = {"kind": kind, "path": pointer(path)}
        if show_values:
            for label, item in (("before", a), ("after", b)):
                if item is not MISSING:
                    change[label] = "[REDACTED]" if sensitive else _visible(item, redact)
        changes.append(change)

    def visit(a: Any, b: Any, path: tuple[str, ...], sensitive: bool = False) -> None:
        if a is MISSING or b is MISSING:
            record(a, b, path, sensitive)
            return
        if sensitive:
            # Hide nested paths under likely secret fields, not just value strings.
            if not _equal(a, b):
                record(a, b, path, True)
            return
        if isinstance(a, dict) and isinstance(b, dict):
            for key in sorted(a.keys() | b.keys()):
                visit(a.get(key, MISSING), b.get(key, MISSING), path + (key,), redact and likely_secret(key))
        elif isinstance(a, list) and isinstance(b, list):
            for i in range(max(len(a), len(b))):
                visit(a[i] if i < len(a) else MISSING, b[i] if i < len(b) else MISSING, path + (str(i),))
        elif not _equal(a, b):
            record(a, b, path, False)

    visit(before, after, ())
    return changes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--show-values", action="store_true", help="display values; inspect before sharing")
    parser.add_argument("--no-redact", action="store_true", help="disable likely-secret protection (not recommended)")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    try:
        changes = compare(load(args.before), load(args.after), show_values=args.show_values, redact=not args.no_redact)
    except (OSError, ValueError, UnicodeError, RecursionError, OverflowError):
        # Parse exception messages may contain potentially sensitive source text.
        print("error: unable to compare inputs (check file access, size, format, and syntax)", file=sys.stderr)
        return 2
    if args.show_values or args.no_redact:
        print("Warning: report may contain secrets. Review before sharing.", file=sys.stderr)
    if args.format == "json":
        print(json.dumps({"changes": changes, "total": len(changes)}, ensure_ascii=True, sort_keys=True, indent=2, allow_nan=False))
    else:
        for change in changes:
            path = json.dumps(change["path"], ensure_ascii=True)
            fields = "".join(f" {key}={json.dumps(change[key], ensure_ascii=True, sort_keys=True, allow_nan=False)}" for key in ("before", "after") if key in change)
            print(f"{change['kind'].upper():7} {path}{fields}")
        print(f"{len(changes)} change(s)")
    return 1 if changes else 0


if __name__ == "__main__":
    raise SystemExit(main())
