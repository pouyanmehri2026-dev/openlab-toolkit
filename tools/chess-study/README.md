# ChessStudy

**Turn your own PGN collection into searchable local study material.** Find earlier games, count common opening move sequences, and drill the next move that was actually played.

ChessStudy is a small Python library and command-line tool. It uses no engine, external API, account, or runtime dependency.

## Quick start

Requirements: Python 3.10 or later. From the repository directory:

```sh
python -m chessstudy summary examples/study.pgn
python -m chessstudy search examples/study.pgn --opening Italian
python -m chessstudy cards examples/study.pgn --plies 6
```

On Windows you can use `py -3` in place of `python`. The included example contains three original, unfinished practice sequences; it is not a real tournament database.

Optionally install the package from the repository with `python -m pip install .`. If packaging tools are already installed, you can run it straight from source without internet access.

## What it does

| Command | Output |
|---|---|
| `inspect FILE` | Game indexes, headers, recorded mainline moves and result |
| `summary FILE` | Result totals, recorded plies, and most common opening prefixes |
| `search FILE` | Games matching all selected filters |
| `cards FILE` | Next recorded moves after a fixed prefix, including alternate answers |

All commands support `--player NAME`, `--opening TEXT` and `--result RESULT`. Player/opening matches are case-insensitive substrings; opening searches use only the PGN's own Opening tag. Results are exact (`1-0`, `0-1`, `1/2-1/2`, or `*`). Summary and cards accept `--plies N` (one ply is one move by either side).

### Example recall card

Two fixture lines share the prefix `e4 e5 Nf3 Nc6 Bc4 Bc5`. The next recorded moves are:

```json
{
  "prompt": ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5"],
  "recorded_answers": [
    {"move": "O-O", "games": 1},
    {"move": "d3", "games": 1}
  ]
}
```

Use the prompt for recall, then reveal both recorded answers. These are **not engine recommendations**, and a different move could be just as good. Counts are only counts in the loaded file.

Save machine-readable reports for your study workflow:

```sh
python -m chessstudy cards my-games.pgn --player "Your Name" > cards.json
```

## Python library

```python
from chessstudy import load_pgn, search, summarize, study_cards

games = load_pgn("examples/study.pgn")
italian = search(games, opening="Italian")
print(summarize(italian, opening_plies=6))
print(study_cards(italian, context_plies=6))
```

`parse_pgn(text)` also accepts in-memory text. It raises `PGNError` on unsupported input. CLI exits with status 2 and a concise error on invalid input. All JSON strings are escaped for terminal-friendly, machine-readable output.

## Supported PGN subset and limits

- UTF-8 (optional BOM), regular files up to 8 MiB, at most 20,000 games.
- Single tag pairs, standard result markers, SAN-shaped mainline move tokens, move numbers, brace and semicolon comments, numerical annotation glyphs and parenthesized variations (skipped).
- A movetext result marker must end every game. Header/movetext result conflicts, duplicate tags and unsupported tokens are rejected.
- Opening counts use exact recorded prefixes, not opening databases or transposition detection. Short lines and games marked as variants or custom starts are excluded from this statistic and recall cards.
- This is a conservative **text parser, not a legality checker**. It does not replay chess positions, check checkmate, verify FEN or moves, evaluate moves, validate variations, or support every PGN extension. It can accept an illegal move with valid-looking notation. Use a chess-aware validator or engine for that purpose.
- No network calls, analytics, or uploads. Input files are not changed.

## Development

```sh
python -m unittest discover -s tests -v
```

The GitHub Actions workflow runs tests on Python 3.10 and 3.12 on Linux and Windows when pushed. The CI configuration is included but does not claim a hosted run has occurred.

For bug reports, provide a minimal non-sensitive PGN snippet, the command, and actual output. Feature ideas: configurable output formats, optional board-aware legality checking, and import of annotated study positions.

MIT licensed. The sample fixture was authored for this project.
