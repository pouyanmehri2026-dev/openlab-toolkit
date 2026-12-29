"""Command line entry point."""
import argparse
from dataclasses import asdict
import json
import sys

from .core import PGNError, RESULTS, load_pgn, search, study_cards, summarize


def positive(value: str) -> int:
    try:
        integer = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if not 1 <= integer <= 512:
        raise argparse.ArgumentTypeError("must be between 1 and 512")
    return integer


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="chessstudy", description="Offline PGN reports and move-recall cards (no engine)."
    )
    parser.add_argument("--version", action="version", version="ChessStudy 0.1.0")
    sub = parser.add_subparsers(dest="command", required=True)
    for command, help_text in (
        ("inspect", "show every parsed game"),
        ("summary", "count results and recorded opening prefixes"),
        ("search", "find games by tags or result"),
        ("cards", "create next-recorded-move recall cards"),
    ):
        child = sub.add_parser(command, help=help_text)
        child.add_argument("file", help="UTF-8 PGN file (max 8 MiB)")
        child.add_argument("--player", default="", help="player name substring")
        child.add_argument("--opening", default="", help="Opening tag substring")
        child.add_argument("--result", choices=RESULTS, help="result marker")
        if command in ("summary", "cards"):
            child.add_argument("--plies", type=positive, default=6,
                               help="number of prefix plies (default 6)")
    args = parser.parse_args(argv)
    try:
        games = search(load_pgn(args.file), player=args.player,
                       opening=args.opening, result=args.result)
        if args.command == "summary":
            output = summarize(games, args.plies)
        elif args.command == "cards":
            output = study_cards(games, args.plies)
        else:
            output = [asdict(g) for g in games]
        print(json.dumps(output, indent=2, ensure_ascii=True))
    except BrokenPipeError:
        return 0
    except (OSError, PGNError) as error:
        # repr escapes control characters in untrusted paths and data.
        print(f"chessstudy: {str(error)!r}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
