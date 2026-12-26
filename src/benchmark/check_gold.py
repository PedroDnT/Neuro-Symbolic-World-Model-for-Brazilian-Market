"""The settled gold: built from the 2 readings and the decisions, and checked.

    python -m src.benchmark.check_gold store/gold --build    write store/gold/settled/ again (never decisions.json)
    python -m src.benchmark.check_gold store/gold            check everything, print each failure and 1 line of counts

store/gold/settled/README.md describes the files; it is written here too, because it holds the counts. The check of the
items, their values, the pairs and the groups are those of src/benchmark/readings.py. Nothing here calls a model.

A build with a problem writes nothing: a stale comparison, a group with no decision or with 2, or a decision that names
something that does not exist.

Exit code: 0 good, 1 a problem, 2 wrong arguments.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable, Optional

from pydantic import ValidationError

from src.benchmark.readings import (
    CHANNELS, SCORED, Entry, Pair, ReadBucket, ReadCovenant, ReadDebtLine, _hash, _hashes, _picture_problem, _plain,
    _records, check_reading, compare, pair_items, readings_dir,
)
from src.extraction.validate import normalize
from src.extraction_v2.check import LISTS, PageText
from src.extraction_v2.readers import NoPages, StoreError, read_text
from src.extraction_v2.schemas import UNIT_FACTORS, parse_number
from src.extraction_v2.writer import Company, OutputError, Store, read_json, write_text
from src.warehouse.periods import calendar_years
from src.warehouse.records import DebtLineRecord, FactRecord, MaturityBucketRecord

COMMAND = "python -m src.benchmark.check_gold"
DECISIONS = "decisions.json"
READ = {"debt_line": ReadDebtLine, "maturity_bucket": ReadBucket, "covenant": ReadCovenant}
# What the scorer pairs (docs/BENCHMARK_ROUND1.md, section 4)
PAIRED = {
    "debt_line": ("amount_brl", "indexer"),
    "maturity_bucket": (
        "amount_basis", "period_basis", "from_months", "to_months", "first_year", "last_year", "amount_brl"),
    "covenant": ("metric", "comparator", "threshold", "level_unit"),
}
# Action of a decision -> the selectors that it can have
ACTIONS = {
    "take_A": ("groups", "unscored"), "take_B": ("groups", "unscored"), "picture_fact": ("groups",),
    "set_aside": ("groups", "agreed", "omitted"),
}
# What a file that a person changed can raise
DAMAGED = (KeyError, TypeError, StopIteration, ValidationError, OutputError)
SELECTORS = ("groups", "agreed", "omitted", "unscored")
SAMPLE = {"covenant": 3, "maturity_bucket": 3, "debt_line": 6}  # the table with the fewest companies chooses first


def _pairing(record: FactRecord) -> dict[str, Any]:
    values = {name: getattr(record, name) for name in PAIRED[record_table(record)]}
    return {name: _plain(value) if isinstance(value, Decimal) else value for name, value in values.items()}


def record_table(record: FactRecord) -> str:
    return record.id_column.removesuffix("_id")


def _kind(decision: dict) -> str:
    return decision.get("decided_by", "owner")


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=1) + "\n"


# --- the build -----------------------------------------------------------------------------------


class Gold:
    """What the readings and the decisions give. It can be written only when `problems` is empty."""

    def __init__(self, store: Store) -> None:
        self.store, self.directory = store, store.directory / "gold"
        self.problems: list[str] = []
        self.companies: dict[int, dict] = {}
        self.aside: dict[str, dict] = {}
        self.pictures: list[dict] = []
        self.copies: Counter = Counter()
        self.decisions = read_json(self.directory / "settled" / DECISIONS)["decisions"]
        self.by_group = {group: one for one in self.decisions for group in one.get("groups", ())}
        self.unused = [(one["id"], kind, selector) for one in self.decisions for kind in SELECTORS[1:]
                       for selector in one.get(kind, ())]
        groups, disagreements = [], []
        for cd_cvm in sorted(store.companies):
            found = self._company(store.companies[cd_cvm])
            groups += found["groups"] if found else []
            disagreements += found["disagreements"] if found else []
        listed = read_json(readings_dir(store) / "disagreements.json")
        self._decisions([group["id"] for group in listed["groups"]])
        complete = len(self.companies) == len(store.companies)
        if complete and (listed["groups"], listed["disagreements"]) != (groups, disagreements):
            self.problems.append("disagreements.json is not what the comparisons give: stale")

    def _decisions(self, groups: list[str]) -> None:
        named = Counter(group for one in self.decisions for group in one.get("groups", ()))
        for group in groups:
            if named[group] != 1:
                self.problems.append(f"{group}: named by {named[group]} decisions, not by 1")
        self.problems += [
            f"decision {self.by_group[group]['id']}: no group {group}" for group in named if group not in groups]
        self.problems += [
            f"decision {name}: the {kind} selector {json.dumps(selector, ensure_ascii=False)} matches nothing"
            for name, kind, selector in self.unused]
        for name, count in Counter(one["id"] for one in self.decisions).items():
            if count > 1:
                self.problems.append(f"decision {name}: the id is there {count} times")
        for one in self.decisions:
            given = {kind for kind in SELECTORS if one.get(kind)}
            if one["action"] not in ACTIONS or not given or given - set(ACTIONS[one["action"]]):
                self.problems.append(
                    f"decision {one['id']}: the action {one['action']} does not go with {sorted(given) or 'nothing'}")

    def _selected(self, kind: str, **facts: Any) -> Optional[dict]:
        """The decision with a selector that is equal to these facts."""
        for one in self.decisions:
            if facts in one.get(kind, ()):
                self.unused = [entry for entry in self.unused if entry != (one["id"], kind, facts)]
                return one
        return None

    def _company(self, company: Company) -> Optional[dict]:
        cd_cvm, directory = company.cd_cvm, readings_dir(self.store) / str(company.cd_cvm)
        if missing := [name for name in ("A.json", "B.json", "comparison.json") if not (directory / name).is_file()]:
            self.problems.append(f"{cd_cvm}: no {' and no '.join(missing)}")
            return None
        hashes, stored = _hashes(directory), read_json(directory / "comparison.json")
        if changed := [name[0] for name, value in hashes.items() if stored.get(name) != value]:
            self.problems.append(
                f"{cd_cvm}: stale comparison, comparison.json was made from another reading {' and '.join(changed)}")
            return None
        checked = {reader: check_reading(directory / f"{reader}.json", self.store) for reader in CHANNELS}
        if bad := [
                f"{cd_cvm} {reader}.json: {problem}" for reader, one in checked.items() for problem in one.problems]:
            self.problems += bad
            return None
        entries = checked["A"].entries, checked["B"].entries
        found = compare(*entries, company)
        if stored != {**hashes, **found}:
            self.problems.append(f"{cd_cvm}: stale comparison, `compare` gives another comparison.json now")
            return None
        gold = {"cd_cvm": cd_cvm, "company": company.name, "id_doc": company.id_doc, **hashes,
                **{name: [] for name in LISTS.values()}}
        group_of = {name: group["id"] for group in found["groups"] for name in group["disagreements"]}
        for pair in pair_items(*entries):
            if pair.kind:
                self._disagreement(company, gold, pair, self.by_group.get(group_of[pair.id]))
            elif one := self._selected("agreed", cd_cvm=cd_cvm, table=pair.table, page=pair.a.record.page):
                for entry in pair.entries:
                    self._set_aside(company, one, "agreed", entry)
            else:
                gold[LISTS[pair.table]].append(self._agreed(cd_cvm, pair))
        for reader in CHANNELS:
            self._omitted(company, reader)
        self.companies[cd_cvm] = gold
        return found

    def _agreed(self, cd_cvm: int, pair: Pair) -> dict:
        item, other, unscored = pair.a.item.model_dump(), pair.b.item.model_dump(), {}
        for name, ours in item.items():
            theirs = other[name]
            words = isinstance(ours, str) and isinstance(theirs, str)
            if (ours or None) == (theirs or None) or (words and normalize(ours) == normalize(theirs)):
                continue
            unscored[name] = {"A": ours, "B": theirs, "took": "A"}
            if one := self._selected("unscored", cd_cvm=cd_cvm, table=pair.table, field=name, A=ours, B=theirs):
                took = one["action"].removeprefix("take_")
                unscored[name] |= {"took": took, "kind": _kind(one), "id": one["id"]}
                item[name] = unscored[name][took]
        return {"id": pair.id, "decision": {"kind": "agreed"}, "values": pair.a.values,
                "pairing": _pairing(pair.a.record), "item": item, "unscored": unscored}

    def _disagreement(self, company: Company, gold: dict, pair: Pair, one: Optional[dict]) -> None:
        action = one["action"] if one else ""  # a group with no decision is a problem already
        if action in ("take_A", "take_B"):
            if entry := pair.a if action == "take_A" else pair.b:  # a reader who gave nothing: no item
                gold[LISTS[pair.table]].append({
                    "id": pair.id, "decision": {"kind": _kind(one), "id": one["id"], "took": entry.reader},
                    "values": entry.values, "pairing": _pairing(entry.record), "item": entry.item.model_dump()})
        for entry in pair.entries:
            if action == "set_aside":
                self._set_aside(company, one, "group", entry)
            elif action == "picture_fact":
                self.pictures.append({
                    "id": f"{pair.id}-{entry.reader}", "cd_cvm": company.cd_cvm, "company": company.name,
                    "table": pair.table, "page": entry.record.page, "reader": entry.reader,
                    "decision": {"kind": _kind(one), "id": one["id"]},
                    "values": entry.values, "pairing": _pairing(entry.record), "item": entry.item.model_dump()})

    def _set_aside(self, company: Company, one: dict, source: str, entry: Entry,
                   refused: Optional[str] = None) -> None:
        """Add 1 form. The same form from the other reader goes to the same entry; from the same reader it is 1 more."""
        form = [one["id"], company.cd_cvm, entry.table, entry.record.page, _pairing(entry.record)]
        self.copies[entry.reader, _hash(form)] += 1
        name = f"{company.cd_cvm}-aside-{_hash([*form, self.copies[entry.reader, _hash(form)]])}"
        new = self.aside.setdefault(name, {
            "id": name, "cd_cvm": company.cd_cvm, "company": company.name, "table": entry.table,
            "page": entry.record.page, "decision": {"kind": _kind(one), "id": one["id"]}, "reason": one["reason"],
            "source": source, "check": {},
            "values": entry.values, "pairing": _pairing(entry.record), "item": entry.item.model_dump()})
        new["check"][entry.reader] = refused or "passed"

    def _omitted(self, company: Company, reader: str) -> None:
        path = self.directory / "omitted" / f"{reader}_{company.cd_cvm}.json"
        chosen: dict[tuple[str, int], tuple[dict, list]] = {}
        for index, one in enumerate(read_json(path) if path.is_file() else []):
            table = next(table for table, name in LISTS.items() if one["table"] in (table, name))
            decision = self._selected("omitted", cd_cvm=company.cd_cvm, table=table, page=one["page"])
            if decision and one["item"] is None:
                self.problems.append(f"{path.name}[{index}]: decision {decision['id']} names it, and it holds no item")
            elif decision:
                item = READ[table].model_validate(one["item"])
                chosen.setdefault((table, one["page"]), (decision, []))[1].append((index, item))
        for (table, _), (decision, items) in chosen.items():
            # The items of 1 table and page alone. With the reading they would claim numbers that it already uses.
            pages = read_text(company.cd_cvm, self.store.pages)
            found, _ = _records([(table, item) for _, item in items], pages, company, reader)
            for position, (index, item) in enumerate(items):
                record, refused = found[position], None
                if isinstance(record, tuple):
                    refused = record[0]
                    try:
                        record = _refused_record(table, item, company, reader)
                    except (KeyError, ValueError) as error:  # a ValidationError is a ValueError
                        self.problems.append(f"{path.name}[{index}]: no values to pair it with: {error}")
                        continue
                entry = Entry(reader, table, index, item, record, [])
                self._set_aside(company, decision, "omitted", entry, refused)

    def files(self) -> dict[str, str]:
        """Name -> text of every file of settled/ except the decisions."""
        aside = sorted(self.aside.values(), key=lambda one: (
            one["cd_cvm"], list(SCORED).index(one["table"]), one["page"], one["id"]))
        return {
            **{f"{cd_cvm}.json": _json(gold) for cd_cvm, gold in self.companies.items()},
            "set_aside.json": _json(aside), "picture_facts.json": _json(self.pictures),
            "SAMPLE.md": _sample(self.companies.values()), "README.md": self._readme()}

    def _readme(self) -> str:
        items = [(table, one["decision"]["kind"]) for gold in self.companies.values()
                 for table, name in LISTS.items() for one in gold[name]]
        asides = list(self.aside.values())
        rows = []
        for table in LISTS:
            kinds = [sum(one == (table, kind) for one in items) for kind in ("agreed", "owner", "session")]
            apart = [sum(one["table"] == table for one in ones) for ones in (asides, self.pictures)]
            rows.append([table, sum(kinds), *kinds, *apart])
        rows.append(["**all**", *(sum(row[column] for row in rows) for column in range(1, 7))])
        return README.format(
            command=COMMAND, companies=len(self.companies),
            table="\n".join(f"| {' | '.join(map(str, row))} |" for row in rows),
            refused=sum("passed" not in one["check"].values() for one in asides),
            session=", ".join(one["id"] for one in self.decisions if _kind(one) == "session") or "none")


def _refused_record(table: str, item: Any, company: Company, reader: str) -> FactRecord:
    """The record of an omitted item that the check refuses: the formula of section 6, "Precision before the check"."""
    if table == "covenant":
        raise ValueError("there is no formula for a covenant that the check refuses")
    written = sum(map(parse_number, item.amounts), Decimal(0))
    factor = UNIT_FACTORS[item.unit]
    written = abs(written) if getattr(item, "printed_as_outflow", False) else written
    common = {
        "cd_cvm": company.cd_cvm, "id_doc": company.id_doc, "page": item.page, "run_id": f"gold-{reader}",
        "quote": item.quote, "amount_brl": written * factor, "amount_as_written": written, "unit_factor": factor,
        "unit_basis": "stated"}
    if table == "debt_line":
        names = ("indexer", "currency", "swapped_to_cdi", "lender", "instrument", "stated_rate")
        return DebtLineRecord(**common, **{name: getattr(item, name) for name in names})
    if item.period_basis == "relative":
        first, last = calendar_years(company.reference_date, item.from_months, item.to_months)
    else:
        first = int(item.first_year) + item.starts_after_first_year
        last = None if item.last_year is None else int(item.last_year)
    names = ("period_label", "period_basis", "from_months", "to_months", "amount_basis", "includes_leases")
    return MaturityBucketRecord(
        **common, first_year=first, last_year=last, **{name: getattr(item, name) for name in names})


# --- the 2 documents -----------------------------------------------------------------------------


COMPARATORS = {"<=": "at most", "<": "less than", ">=": "at least", ">": "more than",
               "not_stated": "no direction printed, limit"}
BASES = {"carrying": "a part of the debt balance", "undiscounted": "cash flows with future interest",
         "not_stated": "the note does not say if future interest is in it"}


def _reais(amount: Optional[str]) -> str:
    return "no amount in reais" if amount is None else f"R$ {Decimal(amount):,}"


def _words(table: str, gold: dict) -> str:
    """What the gold says, for a person."""
    key = gold["pairing"]
    if table == "debt_line":
        return f"{_reais(key['amount_brl'])}, indexer {key['indexer']}"
    if table == "maturity_bucket":
        relative = key["period_basis"] == "relative"
        start, end = (key["from_months"], key["to_months"]) if relative else (key["first_year"], key["last_year"])
        period = f"in {start}" if start == end else f"from {start} on" if end is None else f"from {start} to {end}"
        months = " (months after the balance date)" if relative else ""
        return f"{_reais(key['amount_brl'])} due {period}{months}, {BASES[key['amount_basis']]}"
    limit = _reais(key["threshold"]) if key["level_unit"] == "reais" else f"{key['threshold']} {key['level_unit']}"
    printed = gold["item"]["metric_as_written"]
    return f"{key['metric']} (printed as \"{printed}\"): {COMPARATORS[key['comparator']]} {limit}"


def _sample(companies: Iterable[dict]) -> str:
    """12 agreed items by the lowest hash of their ids, each from a company that has none yet when there is one."""
    every = [(hashlib.sha256(one["id"].encode()).hexdigest(), table, company, one)
             for company in companies for table, name in LISTS.items() for one in company[name]
             if one["decision"]["kind"] == "agreed"]
    every.sort(key=lambda one: one[0])
    chosen, used = {}, set()
    for table, size in SAMPLE.items():
        left = [one for one in every if one[1] == table]
        chosen[table] = []
        while left and len(chosen[table]) < size:
            one = next((one for one in left if one[2]["cd_cvm"] not in used), left[0])
            left.remove(one)
            used.add(one[2]["cd_cvm"])
            chosen[table].append(one)
    lines = ["# 12 agreed items to check by eye", "",
             "Both readers gave these items, so nobody looked at them again. Open the PDF at the page, find the quote,",
             "and compare it with the line \"Gold\". The page is counted from 1 in the PDF file of the notes, as in",
             "the store. They were chosen by the lowest SHA-256 of the item ids, from different companies when",
             "possible, not by their content. Do not write in this file: the check compares it with a fresh build."]
    for number, (_, table, company, one) in enumerate((one for table in LISTS for one in chosen[table]), 1):
        quote = " ".join(one["item"]["quote"].replace("\ufffe", "-").split())
        where = f"{company['company']} ({company['cd_cvm']}), page {one['item']['page']}"
        lines += ["", f"## {number}. {where}: {table.replace('_', ' ')}", "", f"- Quote: `{quote}`",
                  f"- Gold: {_words(table, one)}", f"- Id: `{one['id']}`"]
    return "\n".join(lines) + "\n"


README = """# The settled gold

