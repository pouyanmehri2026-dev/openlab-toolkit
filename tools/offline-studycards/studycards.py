"""Private, local flashcards with a day-based spaced-repetition schedule."""
from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, dataclass
from datetime import date, timedelta
import json
import os
from pathlib import Path
import sys
import tempfile
import uuid

RATINGS = ("again", "hard", "good", "easy")
SCHEMA = 1
NAMESPACE = uuid.UUID("bb2088c8-1908-4a43-8139-802346a45ad4")


@dataclass(frozen=True)
class Card:
    id: str
    front: str
    back: str
    due: str
    interval: int = 0
    reviews: int = 0
    lapses: int = 0


def card_id(front: str, back: str) -> str:
    return str(uuid.uuid5(NAMESPACE, json.dumps([front, back], ensure_ascii=False)))


def make_card(front: str, back: str, today: date) -> Card:
    front, back = front.strip(), back.strip()
    if not front or not back:
        raise ValueError("Both front and back are required.")
    return Card(card_id(front, back), front, back, today.isoformat())


def parse_day(value: str) -> date:
    result = date.fromisoformat(value)
    if result.isoformat() != value:
        raise ValueError("Use a date in YYYY-MM-DD format.")
    return result


def validated_card(raw: dict) -> Card:
    if not isinstance(raw, dict) or set(raw) != set(Card.__dataclass_fields__):
        raise ValueError("Malformed card record.")
    card = Card(**raw)
    if not all(isinstance(v, str) and v.strip() for v in (card.id, card.front, card.back, card.due)):
        raise ValueError("Invalid card strings.")
    parse_day(card.due)
    if card.id != card_id(card.front, card.back):
        raise ValueError("Invalid card identity.")
    if any(type(n) is not int or n < 0 for n in (card.interval, card.reviews, card.lapses)):
        raise ValueError("Invalid card counters.")
    if card.lapses > card.reviews or card.interval > 3650 or (card.reviews == 0) != (card.interval == 0):
        raise ValueError("Inconsistent card counters.")
    return card


def load_deck(path: Path) -> list[Card]:
    with path.open(encoding="utf-8") as stream:
        raw = json.load(stream)
    if not isinstance(raw, dict) or set(raw) != {"schema", "cards"} or type(raw.get("schema")) is not int or raw["schema"] != SCHEMA or not isinstance(raw.get("cards"), list):
        raise ValueError("Unsupported or damaged deck format.")
    cards = [validated_card(item) for item in raw["cards"]]
    if len({card.id for card in cards}) != len(cards):
        raise ValueError("Duplicate card IDs in deck.")
    return cards


