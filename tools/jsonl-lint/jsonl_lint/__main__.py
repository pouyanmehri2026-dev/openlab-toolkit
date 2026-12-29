import argparse
import json
import sys
from .core import lint, repair, load_schema, DEFAULT_LIMIT

def main(argv=None):
    parser = argparse.ArgumentParser(prog="jsonl-lint", description="Stream and check JSON Lines locally")
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("check", "repair"):
        p = sub.add_parser(command)
        p.add_argument("source")
        p.add_argument("--schema")
        p.add_argument("--max-issues", type=int, default=20)
        p.add_argument("--max-line-bytes", type=int, default=DEFAULT_LIMIT)
        if command == "repair":
            p.add_argument("destination")
            p.add_argument("--drop-blank", action="store_true")
            p.add_argument("--drop-invalid", action="store_true")
    args = parser.parse_args(argv)
    try:
        opts = dict(schema=load_schema(args.schema) if args.schema else None,
                    max_issues=args.max_issues, max_line_bytes=args.max_line_bytes)
        if args.command == "check":
            report = lint(args.source, **opts)
            status = 1 if report["invalid_records"] else 0
        else:
            report = repair(args.source, args.destination, drop_blank=args.drop_blank,
                            drop_invalid=args.drop_invalid, **opts)
            status = 0 if report["output_created"] else 1
        print(json.dumps(report, indent=2, ensure_ascii=True))
        return status
    except (OSError, ValueError, RecursionError, TypeError) as exc:
        print(f"jsonl-lint: {exc}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    sys.exit(main())
