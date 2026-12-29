"""Small, conservative PGN metadata parser for local study workflows.

This module recognizes standard SAN-shaped text but does not replay a board.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import re
from pathlib import Path
from typing import Iterable

MAX_BYTES = 8 * 1024 * 1024
MAX_GAMES = 20_000
RESULTS = ("1-0", "0-1", "1/2-1/2", "*")
_TAG = re.compile(r'\[\s*([A-Za-z0-9_]+)\s+"((?:[^"\\\r\n]|\\["\\])*)"\s*\]')
_SAN = re.compile(
    r'(?:O-O(?:-O)?|0-0(?:-0)?|[KQRBN][a-h]?[1-8]?x?[a-h][1-8]'
    r'|(?:[a-h]x)?[a-h][1-8](?:=[QRBN])?)[+#]?[!?]{0,2}\Z'
)
_WORD = re.compile(r'[^\s{}();\[\]$]+')
_NUMBER = re.compile(r'\d+\.(?:\.\.)?')
_NAG = re.compile(r'\$\d+')
_ESCAPED = re.compile(r'\\(["\\])')


class PGNError(ValueError):
    """Input is outside the supported PGN text format."""


@dataclass(frozen=True)
class Game:
    index: int
    headers: dict[str, str]
    moves: tuple[str, ...]
    result: str

    def player_matches(self, query: str) -> bool:
        query = query.casefold()
        return any(query in self.headers.get(side, "").casefold()
                   for side in ("White", "Black"))


def _tokens(text: str):
    """Yield mainline tags and movetext; skip comments, NAGs and variations."""
    pos, depth = 0, 0
    while pos < len(text):
        c = text[pos]
        if c.isspace():
            pos += 1
            continue
        if c == "%" and (pos == 0 or text[pos - 1] == "\n"):
            end = text.find("\n", pos)
            pos = len(text) if end < 0 else end + 1
            continue
        if c == ";":
            end = text.find("\n", pos)
            pos = len(text) if end < 0 else end + 1
            continue
        if c == "{":
            end = text.find("}", pos + 1)
            if end < 0:
                raise PGNError("Unclosed brace comment")
            pos = end + 1
            continue
        if c == "(":
            depth += 1
            if depth > 256:
                raise PGNError("Variation nesting exceeds 256")
            pos += 1
            continue
        if c == ")":
            if depth == 0:
                raise PGNError("Unmatched variation closing parenthesis")
            depth -= 1
            pos += 1
            continue
        if c == "[" and not depth:
            m = _TAG.match(text, pos)
            if not m:
                raise PGNError(f"Malformed tag at character {pos + 1}")
            yield ("tag", m.group(1), _ESCAPED.sub(r"\1", m.group(2)))
            pos = m.end()
            continue
        if c == "$":
            m = _NAG.match(text, pos)
            if not m:
                raise PGNError(f"Malformed NAG at character {pos + 1}")
            pos = m.end()
            continue
        m = _NUMBER.match(text, pos)
        if m:
            pos = m.end()
            continue
        m = _WORD.match(text, pos)
        if not m:
            raise PGNError(f"Unexpected character at {pos + 1}")
        if not depth:
            yield ("word", m.group())
        pos = m.end()
    if depth:
        raise PGNError("Unclosed variation")


def parse_pgn(text: str) -> list[Game]:
    """Parse game headers, recorded mainline SAN tokens, and results.

    A result marker is required for each game (including '*' for unfinished
    games), and must match its Result tag if present. No board validation.
    """
    if len(text.encode("utf-8")) > MAX_BYTES:
        raise PGNError(f"Input exceeds {MAX_BYTES // (1024*1024)} MiB")
    text = text.removeprefix("\ufeff")
    games: list[Game] = []
    headers: dict[str, str] = {}
    moves: list[str] = []
    for token in _tokens(text):
        if token[0] == "tag":
            _, key, value = token
            if moves:
                raise PGNError(f"Game {len(games)+1}: missing result before tag {key}")
            if key in headers:
                raise PGNError(f"Game {len(games)+1}: duplicate tag {key}")
            headers[key] = value
        else:
            word = token[1]
            if word in RESULTS:
                if headers.get("Result", word) != word:
                    raise PGNError(f"Game {len(games)+1}: result tag and movetext disagree")
                if not headers and not moves:
                    raise PGNError("Result marker without headers or moves")
                if len(games) >= MAX_GAMES:
                    raise PGNError(f"Input exceeds {MAX_GAMES} games")
                games.append(Game(len(games)+1, headers, tuple(moves), word))
                headers, moves = {}, []
            elif _SAN.fullmatch(word):
                moves.append(word.rstrip("!?").replace("0", "O"))
            else:
                raise PGNError(f"Game {len(games)+1}: unsupported SAN token {word!r}")
    if headers or moves:
        raise PGNError(f"Game {len(games)+1}: missing result marker")
    return games


def load_pgn(path: str | Path) -> list[Game]:
    """Read a UTF-8 regular file, limiting input size."""
    path = Path(path)
    if not path.is_file():
        raise PGNError("Input must be a regular file")
    with path.open("rb") as file:
        data = file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise PGNError(f"Input exceeds {MAX_BYTES // (1024*1024)} MiB")
    try:
        return parse_pgn(data.decode("utf-8-sig"))
    except UnicodeDecodeError as error:
        raise PGNError("Input is not UTF-8") from error


def search(games: Iterable[Game], *, player: str = "", opening: str = "",
           result: str | None = None) -> list[Game]:
    """Filter case-insensitive player/Opening tag substrings, exact result."""
    return [
        g for g in games
        if (not player or g.player_matches(player))
        and (not opening or opening.casefold() in g.headers.get("Opening", "").casefold())
        and (result is None or g.result == result)
    ]


def _positive(value: int) -> None:
    if value < 1:
        raise ValueError("Ply count must be positive")


def _standard_start(game: Game) -> bool:
    return not (
        "FEN" in game.headers or game.headers.get("SetUp") == "1"
        or game.headers.get("Variant", "Standard").casefold() not in ("standard", "chess")
    )


def summarize(games: Iterable[Game], opening_plies: int = 6) -> dict:
    """Count results and common recorded move prefixes for standard starts."""
    _positive(opening_plies)
    games = list(games)
    results = Counter(g.result for g in games)
    prefixes = Counter(g.moves[:opening_plies] for g in games
                       if _standard_start(g) and len(g.moves) >= opening_plies)
    return {
        "games": len(games),
        "results": {r: results[r] for r in RESULTS},
        "recorded_plies": sum(len(g.moves) for g in games),
        "opening_prefix_plies": opening_plies,
        "opening_prefixes": [
            {"moves": list(prefix), "games": count}
            for prefix, count in sorted(prefixes.items(), key=lambda p: (-p[1], p[0]))
        ],
        "opening_excluded_games": len(games) - sum(prefixes.values()),
    }


def study_cards(games: Iterable[Game], context_plies: int = 6) -> list[dict]:
    """Collect next recorded moves after a common prefix (not best moves)."""
    _positive(context_plies)
    cards: dict[tuple[str, ...], Counter[str]] = {}
    for g in games:
        if _standard_start(g) and len(g.moves) > context_plies:
            prefix = g.moves[:context_plies]
            cards.setdefault(prefix, Counter())[g.moves[context_plies]] += 1
    return [
        {
            "prompt": list(prefix),
            "recorded_answers": [
                {"move": move, "games": count}
                for move, count in sorted(next_moves.items(), key=lambda p: (-p[1], p[0]))
            ],
        }
        for prefix, next_moves in sorted(cards.items())
    ]
