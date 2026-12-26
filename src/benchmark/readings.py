"""The 2 independent readings of the located pages: their format, their check and their comparison.

    python -m src.benchmark.readings pages <cd_cvm> --channel text|image    what a reader reads
    python -m src.benchmark.readings find <cd_cvm> <page> <number>...       the text-layer lines with these numbers
    python -m src.benchmark.readings check <file>...                        every problem of a reading
    python -m src.benchmark.readings compare [<cd_cvm>...]                  comparison.json and disagreements.json
    python -m src.benchmark.readings report                                 counts, agreement and sums

store/gold/readings/README.md describes the files. Nothing here calls a model or the network.

The check
    The items have the fields of `Extraction`, and src/extraction_v2/check.py turns them into records, with the same
    page text, reference date and filed debt as for a model. So an item that passes has the values that the same
    answer of a model gets. 1 thing is stricter: an amount whose unit is not known is a problem here, not a null.

    A picture_only item cannot be checked against the text layer. Its numbers must be missing there. The rest of the
    check runs on a page made of the reader's own words (unit, period labels, names, quote), so it proves that the
    item agrees with itself and never that the page prints it.

The comparison
    Pairs    Equal in all scored fields first, then near misses (_closeness). Each item is in 1 pair at most, and the
             same place of the page goes before another page.
    Groups   Every disagreement is in exactly 1 group, and 1 group is 1 question for the owner (_group).
    Ids      A hash of page, quote and scored values. The order of the items, the notes and the fields that are not
             scored do not change it. A change of what the owner decided on gives a new id, so that an old decision
             cannot be applied to it.

Exit code: 0 good, 1 a problem, 2 wrong arguments.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from functools import cached_property
from pathlib import Path
from typing import Any, Iterable, Literal, Optional

from pydantic import BaseModel, ConfigDict, ValidationError

from src.extraction.validate import normalize
from src.extraction_v2.check import LISTS, PageText, check, declared_units, read_numbers
from src.extraction_v2.readers import NoPages, Page, StoreError, model_input, read_text
from src.extraction_v2.schemas import (
    CovenantItem, DebtLineItem, Extraction, MaturityBucketItem, parse_level, parse_number,
)
from src.extraction_v2.writer import Company, Store, write_json
from src.pages.cache import STORE_DIR
from src.pages.images import image_path
from src.warehouse.records import FactRecord

COMMAND = "python -m src.benchmark.readings"
CHANNELS = {"A": "text", "B": "image"}
SCORED = {
    "debt_line": ("amount", "indexer"),
    "maturity_bucket": ("amount_basis", "period", "amount"),
    "covenant": ("metric", "comparator", "threshold"),
}
SMALL = {
    "debt_line": ("page", "currency", "lender", "instrument", "stated_rate", "swapped_to_cdi"),
    "maturity_bucket": ("page", "period_label", "includes_leases"),
    "covenant": ("page", "metric_as_written", "current_level", "test_frequency", "instrument", "compliance_status"),
}
SAME_DEBT = Decimal("0.25")  # 2 tables whose sums differ by this part or less can show the same debt
SAME_SUM = Decimal("0.01")  # a total against its parts, with rounding
LOOK_AT = (Decimal("0.8"), Decimal("1.1"))  # debt lines against the filed debt
MAX_ROW_LINES = 6  # a table line that the text layer breaks
VIRTUAL = 1_000_000  # added to the number of a page that holds the words of picture_only items


# --- the format ----------------------------------------------------------------------------------


class _Read(BaseModel):
    # Strict: "57" is not a page number.
    model_config = ConfigDict(extra="forbid", strict=True)

    note: Optional[str] = None  # a doubt of the reader, in 1 sentence
    picture_only: bool = False  # the text layer does not print the numbers, because the table is a picture


class ReadDebtLine(DebtLineItem, _Read):
    pass


class ReadBucket(MaturityBucketItem, _Read):
    pass


class ReadCovenant(CovenantItem, _Read):
    pass


class Reading(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    reader: Literal["A", "B"]
    channel: Literal["text", "image"]
    cd_cvm: int
    id_doc: int
    pages: list[int]
    debt_lines: list[ReadDebtLine]
    maturity_buckets: list[ReadBucket]
    covenants: list[ReadCovenant]

    def items(self) -> Iterable[tuple[str, int, Any]]:
        for table, name in LISTS.items():
            for index, item in enumerate(getattr(self, name)):
                yield table, index, item


@dataclass(eq=False)
class Entry:
    """1 accepted item with its record."""

    reader: str
    table: str
    index: int  # position in its list of the file
    item: Any
    record: FactRecord
    spans: list[tuple[int, int]]  # where the text layer prints the quote. Empty for picture_only
    copy: int = 1  # 2 for the second item of a reader with the same page, quote and scored values

    @cached_property
    def values(self) -> dict[str, Optional[str]]:
        """The scored fields as text, equal only when the facts are equal."""
        record = self.record
        if self.table == "debt_line":
            return {"amount": _plain(record.amount_brl), "indexer": record.indexer}
        if self.table == "maturity_bucket":
            if record.period_basis == "relative":
                period = f"months {record.from_months}-{'' if record.to_months is None else record.to_months}"
            elif record.first_year == record.last_year:
                period = str(record.first_year)
            else:
                period = f"{record.first_year}-{record.last_year or ''}"
            return {"amount_basis": record.amount_basis, "period": period, "amount": _plain(record.amount_brl)}
        return {"metric": record.metric, "comparator": record.comparator,
                "threshold": f"{_plain(record.threshold)} {record.level_unit}"}

    @property
    def amount(self) -> Decimal:
        return getattr(self.record, "amount_brl", None) or Decimal(0)

    @cached_property
    def key(self) -> str:
        quote = normalize(self.record.quote)
        return _hash([self.record.cd_cvm, self.table, self.reader, self.record.page, quote, self.values, self.record.occurrence, self.copy])

    def small(self, name: str) -> Any:
        value = getattr(self.item if name == "stated_rate" else self.record, name)
        return _plain(value) if isinstance(value, Decimal) else value or None if isinstance(value, str) else value

    def shown(self) -> dict:
        return {"index": self.index, "values": self.values, "item": self.item.model_dump()}


def _plain(value: Optional[Decimal]) -> Optional[str]:
    return None if value is None else format(value.normalize(), "f")


def _hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]


# --- the check -----------------------------------------------------------------------------------


@dataclass
class Checked:
    """What the check says about 1 file. `entries` is only complete when there is no problem."""

    reading: Optional[Reading] = None
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    entries: list[Entry] = field(default_factory=list)


# What a reader can do about a reason of src/extraction_v2/check.py. The other reasons speak for themselves.
HINTS = {
    "quote_too_short": "add the text of the same row: its name, lender or period",
    "quote_too_long": "quote only the row or the sentence that holds the numbers",
    "quote_cuts_number": "start and end the quote at a whole number or word",
    "quote_ambiguous": "make the quote longer, so that it is on the page only once",
    "amount_not_in_quote": "copy the whole row, with every number of the item",
    "threshold_not_in_quote": "the quote must hold the limit",
    "level_not_in_quote": "the quote must hold the level, or current_level is null",
    "amount_is_a_dash": "a dash is zero: leave it out of amounts, or leave the item out",
    "number_already_used": "1 printed number is 1 item: keep the item that is right",
    "duplicate": "the page prints it once: keep 1 item",
    "unit_not_copied": "copy into unit_as_written the words of the page that give the unit",
    "unit_unknown": "give unit and unit_as_written as a page prints them. When no page prints a unit, write not_stated and null: "
                    "the filed debt shows it when the reading has all the debt",
    "label_not_on_page": "copy period_label as the page prints it",
    "comparator_not_stated": "the quote must hold the word or sign that gives the direction. When the page prints none, "
                             "write not_stated",
    "limit_not_stated": "the quote must hold the word that shows the limit, such as \"limite\"",
    "prior_year_table": "use the table of the reference date",
}
QUOTE_PROBLEMS = ("quote_not_on_page", "amount_not_in_quote", "threshold_not_in_quote", "level_not_in_quote")


def _no_double_keys(pairs: list[tuple[str, Any]]) -> dict:
    names = [name for name, _ in pairs]
    if double := sorted({name for name in names if names.count(name) > 1}):
        raise ValueError(f"the key {double[0]!r} is there twice in 1 object: the first value would be lost")
    return dict(pairs)


def _printed(item: Any) -> list[str]:
    """The numbers of an item, as printed."""
    if isinstance(item, CovenantItem):
        return [item.threshold] + ([] if item.current_level is None else [item.current_level])
    return item.amounts


def _values(numbers: list[str]) -> list[Decimal]:
    """The sizes of printed numbers. One that cannot be read is left to check()."""
    found = []
    for number in numbers:
        try:
            found.append(abs(parse_number(number)))
        except ValueError:
            pass
    return found


def _picture_problem(item: Any, text: str) -> Optional[str]:
    """Why an item is not picture_only: the text layer of its page prints it."""
    on_page = {abs(number.value) for number in read_numbers(text) if number.value is not None and not number.fault}
    numbers = _values(_printed(item))
    # A number that the text layer breaks ("3. 733.660") is not on the page: no quote could prove it.
    if all(number in on_page for number in numbers) if numbers else normalize(item.quote) in normalize(text):
        return "the text layer of the page prints these numbers. When it is the same row, set picture_only to false and copy its line"
    return None


def _virtual_pages(items: list[tuple[str, Any]], pages: list[Page]) -> tuple[list[Page], list[int]]:
    """Pages made of the reader's words, and for each item the number of its page.

    Items share a page when they can be of 1 table: the check reads the rows of a schedule together. Each covenant
    has a page of its own, because words above a limit can give its direction.
    """
    keys: dict[Any, int] = {}
    rows: dict[int, dict[str, tuple[str, list[str]]]] = defaultdict(dict)
    numbers = []
    for table, item in items:
        quote = " ".join(item.quote.split())
        key = (item.page, table, item.unit, item.unit_as_written, quote if table == "covenant" else None)
        number = keys.setdefault(key, item.page + VIRTUAL * (len(keys) + 1))
        numbers.append(number)
        names = [getattr(item, name, None) for name in ("period_label", "lender", "instrument", "metric_as_written")]
        _, heading = rows[number].setdefault(normalize(quote), (quote, []))
        heading += [name for name in names if name and name not in heading and normalize(name) not in normalize(quote)]
    made = []
    for key, number in keys.items():
        lines = [key[3] or ""]
        for quote, heading in rows[number].values():
            lines += [";", " ; ".join(" ".join(name.split()) for name in heading), quote]
        made.append(Page(cd_cvm=pages[0].cd_cvm, id_doc=pages[0].id_doc, page=number, text_layer="\n".join(lines), model_text=""))
    return made, numbers


def _is_record_of(record: FactRecord, table: str, item: Any) -> bool:
    if record.page != item.page or normalize(record.quote) != normalize(item.quote) or getattr(record, "instrument", None) != (
            getattr(item, "instrument", None) or None):
        return False
    if table == "covenant":
        names = ("metric", "metric_as_written", "comparator", "level_unit", "test_frequency", "compliance_status")
        level = None if item.current_level is None else parse_level(item.current_level)
        in_reais = item.level_unit == "reais"
        limits = (record.threshold_as_written, record.current_level_as_written) if in_reais else (record.threshold, record.current_level)
        same = all(getattr(record, name) == getattr(item, name) for name in names)
        return same and limits == (parse_level(item.threshold), level)
    amount = sum(_values(item.amounts), Decimal(0)) if item.amounts else None
    if record.amount_as_written not in (amount, None):
        return False
    if table == "debt_line":
        return (record.indexer, record.currency, record.lender, record.swapped_to_cdi) == (
            item.indexer, item.currency or None, item.lender or None, item.swapped_to_cdi)
    return (record.amount_basis, record.includes_leases, normalize(record.period_label)) == (
        item.amount_basis, item.includes_leases, normalize(item.period_label))


def _records(items: list[tuple[str, Any]], pages: list[Page], company: Company, reader: str):
    """For each item its record or (reason, detail), and the warnings: what extraction_v2 says about these items."""
    lists: dict[str, list[tuple[int, Any]]] = {table: [] for table in LISTS}
    for position, (table, item) in enumerate(items):
        lists[table].append((position, item))
    answer = Extraction.model_validate({
        name: [item.model_dump(exclude={"note", "picture_only"}) for _, item in lists[table]] for table, name in LISTS.items()})
    result = check([answer], pages, run_id=f"gold-{reader}", reference_date=company.reference_date, reader="text",
                   filed_debt=company.filed_debt)
    found: dict[int, Any] = {lists[drop.table][drop.index][0]: (drop.reason, drop.detail) for drop in result.drops}
    for table, numbered in lists.items():
        records = list(result.records[table])
        for position, item in numbered:
            if position not in found:
                # check() does not say which item a record comes from. 2 records that fit the same item are equal.
                fit = [number for number, record in enumerate(records) if _is_record_of(record, table, item)]
                if not fit:
                    raise AssertionError(f"no record for the accepted {table} on page {item.page}: {item.quote[:60]!r}")
                record = records.pop(fit[0])
                found[position] = record
    return found, [f"{code}: {detail}" for code, detail in result.warnings
                   if code not in ("debt_lines_against_filed_debt", "amount_without_unit")]  # said in another way below


def check_reading(path: Path, store: Store) -> Checked:
    """Check 1 file. Every problem names the item and says what is wrong with it."""
    path, checked = Path(path), Checked()
    try:
        text = path.read_text(encoding="utf-8")
        json.loads(text, object_pairs_hook=_no_double_keys)
        reading = checked.reading = Reading.model_validate_json(text)
    except ValidationError as error:
        checked.problems = [
            f"{'.'.join(map(str, one['loc'])) or 'file'}: format: {one['msg']}" for one in error.errors()]
        return checked
    except (OSError, ValueError) as error:
        checked.problems = [f"file: format: {error}"]
        return checked
    problems = checked.problems
    if (path.resolve().parent.name, path.name) != (str(reading.cd_cvm), f"{reading.reader}.json"):
        problems.append(f"file: the path must end with {reading.cd_cvm}/{reading.reader}.json, as the file says")
    if reading.channel != CHANNELS[reading.reader]:
        problems.append(f"channel: reader {reading.reader} reads the channel {CHANNELS[reading.reader]}")
    company = store.companies.get(reading.cd_cvm)
    if company is None:
        problems.append(f"cd_cvm: company {reading.cd_cvm} is not in the universe")
        return checked
    pages = _stored_pages(store, reading.cd_cvm)
    if reading.id_doc != company.id_doc:
        problems.append(f"id_doc: the stored filing is {company.id_doc}")
    stored = [page.page for page in pages]
    if extra := sorted(set(reading.pages) - set(stored)):
        problems.append(f"pages: {extra} are not stored pages of the company")
    if missing := sorted(set(stored) - set(reading.pages)):
        problems.append(f"pages: {missing} are stored and were not read. Read them, also when they give no item")
    if len(set(reading.pages)) != len(reading.pages):
        problems.append("pages: a page is there twice")

    texts = {page.page: page.text_layer for page in pages}
    pictures = set(map(int, (store.index.get(reading.cd_cvm, {}).get("picture_pages") or "").split()))
    in_text, in_picture = [], []
    refused: list[tuple[str, int, Any, str, str]] = []
    for table, index, item in reading.items():
        if not item.picture_only:
            in_text.append((table, index, item))
        elif item.page not in texts:
            refused.append((table, index, item, "page_not_read", "not a stored page of the company"))
        elif reading.reader == "A":
            refused.append((table, index, item, "picture_only", "reader A reads the text layer, so it cannot see a picture"))
        elif problem := _picture_problem(item, texts[item.page]):
            refused.append((table, index, item, "picture_only", problem))
        else:
            in_picture.append((table, index, item))
            if item.page not in pictures:
                checked.warnings.append(f"{_name(table, index)}: picture_only, but index.csv does not name page {item.page} as a picture page")
            if item.unit_as_written and not any(normalize(item.unit_as_written) in normalize(text) for text in texts.values()):
                words = f"picture_only on page {item.page}: no text layer prints {item.unit_as_written[:40]!r}, so a picture must print it"
                checked.warnings += [words] if words not in checked.warnings else []
            units = declared_units(texts[item.page])
            if item.unit in ("reais", "thousand", "million", "billion") and units and item.unit not in units:
                checked.warnings.append(f"{_name(table, index)}: the unit is {item.unit}, and the text of page {item.page} says {sorted(units)}")

    accepted = []
    made, numbers = _virtual_pages([(table, item) for table, _, item in in_picture], pages) if in_picture else ([], [])
    moved = [(table, item.model_copy(update={"page": number})) for (table, _, item), number in zip(in_picture, numbers)]
    plain = [(table, item) for table, _, item in in_text]
    # The text items alone, as for a model. The picture items after them, because the filed debt shows a unit that no
    # page prints only when it is compared with all the debt.
    for chosen, given, read in ((in_text, plain, pages), (in_picture, moved + plain, pages + made)):
        if not chosen:
            continue
        found, warnings = _records(given, read, company, reading.reader)
        warnings = [re.sub(r"\bpage ([0-9]+)", lambda page: f"page {int(page[1]) % VIRTUAL}", words) for words in warnings]
        checked.warnings += [words for words in warnings if words not in checked.warnings]
        for position, (table, index, item) in enumerate(chosen):
            record = found[position]
            if isinstance(record, tuple):
                refused.append((table, index, item, *record))
            elif table == "debt_line" and item.amounts and record.amount_brl is None:
                refused.append((table, index, item, "unit_unknown", "the pages and the item do not give 1 clear unit for the amount"))
            else:
                accepted.append((table, index, item, record.model_copy(update={"page": item.page})))

    order = list(LISTS)
    for table, index, item, reason, detail in sorted(refused, key=lambda one: (order.index(one[0]), one[1])):
        problems.append(f"{_name(table, index)} (page {item.page}, {' '.join(item.quote.split())[:60]!r}): {reason}: {detail}{_hint(reading, item, reason)}")
    layers = {page: PageText(texts[page]) for page in {item.page for _, _, item, _ in accepted if not item.picture_only}}
    for table, index, item, record in sorted(accepted, key=lambda one: (order.index(one[0]), one[1])):
        spans = [] if item.picture_only else layers[item.page].places(normalize(item.quote))
        checked.entries.append(Entry(reading.reader, table, index, item, record, spans))
    _number_copies(checked.entries)
    total = _debt_sum(checked.entries)
    if total is not None and company.filed_debt and not LOOK_AT[0] <= total / company.filed_debt <= LOOK_AT[1]:
        checked.warnings.append(f"the debt lines add up to {total / company.filed_debt:.0%} of the filed debt (which holds leases for "
                                "some companies): look for a table that is missing or counted twice")
    return checked


def _name(table: str, index: int) -> str:
    return f"{LISTS[table]}[{index}]"


def _hint(reading: Reading, item: Any, reason: str) -> str:
    hint = HINTS.get(reason, "")
    find = f"`{COMMAND} find {reading.cd_cvm} {item.page} {' '.join(repr(number) for number in _printed(item)) or '<number>'}`"
    if reason == "picture_only":
        hint = f"see {find}" if reading.reader == "B" else "leave the item out, or set picture_only to false"
    elif reason in QUOTE_PROBLEMS and not item.picture_only:
        if reading.reader == "B":
            hint = (f"the text layer can order the cells in another way. Run {find} and copy the line of the same row into "
                    "quote. When it finds no such row, set picture_only to true")
        elif not hint:
            hint = "copy the row or the sentence again from the text of the page"
    return f". Fix: {hint}" if hint else ""


def _number_copies(entries: list[Entry]) -> None:
    """Equal keys get a number, in an order that does not depend on the order of the file."""
    seen: dict[str, int] = defaultdict(int)
    for entry in sorted(entries, key=lambda one: json.dumps(one.item.model_dump(exclude={"note"}), sort_keys=True, ensure_ascii=False)):
        plain = json.dumps([entry.table, entry.record.page, normalize(entry.record.quote), entry.values, entry.record.occurrence])
        seen[plain] += 1
        entry.copy = seen[plain]


def _debt_sum(entries: list[Entry]) -> Optional[Decimal]:
    amounts = [entry.amount for entry in entries if entry.table == "debt_line"]
    return sum(amounts, Decimal(0)) if amounts else None


def _stored_pages(store: Store, cd_cvm: int) -> list[Page]:
    if problem := store.problem(cd_cvm):
        raise StoreError(problem)
    return read_text(cd_cvm, store.pages)


# --- the pairs -----------------------------------------------------------------------------------


@dataclass(eq=False)
class Pair:
    """An item of A and the item of B that belongs to it, or 1 of them alone."""

    table: str
    a: Optional[Entry]
    b: Optional[Entry]
    kind: str = ""  # "" for an agreed pair

    @property
    def entries(self) -> list[Entry]:
        return [entry for entry in (self.a, self.b) if entry]

    @cached_property
    def fields(self) -> list[str]:
        return _different(self.a, self.b) if self.a and self.b else []

    @cached_property
    def same_place(self) -> bool:
        return bool(self.a and self.b) and _same_place(self.a, self.b)

    @cached_property
    def id(self) -> str:
        return f"{self.entries[0].record.cd_cvm}-{self.table}-{_hash([entry.key for entry in self.entries])}"


def _different(a: Entry, b: Entry) -> list[str]:
    return [name for name in SCORED[a.table] if a.values[name] != b.values[name]]


def _same_place(a: Entry, b: Entry) -> bool:
    return a.record.page == b.record.page and any(
        one[0] < other[1] and other[0] < one[1] for one in a.spans for other in b.spans)


def _small_differences(a: Entry, b: Entry) -> list[dict]:
    """The fields that are not scored and are not equal. Case, white space and dashes do not count."""
    def plain(value: Any) -> Any:
        return normalize(value) if isinstance(value, str) else value

    pairs = [(name, a.small(name), b.small(name)) for name in SMALL[a.table]]
    return [{"field": name, "A": one, "B": other} for name, one, other in pairs if plain(one) != plain(other)]


# What may differ in a near miss, best one first: on the same place of the page, and on another place.
NEAR = {
    "debt_line": ([["indexer"], ["amount"], ["amount", "indexer"]], [["indexer"]]),
    "maturity_bucket": ([["amount_basis"], ["amount"], ["amount_basis", "amount"], ["period"]], [["amount_basis"], ["amount"], ["period"]]),
    "covenant": ([["comparator"], ["threshold"], ["metric"], ["metric", "comparator"]], [["comparator"]]),
}


def _closeness(a: Entry, b: Entry) -> Optional[int]:
    """How well 2 items fit, 0 is best. None when they are not about the same fact."""
    different, same_place = _different(a, b), _same_place(a, b)
    if not different:
        return 0 if same_place else 1 if a.record.page == b.record.page else 2
    near = NEAR[a.table][0 if same_place else 1]
    if different not in near or (not same_place and "amount" not in different and a.table != "covenant" and not a.amount):
        return None  # 2 lines without an amount have nothing in common
    return (10 if same_place else 20) + near.index(different)


def pair_items(a: list[Entry], b: list[Entry]) -> list[Pair]:
    """Every item in exactly 1 pair. The best fits are taken first, and ties do not depend on the order of the files."""
    pairs = []
    for table in SCORED:
        ours, theirs = ([entry for entry in entries if entry.table == table] for entries in (a, b))
        fits = [(rank, len(_small_differences(one, other)), one.key, other.key, one, other)
                for one in ours for other in theirs if (rank := _closeness(one, other)) is not None]
        taken: set[str] = set()
        for *_, one, other in sorted(fits, key=lambda fit: fit[:4]):
            if one.key not in taken and other.key not in taken:
                taken |= {one.key, other.key}
                different = _different(one, other)
                kind = "" if not different else "other_basis" if different == ["amount_basis"] else "different_value"
                pairs.append(Pair(table, one, other, kind))
        pairs += [Pair(table, one, None, "only_in_A") for one in ours if one.key not in taken]
        pairs += [Pair(table, None, one, "only_in_B") for one in theirs if one.key not in taken]
    order = list(SCORED)
    pairs.sort(key=lambda pair: (order.index(pair.table), pair.entries[0].record.page, pair.entries[0].spans[:1], pair.entries[0].index,
                                 pair.id))
    return pairs


# --- the groups ----------------------------------------------------------------------------------


Block = tuple  # (reader, page, amount basis or "", picture_only): what 1 reader took from 1 page as 1 table


def _block(entry: Entry) -> Block:
    return entry.reader, entry.record.page, entry.values.get("amount_basis", ""), entry.item.picture_only


class _Sets:
    """Sets of disagreements that grow together."""

    def __init__(self) -> None:
        self.parent: dict[Any, Any] = {}

    def find(self, one: Any) -> Any:
        self.parent.setdefault(one, one)
        while self.parent[one] != one:
            one = self.parent[one]
        return one

    def join(self, one: Any, other: Any) -> None:
        self.parent[self.find(one)] = self.find(other)


def _close(one: Decimal, other: Decimal, limit: Decimal) -> bool:
    return bool(one and other) and abs(one - other) <= limit * max(one, other)


def _group(table: str, pairs: list[Pair]) -> list[list[Pair]]:
    """The disagreements of 1 table, as 1 list for each question.

    Covenants: the same difference in the same limit is 1 question, whatever the instrument.

    Debt lines and buckets, by the blocks above. A block that shares no printed line with the other reader is a table
    that only 1 reader used, and all of it is 1 question. A table can go on, so such debt blocks of consecutive pages are 1.
    2 tables are taken for the same debt, and are 1 question, when a near miss joins them or when their sums are close.
    Lines that 1 reader missed inside a table that both used stay alone, unless the lines that are left of A and
    of B have the same sum: a total against its parts.
    On the same printed lines, the same basis difference, and the same other column, are 1 question.
    """
    sets, wrong = _Sets(), [pair for pair in pairs if pair.kind]
    if table == "covenant":
        for number, pair in enumerate(wrong):
            sets.join(number, tuple(json.dumps(entry.values) if entry else "" for entry in (pair.a, pair.b)))
    else:
        shared = {_block(entry) for pair in pairs if pair.same_place for entry in pair.entries}
        rebased = {_block(entry) for pair in wrong if pair.same_place and pair.kind == "other_basis" for entry in pair.entries}
        for number, pair in enumerate(wrong):
            sets.find(number)
            blocks = [_block(entry) for entry in pair.entries]
            if pair.same_place:
                if table == "maturity_bucket" or pair.fields == ["amount"]:
                    sets.join(number, (*blocks, *pair.fields))
            for block in blocks:
                if (block in rebased and (pair.kind != "different_value" or not pair.same_place)) or block not in shared:
                    sets.join(number, block)
        whole = [one for one in list(sets.parent) if isinstance(one, tuple) and one[0] in CHANNELS and len(one) == 4 and one not in shared]
        if table == "debt_line":
            for reader, page, basis, picture in whole:
                if (reader, page + 1, basis, picture) in whole:
                    sets.join((reader, page, basis, picture), (reader, page + 1, basis, picture))
        _join_by_sum(sets, wrong, pairs, set(whole))
    groups: dict[Any, list[Pair]] = defaultdict(list)
    for number, pair in enumerate(wrong):
        groups[sets.find(number)].append(pair)
    return list(groups.values())


def _join_by_sum(sets: _Sets, wrong: list[Pair], pairs: list[Pair], whole: set[Block]) -> None:
    """Join what only A gave with what only B gave when the sums say that it is the same debt."""
    inside: dict[Block, Decimal] = defaultdict(Decimal)  # a whole table counts with its agreed lines
    for pair in pairs:
        for entry in pair.entries:
            inside[_block(entry)] += entry.amount
    members: dict[Any, list[int]] = defaultdict(list)
    for number in range(len(wrong)):
        members[sets.find(number)].append(number)
    left: dict[Any, tuple[list[int], Decimal, bool]] = {}  # block or set -> disagreements, sum, is it a whole table?
    for root, numbers in members.items():
        blocks = {_block(entry) for number in numbers for entry in wrong[number].entries}
        if len({block[0] for block in blocks}) != 1:
            continue
        if blocks <= whole:
            left[min(blocks)] = numbers, sum((inside[block] for block in blocks), Decimal(0)), True
        elif len(blocks) == 1:
            block = blocks.pop()
            before, total, _ = left.get(block, ([], Decimal(0), False))
            left[block] = before + numbers, total + sum(wrong[number].entries[0].amount for number in numbers), False

    def join(blocks: list[Block]) -> None:
        first = left[blocks[0]][0][0]
        for block in blocks:
            for number in left.pop(block)[0]:
                sets.join(number, first)

    fits = []
    for one, (_, ours, one_whole) in left.items():
        for other, (_, theirs, other_whole) in left.items():
            if one[0] == "A" and other[0] == "B" and one[2] == other[2] and _close(
                    ours, theirs, SAME_DEBT if one_whole or other_whole else SAME_SUM):
                fits.append((abs(ours - theirs) / max(ours, theirs), one, other))
    for _, one, other in sorted(fits):
        if one in left and other in left:
            join([one, other])
    for basis in sorted({block[2] for block in left}):  # 1 table of A against 2 of B
        ours, theirs = ([block for block in sorted(left) if block[0] == reader and block[2] == basis and left[block][2]] for reader in "AB")
        sums = [sum((left[block][1] for block in blocks), Decimal(0)) for blocks in (ours, theirs)]
        if ours and theirs and _close(*sums, SAME_DEBT):
            join(ours + theirs)


def _kind(group: list[Pair]) -> str:
    kinds, readers = {pair.kind for pair in group}, {entry.reader for pair in group for entry in pair.entries}
    if len(readers) == 1:
        pictures = all(entry.item.picture_only for pair in group for entry in pair.entries)
        return "picture_only" if pictures else kinds.pop()
    if len(group) == 1:
        return group[0].kind
    if "other_basis" in kinds:
        return "other_basis"
    return "different_value" if all(pair.same_place for pair in group) or group[0].table == "covenant" else "different_table"


WORDS = {"debt_line": "debt line", "maturity_bucket": "maturity bucket", "covenant": "covenant"}


def _question(kind: str, table: str, group: list[Pair], pages: dict[str, list[int]]) -> str:
    many = f"{len(group)} {WORDS[table]}{'s' if len(group) > 1 else ''}"
    where = {reader: f"page {', '.join(map(str, numbers))}" for reader, numbers in pages.items()}
    if kind == "picture_only":
        return f"B read {many} in a picture on {where['B']}, which the text layer does not print. Are they right?"
    if kind in ("only_in_A", "only_in_B"):
        return f"Only {kind[-1]} gives {many} of {where[kind[-1]]}. Do they count?"
    if kind == "different_table":
        return (f"A (from {where['A']}) and B (from {where['B']}) give what seems to be the same debt in 2 ways, from 2 tables or as "
                "a total and its parts. Which items count?")
    if kind == "other_basis":
        return f"A and B give the same schedule with another amount_basis ({where['A']}). Which basis is right?"
    fields = " and ".join(dict.fromkeys(name for pair in group for name in pair.fields))
    return f"A and B give another {fields} for {many} (A {where['A']}, B {where['B']}). Which one is right?"


# --- the comparison ------------------------------------------------------------------------------


def compare(a: list[Entry], b: list[Entry], company: Company) -> dict:
    """The comparison of 1 company, as comparison.json holds it."""
    pairs, groups, disagreements = pair_items(a, b), [], []
    for table in SCORED:
        for group in _group(table, [pair for pair in pairs if pair.table == table]):
            kind = _kind(group)
            pages = {reader: sorted({entry.record.page for pair in group for entry in pair.entries if entry.reader == reader}) for reader in "AB"}
            group_id = f"{company.cd_cvm}-group-{_hash(sorted(pair.id for pair in group))}"
            sums = {reader: _plain(sum((entry.amount for pair in group for entry in pair.entries if entry.reader == reader), Decimal(0)))
                    if table != "covenant" and pages[reader] else None for reader in "AB"}
            groups.append({
                "id": group_id, "cd_cvm": company.cd_cvm, "company": company.name, "table": table, "kind": kind,
                "question": _question(kind, table, group, pages), "pages_A": pages["A"], "pages_B": pages["B"],
                "amount_A_brl": sums["A"], "amount_B_brl": sums["B"], "disagreements": [pair.id for pair in group],
            })
            disagreements += [{
                "id": pair.id, "group": group_id, "cd_cvm": company.cd_cvm, "company": company.name, "table": table,
                "page": pair.entries[0].record.page, "kind": "different_table" if kind == "different_table" else pair.kind,
                "fields": pair.fields, "A": pair.a.shown() if pair.a else None, "B": pair.b.shown() if pair.b else None,
            } for pair in group]
    order = {pair.id: number for number, pair in enumerate(pairs)}
    if len(order) != len(pairs):
        raise AssertionError("2 pairs have the same id")
    disagreements.sort(key=lambda one: order[one["id"]])
    groups.sort(key=lambda one: order[one["disagreements"][0]])
    both = [pair for pair in pairs if pair.a and pair.b]
    return {
        "cd_cvm": company.cd_cvm, "company": company.name, "id_doc": company.id_doc,
        "agreed": [{"id": pair.id, "table": pair.table, "A": pair.a.shown(), "B": pair.b.shown()} for pair in both if not pair.kind],
        "groups": groups, "disagreements": disagreements,
        "small_differences": [
            {"id": pair.id, "table": pair.table, **one} for pair in both for one in _small_differences(pair.a, pair.b)],
    }


def readings_dir(store: Store) -> Path:
    return store.directory / "gold" / "readings"


def _file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _hashes(directory: Path) -> dict[str, str]:
    return {f"{reader}_sha256": _file_hash(directory / f"{reader}.json") for reader in CHANNELS}


def _companies(store: Store) -> list[int]:
    """The companies with a directory, by CVM code."""
    return sorted(int(path.name) for path in readings_dir(store).glob("*") if path.is_dir() and path.name.isdigit())


def compare_files(store: Store, chosen: list[int]) -> list[str]:
    """Write comparison.json for the companies, and disagreements.json from every comparison.json. Return the problems."""
    root, problems = readings_dir(store), []
    for cd_cvm in chosen or _companies(store):
        directory = root / str(cd_cvm)
        if missing := [name for name in ("A.json", "B.json") if not (directory / name).is_file()]:
            problems.append(f"{cd_cvm}: not compared, no {' and no '.join(missing)}")
            continue
        checked = {reader: check_reading(directory / f"{reader}.json", store) for reader in CHANNELS}
        if bad := [f"{reader}.json has {len(one.problems)} problems" for reader, one in checked.items() if one.problems]:
            problems.append(f"{cd_cvm}: not compared, {' and '.join(bad)}. Run: {COMMAND} check")
            continue
        found = compare(checked["A"].entries, checked["B"].entries, store.companies[cd_cvm])
        write_json(directory / "comparison.json", {**_hashes(directory), **found})
    companies, groups, disagreements = [], [], []
    for cd_cvm in _companies(store):
        directory = root / str(cd_cvm)
        if not (directory / "comparison.json").is_file():
            continue
        found = json.loads((directory / "comparison.json").read_text(encoding="utf-8"))
        if any(not (directory / f"{reader}.json").is_file() for reader in CHANNELS) or any(
                found[name] != value for name, value in _hashes(directory).items()):
            if not any(problem.startswith(f"{cd_cvm}: ") for problem in problems):
                problems.append(f"{cd_cvm}: a reading changed after comparison.json. Run: {COMMAND} compare {cd_cvm}")
            continue  # an old answer must not reach the owner
        companies.append(cd_cvm)
        groups += found["groups"]
        disagreements += found["disagreements"]
    if root.is_dir():
        write_json(root / "disagreements.json", {"companies": companies, "groups": groups, "disagreements": disagreements})
    return problems


# --- the commands --------------------------------------------------------------------------------


def find_lines(text: str, numbers: list[str]) -> tuple[list[str], list[str]]:
    """The lines of a page that hold the numbers, and the numbers that it does not print.

    A row that the text layer breaks over some lines comes in 1 piece. A line with no word comes with the ones above it, up
    to the first word, because a quote needs the name of the row.
    """
    lines, starts, at = text.splitlines(), [], 0
    for line in text.splitlines(keepends=True):
        starts.append(at)
        at += len(line)
    printed = [(sum(start <= number.start for start in starts) - 1, number) for number in read_numbers(text)]
    where = {}
    for given in numbers:
        value = _values([given])
        where[given] = {line for line, number in printed if number.raw == given.strip() or (
            value and number.value is not None and abs(number.value) == value[0])}
    missing = [given for given in numbers if not where[given]]
    wanted = [found for found in where.values() if found]
    if not wanted:
        return [], missing
    pieces = []
    for first in sorted(set().union(*wanted)):
        ends = [min((line for line in found if line >= first), default=None) for found in wanted]
        if None not in ends and max(ends) - first < MAX_ROW_LINES:
            pieces.append((first, max(ends)))
    shortest = min((last - first for first, last in pieces), default=None)
    pieces = [piece for piece in pieces if piece[1] - piece[0] == shortest] or [(line, line) for line in sorted(set().union(*wanted))]
    shown = []
    for first, last in pieces:
        while first > 0 and last - first < MAX_ROW_LINES and not re.search(r"[^\W\d_]{2}", " ".join(lines[first:last + 1])):
            first -= 1
        shown.append("\n".join(line.strip() for line in lines[first:last + 1]))
    return list(dict.fromkeys(shown)), missing


def _pages(store: Store, cd_cvm: int, channel: str) -> int:
    pages = _stored_pages(store, cd_cvm)
    if channel == "text":
        print(model_input(pages))
        return 0
    paths = [image_path(cd_cvm, str(page.id_doc), page.page) for page in pages]
    if missing := [path for path in paths if not path.is_file()]:
        print(f"{len(missing)} of {len(paths)} images are not in the cache, first {missing[0]}. ROUND1_CACHE names the cache directory", file=sys.stderr)
        return 1
    for page, path in zip(pages, paths):
        print(f"page {page.page}: {path}")
    return 0


def _find(store: Store, cd_cvm: int, number: int, numbers: list[str]) -> int:
    page = next((page for page in _stored_pages(store, cd_cvm) if page.page == number), None)
    if page is None:
        print(f"page {number} is not a stored page of company {cd_cvm}", file=sys.stderr)
        return 1
    found, missing = find_lines(page.text_layer, numbers)
    if found:
        print("\n---\n".join(found).replace("\ufffe", "-"))
    if missing:
        print(f"not in the text layer of page {number}: {', '.join(missing)}", file=sys.stderr)
    return int(bool(missing))


def _check(store: Store, paths: list[Path]) -> int:
    bad = 0
    for path in paths:
        checked = check_reading(path, store)
        counts = ", ".join(f"{len(getattr(checked.reading, name))} {name}" for name in LISTS.values()) if checked.reading else "not read"
        print(f"{path}: {counts}: {len(checked.problems) or 'no'} problem{'s' if len(checked.problems) != 1 else ''}")
        for problem in checked.problems:
            print(f"  PROBLEM {problem}")
        for warning in checked.warnings:
            print(f"  warning {warning}")
        bad += bool(checked.problems)
    return int(bool(bad))


COUNTS = ("A", "B", "agreed", "disagree", "groups", "picture_only")


def count(entries: dict[str, list[Entry]], found: Optional[dict]) -> dict[str, dict[str, int]]:
    """For each table: the items of A and of B, agreed, disagreements, groups, and the items that only a picture prints."""
    counts = {}
    for table in SCORED:
        rows = {reader: [entry for entry in entries.get(reader, []) if entry.table == table] for reader in CHANNELS}
        ours = {name: [one for one in found[name] if one["table"] == table] if found else [] for name in ("agreed", "disagreements", "groups")}
        counts[table] = {
            "A": len(rows["A"]), "B": len(rows["B"]), "agreed": len(ours["agreed"]), "disagree": len(ours["disagreements"]),
            "groups": len(ours["groups"]), "picture_only": sum(entry.item.picture_only for entry in rows["B"]),
            # A cannot see these, so they say nothing about the agreement of the 2 readers.
            "unseen": sum(one["A"] is None and one["B"]["item"]["picture_only"] for one in ours["disagreements"]),
        }
    return counts


def _report(store: Store) -> int:
    total = {table: dict.fromkeys((*COUNTS, "unseen"), 0) for table in SCORED}
    print(f"{'company':<30}{'table':<17}" + "".join(f"{name:>14}" for name in COUNTS))
    bad = 0
    for cd_cvm in _companies(store):
        directory, company, entries = readings_dir(store) / str(cd_cvm), store.companies.get(cd_cvm), {}
        notes = []
        for reader in CHANNELS:
            if not (directory / f"{reader}.json").is_file():
                notes.append(f"no reading {reader}")
                continue
            checked = check_reading(directory / f"{reader}.json", store)
            if checked.problems:
                notes.append(f"{reader}.json has {len(checked.problems)} problems and is not counted")
            else:
                entries[reader] = checked.entries
        bad += bool(notes)
        name = f"{cd_cvm} {company.name if company else ''}"[:29]
        counts = count(entries, compare(entries["A"], entries["B"], company) if len(entries) == 2 else None)
        for table, row in counts.items():
            print(f"{name:<30}{table:<17}" + "".join(f"{row[column]:>14}" for column in COUNTS))
            if len(entries) == 2:
                total[table] = {column: total[table][column] + row[column] for column in total[table]}
        for reader, ours in entries.items():
            debt = _debt_sum(ours)
            share = None if debt is None or not company.filed_debt else debt / company.filed_debt
            look = "" if share is not None and LOOK_AT[0] <= share <= LOOK_AT[1] else "  LOOK: a table missing or counted twice?"
            notes.append(f"{reader} debt lines {'none' if share is None else f'{debt / 10**6:,.0f} million = {share:.0%}'} of the filed "
                         f"{company.filed_debt / 10**6:,.0f} million{look}")
        for note in notes:
            print(f"    {note}")
    print("\nTotal of the companies with 2 good readings")
    for table, row in total.items():
        seen = row["agreed"] + row["disagree"] - row["unseen"]
        rate = f"{row['agreed'] / seen:.0%}" if seen else "none"
        print(f"{'':<30}{table:<17}" + "".join(f"{row[column]:>14}" for column in COUNTS) + f"    agreement {rate}")
    print(f"Questions for the owner: {sum(row['groups'] for row in total.values())}")
    print("Agreement: agreed / (agreed + disagreements), without the items that only a picture prints. Filed debt holds leases for some companies.")
    return int(bool(bad))


def main(arguments: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog=COMMAND, description=__doc__.split("\n")[0])
    parser.add_argument("--store", type=Path, default=STORE_DIR, help="directory with universe_round1.csv, pages/ and gold/")
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("pages", help="print what a reader reads")
    one.add_argument("cd_cvm", type=int)
    one.add_argument("--channel", choices=tuple(CHANNELS.values()), required=True)
    one = commands.add_parser("find", help="print the text-layer lines that hold these numbers, and nothing else")
    one.add_argument("cd_cvm", type=int)
    one.add_argument("page", type=int)
    one.add_argument("numbers", nargs="+", metavar="number", help="as printed, for example 1.234.567")
    one = commands.add_parser("check", help="list every problem of a reading")
    one.add_argument("files", nargs="+", type=Path)
    one = commands.add_parser("compare", help="write comparison.json and disagreements.json")
    one.add_argument("companies", nargs="*", type=int, metavar="cd_cvm")
    commands.add_parser("report", help="print counts, agreement and sums")
    given = parser.parse_args(arguments)
    store = Store(given.store)
    try:
        if given.command == "check":
            return _check(store, given.files)
        if given.command == "report":
            return _report(store)
        if given.command == "compare":
            problems = compare_files(store, given.companies)
            print("\n".join(problems), file=sys.stderr, end="\n" if problems else "")
            return int(bool(problems))
        if given.cd_cvm not in store.companies:
            parser.error(f"company {given.cd_cvm} is not in the universe")
        if given.command == "pages":
            return _pages(store, given.cd_cvm, given.channel)
        return _find(store, given.cd_cvm, given.page, given.numbers)
    except (NoPages, StoreError) as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
