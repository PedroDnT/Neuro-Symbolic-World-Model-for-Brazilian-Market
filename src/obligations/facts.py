"""The table of the facts of a store that models read, with the status of each, as docs/PLAN_OBLIGATIONS_SCALE.md says.

    python -m src.obligations.facts --store store/obligations_all --out store/benchmark_obligations_all

agreed: every model gives it and the check proves it. to_review: only 1 model gives it, or an alarm moved it here.
refused: the check refuses the item of a model. An alarm never changes a value. Writes STORE/facts.csv. No model call.
"""
from __future__ import annotations

import argparse
import csv
import re
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

from src.extraction_v2.writer import read_json
from src.obligations.check import check
from src.obligations.gold import _facts, filings, read_pages
from src.obligations.run import _same
from src.obligations.schemas import Obligations

ALWAYS_REVIEW = {"share_financing", "share_repurchase", "other"}  # the tests hold too few of these
COLUMNS = ["id_doc", "company", "status", "reason", "models", "kind", "measure", "period", "value", "page", "quote"]

OPEN = 10**6  # the end, in months, of a period without an end


def _months(period: str, reference: date) -> tuple[int, int] | None:
    """The period as months after the reference date, or None for years after a date that does not end a year."""
    basis, start, end = period.split()
    if basis == "relative":
        return int(start), OPEN if end == "None" else int(end)
    if reference.month != 12:
        return None
    return max(0, (int(start) - 1 - reference.year) * 12), OPEN if end == "None" else (int(end) - reference.year) * 12


def _sums(schedule: list[tuple[int, int, dict]], start: int, end: int) -> list[Decimal]:
    """The amounts that the schedule gives from start to end: 1 for each chain of its periods that fills it with no hole."""
    if start == end:
        return [Decimal(0)]
    return [Decimal(row["value"]) + rest for first, last, row in schedule if first == start and last <= end
            for rest in _sums(schedule, last, end)]


def _disagree(one: list[tuple[int, int, dict]], other: list[tuple[int, int, dict]]) -> int | None:
    """The first month from which 2 schedules of the same lease differ by more than 2 %, or None."""
    common = sorted({m for a, b, _ in one for m in (a, b)} & {m for a, b, _ in other for m in (a, b)})
    for i, start in enumerate(common):
        for end in common[i + 1:]:
            here, there = _sums(one, start, end), _sums(other, start, end)
            if here and there:
                if all(abs(a - b) * 50 > max(a, b) for a in here for b in there):
                    return start
                break  # the shortest stretch that both fill agrees: go on from the next one
    # A whole schedule that ends, while the other has an amount after its end: the label of its last period is wrong.
    # A lone current part is no schedule.
    for short, long in ((one, other), (other, one)):
        end = max(b for _, b, _ in short)
        if 12 < end < OPEN and _sums(short, 0, end) and any(a >= end and Decimal(row["value"]) for a, _, row in long):
            return max(a for a, b, _ in short if b == end)
    return None


def _printed(text: str) -> set[int]:
    """The whole numbers of a text in Brazilian format, without a sign: 1.234 is 1234, and 12,5 is no whole number."""
    return {int(one.replace(".", "")) for one in re.findall(r"(?<![\d.,])(?:\d{1,3}(?:\.\d{3})+|\d+)(?![.,]?\d)", text)}


def _total(schedule: list[tuple[int, int, dict]], text: str) -> tuple[Decimal, bool, int] | None:
    """The total of an undiscounted schedule that its page prints, whether the models gave all its periods, and its
    unit, or None. The periods must fill the time from the reference date on, each month once."""
    amounts = [Decimal(row["value"]) for *_, row in schedule]
    if len(schedule) < 2 or _sums(schedule, 0, max(end for _, end, _ in schedule)) != [sum(amounts)]:
        return None
    quotes, page = {row.get("quote") for *_, row in schedule}, _printed(text)
    for unit in (1, 1000, 10**6):
        if any(amount % unit for amount in amounts):
            continue
        given = int(sum(amounts) / unit)
        if any(given + rounding in page for rounding in (0, -1, 1)):
            return given * Decimal(unit), True, unit
        # 1 line holds the whole schedule: it can print the total and a last period that the models did not give
        line = _printed(schedule[0][2]["quote"]) if len(quotes) == 1 and None not in quotes else set()
        whole = [one for one in line if one - given in line and one - given > 0]
        if len(whole) == 1:
            return whole[0] * Decimal(unit), False, unit
    return None


def _fits(total: tuple[Decimal, bool, int] | None, balances: list[Decimal], text: str) -> bool:
    """The page prints a lease balance, and the interest that leads from it to the total of the schedule."""
    if total is None or not total[1]:
        return False
    unit, page = total[2], _printed(text)
    return any(balance % unit == 0 and int(balance / unit) in page and (interest := int((total[0] - balance) / unit)) >= 100
               and any(interest + rounding in page for rounding in (0, -1, 1)) for balance in balances)


