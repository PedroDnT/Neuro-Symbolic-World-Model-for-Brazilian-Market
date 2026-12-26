"""Compare the ledger of the benchmark with the saved replies and with the cap.

    python -m src.benchmark.check_cost store/benchmark --cap 8

The booked total is added again from the entries. Each entry must be 1 call of a saved run, with the same cost, and
each saved call must have an entry. So a deleted run and a changed cost are both found. A reservation without an end
(a process was killed during a call) counts with its worst case, because the call was perhaps billed.

Exit code: 0 at or under the cap, 1 any problem, 2 wrong arguments.
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Optional

from src.extraction_v2.writer import RUNS, read_json

LEDGER = "ledger.json"


def _call(entry: dict, basis: str) -> tuple:
    return (entry["method"], entry["model"], entry["input_tokens"], entry["output_tokens"], entry[basis],
            Decimal(entry["cost_usd"]))


def check(directory: Path, cap: Decimal) -> tuple[list[str], str]:
    """(problems, 1 line with the total)."""
    ledger = read_json(directory / LEDGER)
    booked = Counter(_call(entry, "basis") for entry in ledger["calls"])
    saved = Counter(_call(call, "cost_basis") for path in directory.glob(f"*/{RUNS}/**/*.json")
                    for call in read_json(path)["calls"])
    total = sum((Decimal(entry["cost_usd"]) for entry in ledger["calls"]), Decimal(0))
    held = sum((Decimal(one["worst_usd"]) for one in ledger["reservations"].values()), Decimal(0))
    problems = []
    if (directory / f"{LEDGER}.lock").exists():
        problems.append(f"{LEDGER}.lock is there: a run is active, or it was killed")
    if Decimal(ledger["total_usd"]) != total:
        problems.append(f"the ledger says US$ {ledger['total_usd']}, and its entries add up to US$ {total}")
    problems += [f"{count} calls in the ledger and in no saved run: {call}" for call, count in (booked - saved).items()]
    problems += [f"{count} calls in a saved run and not in the ledger: {call}"
                 for call, count in (saved - booked).items()]
    if not total + held <= cap:
        problems.append(f"US$ {total} booked and US$ {held} reserved are above the cap of US$ {cap}")
    return problems, (f"US$ {total} booked for {len(ledger['calls'])} calls, US$ {held} reserved by "
                      f"{len(ledger['reservations'])} calls without an end, cap US$ {cap}")


def main(arguments: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.benchmark.check_cost", description=__doc__.split("\n")[0])
    parser.add_argument("directory", type=Path, help="the directory of a round, for example store/benchmark")
    parser.add_argument("--cap", required=True, metavar="USD")
    given = parser.parse_args(arguments)
    try:
        cap = Decimal(given.cap)
    except InvalidOperation:
        parser.error(f"--cap is not an amount: {given.cap}")
    if not cap.is_finite():
        parser.error(f"--cap is not an amount: {given.cap}")
    try:
        problems, found = check(given.directory, cap)
    except (OSError, ValueError, KeyError, TypeError, InvalidOperation) as error:
        problems, found = [f"cannot read the costs: {type(error).__name__}: {error}"], ""
    for problem in problems:
        print(f"error: {problem}", file=sys.stderr)
    if found:
        print(found)
    return int(bool(problems))


if __name__ == "__main__":
    sys.exit(main())
