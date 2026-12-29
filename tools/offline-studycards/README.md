# Offline StudyCards

A small, private flashcard CLI for learning over multiple days. It stores a plain UTF-8 JSON deck on your computer. Python 3.10+ and its standard library are all you need; no network, accounts, or APIs.

## Get started

Run from the extracted project directory (use `python3` on systems where required):

```sh
python studycards.py --deck my-deck.json init
python studycards.py --deck my-deck.json import examples/cards.csv
python studycards.py --deck my-deck.json add "Capital of Japan?" "Tokyo"
python studycards.py --deck my-deck.json stats
python studycards.py --deck my-deck.json review --limit 10
```

All commands take the same optional `--deck` path before the command. If omitted, the deck is `~/.offline-studycards.json`. New decks require explicit `init`. Existing decks are never overwritten by init.

- `list`: see all cards and IDs.
- `due`: see due cards.
- `grade ID good`: non-interactively rate one due card; full ID or unambiguous prefix.
- `review`: press Enter to reveal the answer, then choose a rating; q quits. Every completed rating is saved, including if you quit partway through.
- `import cards.csv`: accepts UTF-8/BOM CSV with exactly `front,back` headers. Quoting is supported; identical trimmed pairs are skipped rather than resetting their learning history.

## Scheduling

Ratings apply from the day of review (system local date by default). For reproducible testing, `--today YYYY-MM-DD` overrides the date before the command.

| Rating | First review | Later reviews |
|---|---:|---|
| again | 1 day | 1 day, count one lapse |
| hard | 1 day | ceil(previous interval x 1.2) |
| good | 3 days | max(3, previous x 2) |
| easy | 5 days | max(5, previous x 3) |

All intervals are capped at 3,650 days. Due cards are sorted by due date then deterministic ID. This is a deliberately transparent, simplified scheduling algorithm, not a claim of equivalence to Anki or other established schedulers. Cards rated again return tomorrow rather than immediately.

Storage uses a temporary sibling file, flush, fsync, and atomic replacement. Invalid/corrupted input is rejected rather than overwritten. Copy the JSON file when the app is closed for backups. The deck is not encrypted, no synchronization is provided, and concurrent writers to the same deck are not supported. There is no graphical interface or automatic notification; run review yourself.

## Tests

```sh
python -m unittest discover -s tests -v
```

MIT licensed. The included sample flashcards are self-authored demonstration material.