def alarms(rows: list[dict], debt: Decimal, reference: date, texts: dict[int, str] | None = None) -> None:
    """Move the agreed rows that an alarm names to to_review. rows: the facts of 1 filing. reference: its date.
    texts: the text of each page, which can tell which of 2 schedules fits the lease balance."""
    def move(row: dict, reason: str) -> None:
        if row["status"] == "agreed":
            row["status"], row["reason"] = "to_review", reason

    # A schedule with a year that is not after the reference date has wrong year labels, or is of another year.
    stale = {row["page"] for row in rows if row["kind"] == "lease_maturity" and row["reason"].startswith("period_before_reference")}
    for row in rows:
        if row["kind"] == "lease_maturity" and row.get("page") in stale:
            move(row, "a line of this schedule has a year that is not after the reference date")
    money = [row for row in rows if row["status"] != "refused" and row["measure"] != "term_days" and row["value"] != ""]
    kinds = defaultdict(set)
    for row in money:
        kinds[row["value"]].add(row["kind"])
    for row in money:
        value = Decimal(row["value"])
        if value > debt:
            move(row, "larger than the filed debt")
        if any(value and Decimal(other["value"]) == value * 1000 or Decimal(other["value"]) * 1000 == value and value
               for other in money if other["kind"] == row["kind"]):
            move(row, "1,000 times another amount of this kind")
        if row["kind"] != "lease_maturity" and len(kinds[row["value"]] - {"lease_maturity"}) > 1:
            move(row, "the same amount stands in 2 kinds")
    balances = [Decimal(row["value"]) for row in money if row["kind"] == "lease" and row["measure"] == "balance"]
    sums = balances + [a + b for i, a in enumerate(balances) for b in balances[i + 1:]]
    carrying = defaultdict(list)
    for row in money:
        if row["kind"] == "lease_maturity" and row["measure"] == "carrying" and row["status"] == "agreed":
            carrying[row["period"].split()[0]].append(row)

    def adds_up(schedule: list[dict]) -> bool:
        total = sum(Decimal(row["value"]) for row in schedule)
        return any(abs(total - balance) * 50 <= balance for balance in sums)  # within 2 %

    # A filing can print the current part apart, in months, and only the rest by year: the 2 together are 1 schedule.
    # But a rest that starts inside those 12 months has doubtful years, and stays for a review.
    current = [row for row in carrying["relative"] if row["period"] == "relative 0 12"]
    after = all(int(row["period"].split()[1]) > reference.year + (reference.month == 12) for row in carrying["calendar"])
    if len(carrying["relative"]) == 1 and current and carrying["calendar"] and after and not adds_up(carrying["calendar"]) \
            and adds_up(carrying["calendar"] + current):
        carrying = {"both": carrying["calendar"] + current}
    for schedule in carrying.values():
        if schedule and not adds_up(schedule):
            for row in schedule:
                move(row, "the periods do not add up to a lease balance")
    # 2 schedules of 1 filing that do not agree: when no page says which is right, both wait from the first difference on.
    tables, disputed = defaultdict(list), []
    for row in money:
        if row["kind"] == "lease_maturity" and row["status"] == "agreed" and (months := _months(row["period"], reference)):
            tables[row["measure"], row.get("page"), row["period"].split()[0]].append((*months, row))
    for schedule in tables.values():  # or 1 schedule with 2 amounts for 1 period
        twice = [start for i, (start, end, row) in enumerate(schedule) for first, last, other in schedule[i + 1:]
                 if (start, end) == (first, last) and abs(Decimal(row["value"]) - Decimal(other["value"])) * 50 > Decimal(row["value"])]
        disputed += [row for _, end, row in schedule if twice and end > min(twice)]
    # The page can tell which undiscounted schedule is right: its total, less the interest that the page prints, is the balance.
    # Then a schedule with another total is the wrong one, however small the difference is, and the right one does not wait.
    whole = defaultdict(list)
    for row in money:  # with the periods that only 1 model gives: the check proves them too
        if row["kind"] == "lease_maturity" and row["measure"] == "undiscounted" and (months := _months(row["period"], reference)):
            whole[row["measure"], row.get("page"), row["period"].split()[0]].append((*months, row))
    totals = {key: _total(schedule, (texts or {}).get(key[1], "")) for key, schedule in whole.items()}
    right = [key for key, total in totals.items() if _fits(total, balances, (texts or {}).get(key[1], ""))]
    wrong = {key for key, total in totals.items() if total and key not in right and right
             and all(abs(total[0] - totals[one][0]) * 1000 > total[0] for one in right)}
    for key in wrong:
        for *_, row in whole[key]:
            move(row, "another schedule of this filing fits the lease balance, and this one does not")
    names = [name for name in tables if name not in wrong]
    for i, name in enumerate(names):
        for second in names[i + 1:]:
            if name[0] != second[0]:
                continue
            if name[0] == "carrying":  # each adds up to its own balance: they are 2 different leases
                own = [{b for b in balances if abs(sum(Decimal(row["value"]) for *_, row in tables[key]) - b) * 50 <= b}
                       for key in (name, second)]
                if own[0] and own[1] and not own[0] & own[1]:
                    continue
            start = _disagree(tables[name], tables[second])
            if start is not None:
                disputed += [row for key in (name, second) for _, end, row in tables[key] if end > start]
    for row in disputed:
        move(row, "2 schedules of this filing do not agree")
    # A period that starts after a hole in its schedule: the filing often prints the label of the last period badly.
    # It comes last, so that the sum above still sees the whole schedule.
    schedules = defaultdict(list)
    for row in money:
        if row["kind"] == "lease_maturity":
            basis, start, end = row["period"].split()
            schedules[row.get("page"), row["measure"], basis].append((int(start), end, row))
    for (_, _, basis), periods in schedules.items():
        step = 1 if basis == "calendar" else 0  # years are inclusive, months are not
        for start, _, row in periods:
            before = [int(end) for first, end, _ in periods if first < start and end != "None"]
            if before and max(before) + step < start:
                move(row, "the schedule has a hole before this period")


