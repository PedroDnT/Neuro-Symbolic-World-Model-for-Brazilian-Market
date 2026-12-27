"""Score the trustee readers on the gold reports.

    python -m src.trustee.score store/gold/trustee --min-precision 0.95 [--reports store/trustee]

It runs the readers in memory on the gold reports of split.csv, compares their facts with settled/ and prints the
scores that RULES.md asks for. It writes nothing. It exits with 1 when the precision of all facts is below the minimum,
when the readers give no fact, and when an input is missing. RULES.md "How it is scored" is the rule. The code of the
readers must not change after the first score: a score after a change is not a test of this set.

Where RULES.md is not exact, this is how it is read:
- `no_rating` counts as a fact, because the list of the states that do not count does not name it.
- The state of a rating must be equal too.
- 1 gold fact matches only 1 given fact. The same fact given twice is 1 right and 1 wrong.
- A fact given with another metric, date or agency is a wrong fact, and the gold fact is a missing one.
- A fact given where the gold has a state that does not count (`not_in_document`, `not_stated`) is wrong.
- "Spaces do not count" removes all spaces. Accents and punctuation count, and so does a null.
- A gold fact marked `picture` is not in the recall. A given fact that matches it is in the precision, as any other.
- A report where the readers give no fact is not a report "with no wrong fact".
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from decimal import Decimal
from fractions import Fraction
from itertools import zip_longest
from pathlib import Path
from typing import Any, Callable, Iterable, NamedTuple, Optional

from src.trustee.read import ReadError, choose, read_reports, refused
from src.trustee.register import SPLIT_NAME, key, read_csv

LISTS = {"instrument": "instruments", "covenant_test": "covenant_tests", "rating_claim": "rating_claims"}
COMPARED = {
    "instrument": ("isin", "issue", "series"),
    "covenant_test": ("state", "comparator", "limit_value", "level", "level_unit"),
    "rating_claim": ("state", "grade", "rating_date"),
}
FACT_STATES = {
    "instrument": (None,),
    "covenant_test": ("read", "no_covenant", "not_received"),
    "rating_claim": ("read", "no_rating"),
}
OTHER_STATES = {
    "instrument": (),
    "covenant_test": ("not_in_document", "unknown_layout"),
    "rating_claim": ("not_stated", "unknown_layout"),
}
UNSCORED = ("result_as_printed", "index_owner", "breach_condition")
LARGEST = "Pentágono"
Row = dict[str, Any]


class ScoreError(Exception):
    """The gold set cannot be used."""


class Pair(NamedTuple):
    """A given fact and the gold fact with its key. 1 of the 2 can be missing."""

    kind: str
    report: str
    given: Optional[Row]
    gold: Optional[Row]
    right: bool


def plain(value: Any) -> Any:
    """A value in the form that is compared."""
    if isinstance(value, str):
        return "".join(value.split()).casefold()
    return Decimal(str(value)) if isinstance(value, (int, float)) else value


def values(kind: str, row: Row) -> tuple:
    return tuple(plain(row[field]) for field in COMPARED[kind])


def fact_key(kind: str, row: Row) -> tuple:
    parts = [row["asset_code"]]
    if kind == "covenant_test":
        parts += [row["metric"], row["metric_as_written"] if row["metric"] == "other" else None, row["period_end"]]
    if kind == "rating_claim":
        parts.append(row["agency"])
    return tuple(map(plain, parts))


def read_gold(gold: Path, reports: list[str]) -> dict[str, dict[str, list[Row]]]:
    """Report -> kind -> rows of settled/, which must have exactly the gold reports of split.csv."""
    files = {path.stem: path for path in (gold / "settled").glob("*.json")}
    if not files or sorted(files) != sorted(reports):
        raise ScoreError(f"{gold}/settled has {len(files)} reports, not the {len(reports)} gold reports of {SPLIT_NAME}")
    found = {}
    for report, path in files.items():
        content = json.loads(path.read_text(encoding="utf-8"))
        if content["report"] != report:
            raise ScoreError(f"{path} is about the report {content['report']}")
        found[report] = {kind: content[name] for kind, name in LISTS.items()}
    return found


def read_given(store: Path, reports: list[str]) -> tuple[dict[str, dict[str, list[Row]]], dict[str, str]]:
    """The same for the readers, with the reason for each report of an unknown layout."""
    tables, unknown = read_reports(store, reports)
    refused(tables)  # a row that read.py would not write stops this command too
    found: dict[str, dict[str, list[Row]]] = {report: {kind: [] for kind in LISTS} for report in reports}
    for kind in LISTS:
        for row in tables[kind]:
            found[f"{row['source_id']}_{row['version']}"][kind].append({**row, "agency": row.get("agency_name")})
    return found, unknown


def facts(kind: str, rows: list[Row]) -> list[Row]:
    if unknown := {row.get("state") for row in rows} - {*FACT_STATES[kind], *OTHER_STATES[kind]}:
        raise ScoreError(f"{kind}: unknown state {unknown}")
    return [row for row in rows if row.get("state") in FACT_STATES[kind]]


def match(kind: str, report: str, given: list[Row], gold: list[Row]) -> list[Pair]:
    """Each fact of the 2 sides, once. Of the facts with 1 key, the equal ones are matched first."""
    sides: dict[tuple, tuple[list[Row], list[Row]]] = defaultdict(lambda: ([], []))
    for side, rows in enumerate((given, gold)):
        for row in facts(kind, rows):
            sides[fact_key(kind, row)][side].append(row)
    pairs = []
    for mine, theirs in sides.values():
        rest = []
        for row in mine:
            equal = next((n for n, other in enumerate(theirs) if values(kind, other) == values(kind, row)), None)
            if equal is None:
                rest.append(row)
            else:
                pairs.append(Pair(kind, report, row, theirs.pop(equal), True))
        pairs += [Pair(kind, report, one, other, False) for one, other in zip_longest(rest, theirs)]
    return pairs


def share(part: int, whole: int) -> str:
    return f"{part}/{whole} = {part / whole:.4f}" if whole else f"{part}/{whole} = none"


def in_picture(row: Optional[Row]) -> bool:
    return bool(row and row.get("picture"))


def line(name: str, pairs: Iterable[Pair]) -> str:
    pairs = list(pairs)
    given = [pair for pair in pairs if pair.given]
    gold = [pair for pair in pairs if pair.gold and not in_picture(pair.gold)]
    return (f"{name:<24} precision {share(sum(pair.right for pair in given), len(given)):<20} "
            f"recall {share(sum(pair.right for pair in gold), len(gold))}")


def show(kind: str, row: Optional[Row]) -> str:
    if row is None:
        return "no such fact"
    return ", ".join(f"{field} {row[field]}" for field in COMPARED[kind]) + f" (page {row['page']})"


def fault(pair: Pair) -> list[str]:
    """The lines about 1 wrong or missing fact."""
    row = pair.given or pair.gold
    names = {"instrument": (), "covenant_test": ("metric", "metric_as_written", "period_end"),
             "rating_claim": ("agency",)}[pair.kind]
    where = ", ".join(str(row[field]) for field in ("asset_code", *names))
    picture = ", in a picture" if in_picture(pair.gold) else ""
    return [f"{'WRONG' if pair.given else 'MISSING'} {pair.report} {pair.kind}: {where}{picture}",
            f"  given: {show(pair.kind, pair.given)}", f"  gold:  {show(pair.kind, pair.gold)}"]


def state_lines(given: dict, gold: dict) -> list[str]:
    """How many asset codes have each state on the 2 sides, and how many have it on both."""
    lines = []
    for kind in ("covenant_test", "rating_claim"):
        for state in FACT_STATES[kind] + OTHER_STATES[kind]:
            sides = [Counter((report, plain(row["asset_code"])) for report, kinds in side.items()
                             for row in kinds[kind] if row["state"] == state) for side in (given, gold)]
            scored = "" if state in FACT_STATES[kind] else ", not in the scores"
            lines.append(f"  {kind} {state}: given {sides[0].total()}, gold {sides[1].total()}, "
                         f"on both sides {(sides[0] & sides[1]).total()}{scored}")
    return lines


def unscored_lines(pairs: list[Pair]) -> list[str]:
    both = [pair for pair in pairs if pair.kind == "covenant_test" and pair.given and pair.gold and pair.gold["metric"]]
    return [f"  {field}: {share(sum(plain(p.given[field]) == plain(p.gold[field]) for p in both), len(both))}"
            for field in UNSCORED]


def score(gold: Path, store: Path, minimum: Fraction, say: Callable[[str], None] = print) -> bool:
    """Print the scores. True when the precision of all facts is at least the minimum."""
    trustees = {key(row): row["trustee"] for row in read_csv(store / SPLIT_NAME) if row["part"] == "gold"}
    reports = choose(store, "all", "gold")
    settled = read_gold(gold, reports)
    given, unknown = read_given(store, reports)
    pairs = [pair for report in reports for kind in LISTS
             for pair in match(kind, report, given[report][kind], settled[report][kind])]

    say(f"{len(reports)} gold reports, {len(unknown)} with a layout that the readers do not know")
    for report, reason in unknown.items():
        say(f"  {report}: {reason}")
    say(line("all facts", pairs))
    for kind in LISTS:
        say(line(kind, (pair for pair in pairs if pair.kind == kind)))
    for trustee, count in sorted(Counter(trustees.values()).items()):
        say(line(f"{trustee} ({count})", (pair for pair in pairs if trustees[pair.report] == trustee)))
    say(line(f"without {LARGEST}", (pair for pair in pairs if trustees[pair.report] != LARGEST)))

    speaking = {pair.report for pair in pairs if pair.given}
    wrong = {pair.report for pair in pairs if pair.given and not pair.right}
    say(f"reports with no wrong fact: {share(len(speaking - wrong), len(reports))}; "
        f"{len(reports) - len(speaking)} reports with no fact given are not counted as such")
    pictures = [pair for pair in pairs if in_picture(pair.gold)]
    say(f"facts in a picture, not in the recall: {len(pictures)}, found {sum(pair.right for pair in pictures)}")
    say("states of the rows:")
    for text in state_lines(given, settled):
        say(text)
    say("fields that are not in the scores, equal in the covenant facts with a metric and the same key:")
    for text in unscored_lines(pairs):
        say(text)
    faults = [pair for pair in pairs if not pair.right]
    say(f"wrong or missing facts: {len(faults)}")
    for pair in faults:
        for text in fault(pair):
            say(text)

    stated = [pair.right for pair in pairs if pair.given]
    passed = bool(stated) and Fraction(sum(stated), len(stated)) >= minimum
    say(f"{'PASS' if passed else 'FAIL'}: precision {share(sum(stated), len(stated))}, minimum {float(minimum)}")
    return passed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score the trustee readers on the gold reports.")
    parser.add_argument("gold", type=Path, help="the gold directory, with settled/")
    parser.add_argument("--min-precision", type=Fraction, default=Fraction("0.95"), help="for example 0.95")
    parser.add_argument("--reports", type=Path, default=Path("store/trustee"), help="the directory of src/trustee")
    args = parser.parse_args(argv)
    try:
        return 0 if score(args.gold, args.reports, args.min_precision) else 1
    except (ScoreError, ReadError) as error:
        print(f"no score: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