def save_deck(path: Path, cards: list[Card]) -> None:
    """Write a complete sibling temp file, flush, fsync, then atomically replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    name = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                         dir=path.parent, prefix=f".{path.name}.", delete=False) as stream:
            name = Path(stream.name)
            json.dump({"schema": SCHEMA, "cards": [asdict(card) for card in cards]},
                      stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
        name = None
    finally:
        if name is not None:
            name.unlink(missing_ok=True)


def due_cards(cards: list[Card], today: date) -> list[Card]:
    return sorted((c for c in cards if parse_day(c.due) <= today), key=lambda c: (c.due, c.id))


def grade(card: Card, rating: str, today: date) -> Card:
    if rating not in RATINGS:
        raise ValueError(f"Unknown rating {rating!r}.")
    if parse_day(card.due) > today:
        raise ValueError("Card is not due yet.")
    previous = card.interval
    if rating == "again":
        interval = 1
    elif rating == "hard":
        interval = max(1, (previous * 12 + 9) // 10)
    elif rating == "good":
        interval = 3 if previous == 0 else max(3, previous * 2)
    else:
        interval = 5 if previous == 0 else max(5, previous * 3)
    interval = min(3650, interval)
    return Card(card.id, card.front, card.back, (today + timedelta(days=interval)).isoformat(),
                interval, card.reviews + 1, card.lapses + (rating == "again"))


def merge(cards: list[Card], additions: list[Card]) -> tuple[list[Card], int]:
    result = list(cards)
    known = {card.id for card in cards}
    for card in additions:
        if card.id not in known:
            result.append(card)
            known.add(card.id)
    return result, len(result) - len(cards)


def import_csv(path: Path, today: date) -> list[Card]:
    cards = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        headers = reader.fieldnames or []
        if len(headers) != 2 or set(headers) != {"front", "back"}:
            raise ValueError("CSV must have exactly the headers front,back.")
        for raw in reader:
            try:
                if None in raw or any(v is None for v in raw.values()):
                    raise ValueError("Incorrect number of columns.")
                cards.append(make_card(raw["front"], raw["back"], today))
            except ValueError as exc:
                raise ValueError(f"CSV line {reader.line_num}: {exc}") from exc
    return cards


def find(cards: list[Card], key: str) -> Card:
    if not key:
        raise ValueError("Provide a card ID or prefix.")
    matches = [card for card in cards if card.id.startswith(key)]
    if len(matches) != 1:
        raise ValueError(f"Expected one card matching {key!r}; found {len(matches)}.")
    return matches[0]


def update(cards: list[Card], revised: Card) -> list[Card]:
    return [revised if card.id == revised.id else card for card in cards]


def review(cards: list[Card], today: date, path: Path, limit: int) -> None:
    queue = due_cards(cards, today)[:limit]
    if not queue:
        print("No cards due.")
        return
    completed = 0
    try:
        for index, card in enumerate(queue, 1):
            print(f"\n[{index}/{len(queue)}] {card.front}")
            if input("Enter to reveal, q to quit: ").strip().lower() == "q":
                break
            print(f"Answer: {card.back}")
            while True:
                answer = input("Rate again/hard/good/easy (or q): ").strip().lower()
                if answer in RATINGS or answer == "q":
                    break
                print("Choose one of again, hard, good, easy.")
            if answer == "q":
                break
            changed = grade(card, answer, today)
            cards = update(cards, changed)
            save_deck(path, cards)
            completed += 1
            print(f"Next review: {changed.due} ({changed.interval} day(s))")
    except (EOFError, KeyboardInterrupt):
        print("\nSession stopped.")
    print(f"Saved {completed} review(s).")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deck", type=Path, default=Path.home() / ".offline-studycards.json")
    parser.add_argument("--today", help="override today's date (YYYY-MM-DD) for reproducible sessions/tests")
    parser.add_argument("--version", action="version", version="1.0.0")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="create an empty deck; refuses to overwrite")
    add = sub.add_parser("add", help="add one flashcard")
    add.add_argument("front")
    add.add_argument("back")
    imp = sub.add_parser("import", help="add flashcards from CSV")
    imp.add_argument("csv", type=Path)
    sub.add_parser("list", help="list every flashcard")
    sub.add_parser("due", help="list due flashcards")
    sub.add_parser("stats", help="show deck statistics")
    rev = sub.add_parser("review", help="interactive study session")
    rev.add_argument("--limit", type=int, default=20)
    mark = sub.add_parser("grade", help="non-interactively grade one due flashcard")
    mark.add_argument("id", help="full card ID or a unique prefix")
    mark.add_argument("rating", choices=RATINGS)
    args = parser.parse_args(argv)
    try:
        today = parse_day(args.today) if args.today else date.today()
        path = args.deck
        cmd = args.command
        if cmd == "init":
            if path.exists():
                raise ValueError("Deck already exists.")
            save_deck(path, [])
            print(f"Created {path}")
            return 0
        cards = load_deck(path)
        if cmd in ("add", "import"):
            additions = [make_card(args.front, args.back, today)] if cmd == "add" else import_csv(args.csv, today)
            cards, count = merge(cards, additions)
            if count:
                save_deck(path, cards)
            print(f"Added {count}; skipped {len(additions) - count} duplicate(s).")
        elif cmd in ("list", "due"):
            selected = due_cards(cards, today) if cmd == "due" else cards
            for card in selected:
                print(f"{card.id}  due {card.due}  {card.front!r}")
            print(f"{len(selected)} card(s).")
        elif cmd == "stats":
            print(f"Total: {len(cards)} | Due: {len(due_cards(cards, today))} | New: {sum(c.reviews == 0 for c in cards)} | Reviews: {sum(c.reviews for c in cards)}")
        elif cmd == "review":
            if args.limit < 1:
                raise ValueError("Review limit must be positive.")
            review(cards, today, path, args.limit)
        elif cmd == "grade":
            revised = grade(find(cards, args.id), args.rating, today)
            save_deck(path, update(cards, revised))
            print(f"Next review: {revised.due} ({revised.interval} day(s))")
        return 0
    except (OSError, ValueError, OverflowError, csv.Error) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