def table(store: Path, out: Path, debts: dict[int, Decimal]) -> list[dict]:
    directories, result = sorted(path for path in out.iterdir() if path.is_dir()), []
    for filing in filings(store).values():
        pages = read_pages(filing, store / "pages")
        proven, refused = [], {}
        for directory in directories:
            model, facts, seen = directory.name, [], set()
            for call in read_json(directory / f"{filing.id_doc}.json")["calls"]:
                if call["value"] is None:
                    continue
                reading = Obligations.model_validate(call["value"])
                checked = check(reading, pages, reference_date=filing.reference_date)
                for key, fact in _facts(checked):
                    if key not in seen:
                        seen.add(key)
                        facts.append((key, fact))
                for problem in checked.problems:
                    words = problem.split()
                    if words[0] == "item":
                        item = reading.items[int(words[1])]
                        key = (item.kind, item.measure, item.page, item.quote)
                        refused.setdefault(key, (model, problem.split(":", 1)[1].strip()))
                    elif words[:2] == ["lease", "maturity"]:
                        item = reading.lease_maturities[int(words[2].rstrip(":"))]
                        key = ("lease_maturity", item.amount_basis, item.page, item.quote)
                        refused.setdefault(key, (model, problem.split(":", 1)[1].strip()))
            for key, fact in facts:
                same = next((one for one in proven if _same(one["key"], key) and model not in one["models"]), None)
                if same:
                    same["models"].append(model)
                else:
                    proven.append({"key": key, "fact": fact, "models": [model]})
        rows, done = [], set()
        for one in proven:
            key, fact, lease = one["key"], one["fact"], one["key"][0] == "lease_maturity"
            all_give = len(one["models"]) == len(directories)
            reason = "only 1 model gives it" if not all_give else "a kind with too few cases" if key[0] in ALWAYS_REVIEW else ""
            rows.append({"status": "to_review" if reason else "agreed", "reason": reason, "models": " ".join(one["models"]),
                         "kind": key[0], "measure": key[1], "period": " ".join(map(str, key[2:-1])) if lease else "",
                         "value": "" if key[-1] is None else key[-1], "page": fact["page"], "quote": fact["quote"]})
            done.add((key[0], key[1], fact["page"], fact["quote"]))
        for key, (model, reason) in refused.items():
            if key not in done:
                rows.append({"status": "refused", "reason": reason, "models": model, "kind": key[0], "measure": key[1],
                             "period": "", "value": "", "page": key[2], "quote": key[3]})
        alarms(rows, debts[filing.id_doc], filing.reference_date, {page.page: page.text_layer for page in pages})
        result += [{"id_doc": filing.id_doc, "company": filing.name, **row} for row in rows]
    return result


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m src.obligations.facts", description=__doc__.split("\n")[0])
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    given = parser.parse_args()
    debts = {}
    for path in (given.store.parent / "universe_round1.csv", given.store.parent / "obligations_new" / "sample.csv"):
        with open(path, encoding="utf-8", newline="") as handle:
            debts |= {int(row["id_doc"]): Decimal(row["debt_brl"]) for row in csv.DictReader(handle)}
    rows = table(given.store, given.out, debts)
    with open(given.store / "facts.csv", "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print({status: sum(row["status"] == status for row in rows) for status in ("agreed", "to_review", "refused")})


if __name__ == "__main__":
    main()
