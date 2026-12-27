"""Is every source that exists on a card, and is every card right?

    python -m src.sources.check store/sources [--group company|fund|other]

It prints each failure, and 1 line of coverage for each list. An entry of a list needs a card or an exclusion with a
reason; a named source (named_sources.json) needs a card. With --group only the entries and the files of that group
count.

Exit code: 0 good, 1 a failure, 2 wrong arguments or a damaged list.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Iterator, Optional

from src.sources.cards import GROUPS, Card, Map


def card_problems(card: Card, sources: Map) -> Iterator[str]:
    """What the card format alone cannot see: the lists, the facts and the tables of SILO-BZ."""
    for name in card.covers:
        entry = sources.entries.get(name)
        if entry is None:
            yield f"covers {name}, which is in no list"
        elif entry["group"] != card.group:
            yield f"covers {name}, which belongs to the group {entry['group']}"
        elif card.silo.status == "absent" and entry["silo_tables"]:
            yield f"says absent, but SILO-BZ has {name} in {', '.join(entry['silo_tables'])}"
    if len(set(card.covers)) != len(card.covers):
        yield "covers the same entry 2 times"
    for name in card.silo.tables:
        if name not in sources.tables:
            yield f"names the table {name}, which SILO-BZ does not have"
        elif card.silo.status == "absent":
            yield f"says absent, but the table {name} exists in SILO-BZ"
    for name in sorted({fact.fact for fact in card.facts} - sources.facts.keys()):
        yield f"uses the fact {name}, which is not in lists/facts.json or in a facts_extra.json"


def check(sources: Map, group: Optional[str] = None) -> tuple[list[str], list[str]]:
    """The failures and the lines of coverage."""
    failures = [text for owner, text in sources.problems if group in (None, owner)]
    for card in sources.cards:
        if group in (None, card.group):
            failures += [f"cards/{card.group}/{card.id}.json: {text}" for text in card_problems(card, sources)]
    covered, named = sources.covered(), {entry["id"] for entry in sources.lists["named_sources"]}
    for name in sources.exclusions:
        if group in (None, sources.entries[name]["group"]):
            if covered[name]:
                failures.append(f"exclusions: {name} has a card too")
            if name in named:
                failures.append(f"exclusions: {name} is a named source, it needs a card")
    lines = []
    for title, entries in sources.lists.items():
        mine = [entry["id"] for entry in entries if group in (None, entry["group"])]
        if not mine:
            continue
        missing = [name for name in mine if not covered[name] and name not in sources.exclusions]
        failures += [f"{title}: {name} has no card and no exclusion" for name in missing]
        cards = sum(covered[name] > 0 for name in mine)
        lines.append(f"{title}: {len(mine)} entries, {cards} with a card, {len(mine) - cards - len(missing)} excluded, "
                     f"{len(missing)} missing")
    return failures, lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--group", choices=GROUPS)
    args = parser.parse_args(argv)
    try:
        sources = Map(args.directory)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"the lists cannot be read: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    failures, lines = check(sources, args.group)
    for text in failures + lines:
        print(text)
    cards = sum(args.group in (None, card.group) for card in sources.cards)
    print(f"{'FAILED' if failures else 'OK'}: {cards} cards, {len(failures)} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
