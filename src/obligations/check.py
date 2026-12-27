"""The check of a reading against the text layer of its pages. It refuses an item and never corrects one.

The quote, the numbers and the unit follow the rules of src/extraction_v2/check.py, and the same code applies them.
Added here: the last line of a table of movements, a plural in a name, the unit that most pages declare, liabilities printed in parentheses, the period "2031+", the average term
in days, and the fixed questions with their 3 answers.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Iterable, Optional

from src.extraction.validate import normalize
from src.extraction_v2 import check as debt
from src.extraction_v2.readers import Page
from src.extraction_v2.schemas import UNIT_FACTORS, Extraction, MaturityBucketItem
from src.obligations.schemas import QUESTIONS, ObligationItem, Obligations
from src.warehouse.records import MaturityBucketRecord


@dataclass(frozen=True)
class Obligation:
    """1 proven item. `value` is in reais (R$ 1), or in days for term_days. None when the page has no amount in reais."""

    item: ObligationItem
    value: Optional[Decimal]

    @property
    def key(self) -> tuple[str, str, Optional[Decimal]]:
        return self.item.kind, self.item.measure, self.value


@dataclass
class Checked:
    obligations: list[Obligation] = field(default_factory=list)
    lease_maturities: list[MaturityBucketRecord] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


class _PageText(debt.PageText):
    def balance_years_above(self, at: int, reference: date) -> list[int]:
        """A table of movements ends with a line "Em 31 de dezembro de 2025 1.737.531", and its total can follow. The debt
        check reads only dates in lines with no amount, so it takes that end for the opening balance of the prior year."""
        month = debt._MONTHS.split("|")[reference.month - 1]
        day = re.compile(rf"(?<![0-9]){reference.day}(?:/{reference.month:02d}/|\s+de\s+{month}\s+de\s+)(20[0-9]{{2}})(?![0-9])", re.I)
        end = self.text.find("\n", at)
        dates = list(day.finditer(self.text, 0, len(self.text) if end < 0 else end))
        if dates and int(dates[-1][1]) == reference.year:
            start = self.text.rfind("\n", 0, dates[-1].start()) + 1
            line = self.text[start:].split("\n", 1)[0]
            if start <= at < start + len(line) or re.search(r"[0-9]\.[0-9]{3}", line[dates[-1].end() - start:]):
                return [reference.year]
        return super().balance_years_above(at, reference)


def _stems(text: str) -> str:
    """The words in their order and without a plural ending, so that "Passivos de arrendamentos" is "passivo de arrendamento"."""
    return " " + " ".join(re.sub(r"(?<=\w{3})s$", "", word) for word in map(normalize, re.findall(r"\w+", text))) + " "


class _Checker(debt._Checker):
    page_class = _PageText

    def obligation(self, item: ObligationItem) -> Obligation:
        if item.measure == "term_days":
            return Obligation(item, self._term(item))
        amounts = [re.sub(r"^\s*R\$\s*|\s*\b(?:mil|milh(?:ão|ões)|bilh(?:ão|ões))\s*$", "", text, flags=re.I) for text in item.amounts]
        item = item.model_copy(update={"amounts": amounts})
        # A table that prints its liabilities as negative numbers has them all in parentheses.
        page, _, values, factor, _ = self._amounts(item, outflow=True)
        self._names(item, page)
        if normalize(item.name_as_written) not in page.plain and _stems(item.name_as_written) not in _stems(page.text):
            raise debt.Rejected("quote_not_on_page", f"name_as_written: {item.name_as_written[:80]}")
        if not values:
            return Obligation(item, None)
        if factor is None:
            raise debt.Rejected("unit_unknown", "no page proves the unit")
        if not sum(values):
            raise debt.Rejected("no_amount", "zero is no item")
        return Obligation(item, sum(values, Decimal(0)) * factor)

    def _unit(self, item, page, places):
        """When the pages print several units and this page prints none, the one that most pages declare counts.

        A filing has 1 unit for its tables, and a few pages with another one. The item must copy its words.
        """
        factor, basis = super()._unit(item, page, places)
        if factor or page.units:
            return factor, basis
        declared = Counter(unit for other in self.pages.values() for unit in other.units).most_common(2)
        words = item.unit_as_written or ""
        if len(declared) == 2 and declared[0][1] > declared[1][1] and declared[0][0] == item.unit == debt.unit_named(words) \
                and any(normalize(words) in other.plain for other in self.pages.values()):
            return UNIT_FACTORS[item.unit], "stated"
        return factor, basis

    def _calendar(self, item: MaturityBucketItem) -> tuple[int, Optional[int]]:
        """Also reads the label "2031+", which the lease schedules print for 2031 and later."""
        if re.fullmatch(r"[0-9]{4}\s?\+", item.period_label.strip()):
            item = item.model_copy(update={"period_label": f"{item.period_label.strip()[:4]} em diante"})
        return super()._calendar(item)

    def _term(self, item: ObligationItem) -> Decimal:
        if item.kind != "receivables_sold" or item.unit is not None or len(item.amounts) != 1:
            raise debt.Rejected("contract", "term_days: 1 number, no unit, only for receivables_sold")
        page, spans = self._locate(item, item.amounts)
        days = self._parse(item.amounts[0], "amount_is_a_dash", "amount_not_a_number")
        if not any(number.value == days and re.match(r"\s*dias\b", page.text[number.end:number.end + 8], re.I)
                   for span in spans for number in page.numbers_in(span)):
            raise debt.Rejected("amount_not_in_quote", f"the quote does not print {item.amounts[0]} dias")
        return days


def _answers(reading: Obligations, pages: dict[int, debt.PageText], proven: set[str]) -> list[str]:
    problems = []
    given = Counter(answer.kind for answer in reading.answers)
    problems += [f"answer {kind}: {given[kind]} answers, not 1" for kind in QUESTIONS if given[kind] != 1]
    if given["other"]:
        problems.append("answer other: it is not a question")
    for answer in reading.answers:
        where = f"answer {answer.kind}"
        if (answer.answer == "found") != (answer.kind in proven):
            problems.append(f"{where}: {answer.answer}, but a proven item {'exists' if answer.kind in proven else 'is missing'}")
        if answer.answer != "stated_none":
            if answer.page is not None or answer.quote is not None:
                problems.append(f"{where}: only stated_none has a page and a quote")
        elif not answer.quote or answer.page not in pages or normalize(answer.quote) not in pages[answer.page].plain:
            problems.append(f"{where}: the quote of stated_none is not on page {answer.page}")
    return problems


def check(reading: Obligations, pages: Iterable[Page], *, reference_date: date) -> Checked:
    pages, result = list(pages), Checked()
    checker = _Checker(pages, run_id="check", reference_date=reference_date, reader="text", filed_debt=None)
    for index, item in enumerate(reading.items):
        try:
            found = checker.obligation(item)
        except debt.Rejected as rejected:
            result.problems.append(f"item {index} ({item.kind}, page {item.page}): {rejected}")
            continue
        if any(found.key == other.key and item.page == other.item.page and normalize(item.quote) == normalize(other.item.quote)
               for other in result.obligations):
            result.problems.append(f"item {index} ({item.kind}, page {item.page}): the same item twice")
            continue
        result.obligations.append(found)
    checker.read(Extraction(debt_lines=[], maturity_buckets=reading.lease_maturities, covenants=[]), 1, defaultdict(set))
    leases = checker.finish()
    result.lease_maturities = leases.records["maturity_bucket"]
    result.problems += [f"lease maturity {drop.index}: {drop.reason}: {drop.detail}" for drop in leases.drops]
    result.problems += [f"lease maturity {index}: includes_leases is false"
                        for index, item in enumerate(reading.lease_maturities) if not item.includes_leases]
    proven = {found.item.kind for found in result.obligations if found.item.measure != "term_days"}
    result.problems += _answers(reading, checker.pages, proven)
    return result