The answer key of the benchmark (`docs/BENCHMARK_ROUND1.md`, sections 3 and 4). Only `{decisions}` is written by hand.
The other files come from it, from `store/gold/readings/` and from `store/gold/omitted/`, always the same.

| File | What it is |
|---|---|
| `{decisions}` | the decisions on the open cases, with their reasons |
| `<cd_cvm>.json` | the gold of 1 company, and the hashes of the 2 readings |
| `set_aside.json` | the forms that are not scored: they give no point and cost no point |
| `picture_facts.json` | what only a picture prints. Not in the 3 scores. They also work as set-aside entries |
| `SAMPLE.md` | 12 agreed items for the owner to check against the PDF |

## Counts: {{companies}} companies

| Table | Gold items | agreed | by the owner | by the session | Set aside | Picture facts |
|---|---|---|---|---|---|---|
{{table}}

Decisions that the session made and reported to the owner after: {{session}}.

## An item

- `item`: the fields of the reader. `values`: the scored fields, computed by the check of the extractor.
- `pairing`: the fields that section 4 compares. Amounts and limits are exact decimals, written as strings, in reais.
- `decision`: `agreed`, or `owner` or `session` with the id of the decision and the reader that it took.
- `unscored`: the fields that are not scored and that the 2 readers wrote in another way. `took` names the
  reader whose value is in `item`.

