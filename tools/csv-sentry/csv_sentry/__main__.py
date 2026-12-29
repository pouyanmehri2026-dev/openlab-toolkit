"""Command line entry point."""
import argparse
import json
import sys
from .core import load_schema, scan


def main(argv=None):
    parser = argparse.ArgumentParser(prog="csv-sentry", description="Profile and validate CSV locally")
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("profile", "validate"):
        p = sub.add_parser(command)
        p.add_argument("file")
        if command == "validate":
            p.add_argument("--schema", required=True)
        p.add_argument("--delimiter", default=",")
        p.add_argument("--encoding", default="utf-8-sig")
        p.add_argument("--max-rows", type=int)
        p.add_argument("--max-issues", type=int, default=20)
    args = parser.parse_args(argv)
    try:
        schema = load_schema(args.schema) if args.command == "validate" else None
        report = scan(args.file, schema=schema, delimiter=args.delimiter, encoding=args.encoding,
                      max_rows=args.max_rows, max_issues=args.max_issues)
        print(json.dumps(report, indent=2, ensure_ascii=True))
        return 1 if report["issue_count"] else 0
    except (OSError, UnicodeError, LookupError, ValueError, TypeError) as exc:
        print(f"csv-sentry: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