In `set_aside.json` the same form from both readers is 1 entry. `check` says for each reader if the form alone
passes the check of the extractor, or the reason why not. The check refuses {{refused}} entries for every reader that
gave them. Their values come from the formula of section 6, "Precision before the check": the sum of the printed
amounts, times the unit that the item says, with no minus sign when `printed_as_outflow` is true. The period is
the one that the item says (1 year later when `starts_after_first_year` is true).

## Change a decision

1. Edit `{decisions}`. Every group of `store/gold/readings/disagreements.json` needs exactly 1 decision.
2. Run `{{command}} store/gold --build`, then the same without `--build`.
   It must exit with 0.
3. Commit the decision and the built files together.

A changed reading needs `python -m src.benchmark.readings compare` first. After the first paid model run
nothing here changes.

## Limits

- Both readers are models of 1 family. An error that both make stays in the gold. `SAMPLE.md` is a small test of this.
- Klabin (12653) prints its rates after swaps, so its indexers are the ones after the swap.
- An item that a reader left out and that no decision names is not here: a model that gives it is wrong.
""".format(decisions=DECISIONS)


# --- the check -----------------------------------------------------------------------------------


def _identity(cd_cvm: int, table: str, one: dict) -> str:
    item = one["item"]
    return json.dumps([cd_cvm, table, item["page"], normalize(item["quote"]), one["pairing"]], sort_keys=True)


def _check_company(gold: Gold, company: Company, elsewhere: dict[str, str]) -> list[str]:
    """The problems of the settled file of 1 company, as it is on the disk."""
    data = read_json(gold.directory / "settled" / f"{company.cd_cvm}.json")
    pages = read_text(company.cd_cvm, gold.store.pages)
    texts = {page.page: PageText(page.text_layer) for page in pages}
    decisions = {one["id"]: one for one in gold.decisions}
    problems, items = [], []
    for table, name in LISTS.items():
        for one in data[name]:
            item, decision = READ[table].model_validate(one["item"]), one.get("decision") or {}
            words = f"{one['id']} (page {item.page}, {' '.join(item.quote.split())[:60]!r})"
            made = decisions.get(decision.get("id"), {})
            if decision != {"kind": "agreed"} and not (
                    made and decision["kind"] == _kind(made) and made["action"] == f"take_{decision.get('took')}"):
                problems.append(f"{words}: no decision that exists")
            if item.page not in texts or not texts[item.page].places(normalize(item.quote)):
                problems.append(f"{words}: the quote is not in the text layer of the page")
            if place := elsewhere.get(_identity(company.cd_cvm, table, one)):
                problems.append(f"{words}: it is also in {place}")
            items.append((table, item, one, words))
    # All together, as 1 answer of a model
    found, _ = _records([(table, item) for table, item, _, _ in items], pages, company, "settled")
    for position, (table, item, one, words) in enumerate(items):
        record = found[position]
        if isinstance(record, tuple):
            problems.append(f"{words}: the check refuses it: {record[0]}: {record[1]}")
        elif (one["values"], one["pairing"]) != (Entry("", table, 0, item, record, []).values, _pairing(record)):
            problems.append(f"{words}: the check gives other values: {_pairing(record)}")
    return problems


def check_gold(gold: Gold) -> list[str]:
    settled, problems, elsewhere = gold.directory / "settled", list(gold.problems), {}
    fresh = gold.files()
    names = {path.name for path in settled.iterdir()} - {DECISIONS}
    expected = {f"{cd_cvm}.json" for cd_cvm in gold.store.companies} | fresh.keys()
    problems += [
        f"settled/{name}: no such file. Run: {COMMAND} store/gold --build" for name in sorted(expected - names)]
    problems += [f"settled/{name}: the build does not write this file" for name in sorted(names - expected)]
    if not gold.problems:
        problems += [f"settled/{name}: not equal to a fresh build. Run: {COMMAND} store/gold --build"
                     for name in sorted(fresh.keys() & names) if (settled / name).read_bytes() != fresh[name].encode()]
    for name in sorted({"set_aside.json", "picture_facts.json"} & names):
        try:
            for one in read_json(settled / name):
                elsewhere[_identity(one["cd_cvm"], one["table"], one)] = name
                if name == "picture_facts.json":
                    pages = read_text(one["cd_cvm"], gold.store.pages)
                    text = next(page.text_layer for page in pages if page.page == one["page"])
                    if problem := _picture_problem(READ[one["table"]].model_validate(one["item"]), text):
                        problems.append(f"{one['id']} (page {one['page']}): not a picture fact: {problem}")
        except DAMAGED as error:
            problems.append(f"settled/{name}: damaged: {type(error).__name__}: {error}")
    for cd_cvm, company in sorted(gold.store.companies.items()):
        if f"{cd_cvm}.json" in names:
            try:
                problems += _check_company(gold, company, elsewhere)
            except DAMAGED as error:
                problems.append(f"settled/{cd_cvm}.json: damaged: {type(error).__name__}: {error}")
    return problems


def _summary(gold: Gold) -> str:
    counts = Counter({name: sum(len(one[name]) for one in gold.companies.values()) for name in LISTS.values()})
    kinds = Counter(one["decision"]["kind"] for company in gold.companies.values() for name in LISTS.values()
                    for one in company[name])
    decided = Counter(map(_kind, gold.decisions))
    tables = ", ".join(f"{counts[name]} {name}" for name in LISTS.values())
    return (f"{len(gold.companies)} companies, {sum(counts.values())} gold items ({tables}; {kinds['agreed']} agreed, "
            f"{kinds['owner']} by the owner, {kinds['session']} by the session), {len(gold.aside)} set aside, "
            f"{len(gold.pictures)} picture facts; "
            f"decisions: {decided['owner']} by the owner, {decided['session']} by the session")


def main(arguments: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog=COMMAND, description=__doc__.split("\n")[0])
    parser.add_argument("gold", type=Path, help="the directory store/gold, beside pages/ and universe_round1.csv")
    parser.add_argument("--build", action="store_true", help="write settled/ again, in place of the check")
    given = parser.parse_args(arguments)
    directory = given.gold.resolve()
    if directory.name != "gold" or not (directory / "settled" / DECISIONS).is_file():
        parser.error(f"{given.gold} is not a directory gold/ with settled/{DECISIONS}")
    try:
        gold = Gold(Store(directory.parent))
        problems = gold.problems if given.build else check_gold(gold)
    except (NoPages, StoreError, OutputError) as error:
        print(error, file=sys.stderr)
        return 1
    for problem in problems:
        print(f"PROBLEM {problem}")
    if given.build and not problems:
        for name, text in gold.files().items():
            write_text(directory / "settled" / name, text)
    print(f"{len(problems) or 'no'} problem{'s' if len(problems) != 1 else ''}: {_summary(gold)}")
    return int(bool(problems))


if __name__ == "__main__":
    sys.exit(main())
