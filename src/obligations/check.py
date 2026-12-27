"""The check of a reading against the text layer of its pages. It refuses an item and never corrects one.

The quote, the numbers and the unit follow the rules of src/extraction_v2/check.py, and the same code applies them.
Added here:
- names and periods: a plural in a name, "2031+", "fev/26", "mais de 1 ano e menos de 5 anos", headings that break over 2 lines;
- units: the unit that the filing uses, amounts in words and results per share that declare none, and a refusal of a
  page that declares a larger unit than the rest of the filing;
- years: the last line of a table of movements, a sentence below a table, a heading of bare years, and a refusal of an
  amount that stands in the column of the prior year, or on a page that can print the titles of its tables below them;
- liabilities printed in parentheses, the average term in days, and the fixed questions with their 3 answers.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from functools import cached_property
from typing import Iterable, Optional

from src.extraction.validate import normalize
from src.extraction_v2 import check as debt
from src.extraction_v2.readers import Page
from src.extraction_v2.schemas import UNIT_FACTORS, Extraction, MaturityBucketItem
from src.obligations.schemas import QUESTIONS, ObligationItem, Obligations
from src.warehouse.periods import calendar_years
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


_NUMBER_IN_WORDS = re.compile(
    r"\((?=(?:um|uma|dois|duas|tr[êe]s|quatro|cinco|seis|sete|oito|nove|dez\w*|onze|doze|treze|quatorze|catorze|quinze|vinte|trinta"
    r"|quarenta|cinquenta|sessenta|setenta|oitenta|noventa|cem|cento|duzent\w+|trezent\w+|quatrocent\w+|quinhent\w+|seiscent\w+"
    r"|setecent\w+|oitocent\w+|novecent\w+|mil)\b)[^()0-9]{3,200}\)", re.I)  # "R$ 7.000.000,00 (sete milhões de reais)"
_PER_SHARE = re.compile(r"(\bpor\s+a[çc](?:[ãa]o|[õo]es)\b[^\n(]{0,60})\((?:em )?(?:reais|r\$)[^)\n]*\)", re.I)
_BARE_YEARS = re.compile(r"(?:20[0-9]{2}\s+)*20[0-9]{2}")
_TITLE = re.compile(r"(?:(?:consolidado|controladora)\s+)?(20[0-9]{2})", re.I)  # the title of a table that has 1 year
_OPENING = re.compile(rf"{debt._OPENING.pattern}(?:\s+{debt._COUNT}(?!\s*(?:a|e|at[ée]|anos?|m[eê]s(?:es)?)\b))?", re.I)
_ENDING = re.compile(rf"{debt._DISTANCE.pattern}|\b(?:anos?|m[eê]s(?:es)?)\b", re.I)
_WHOLE = re.compile(rf"(?:{debt._OPENING.pattern}\s+)?{debt._DISTANCE.pattern}\s*$", re.I)
_MONTH_YEAR = re.compile(r"(ap[óo]s\s+)?([a-zç]{3,9})\.?/([0-9]{2})", re.I)


class _PageText(debt.PageText):
    @cached_property
    def units(self) -> set[str]:
        """An amount in words and the result per share "(em reais)" do not declare the unit of the tables."""
        return debt.declared_units(_PER_SHARE.sub(r"\1", _NUMBER_IN_WORDS.sub("", self.text)))

    @cached_property
    def broken_headings(self) -> list:
        """Also the headings with other words after the first line, or with whole labels on the line above.

        Such a heading has -1 columns: the line of the amounts must prove by its sum which cells are the periods.
        """
        found, lines = list(super().broken_headings), list(re.finditer("[^\n]+", self.text))
        known = {span[1] for span, _, _ in found}
        for above, first, second in zip([None, *lines], lines, lines[1:]):
            openings, after = debt._parts(_OPENING, first[0])
            endings, _ = debt._parts(_ENDING, second[0])
            if not openings or len(openings) != len(endings) or second.end() in known or re.search("[0-9]", after):
                continue
            left = _WHOLE.search(above[0]) if above else None
            labels = ([" ".join(left[0].split())] if left else []) + [f"{one} {end}" for one, end in zip(openings, endings)]
            found.append(((above.start() if left else first.start(), second.end()), labels, -1))
        return sorted(found, key=lambda one: one[0])

    def bare_years_above(self, at: int) -> list[int]:
        """The years of the nearest line above that prints only years, as far as the table above it."""
        for line in reversed(self.text[:self.text.rfind("\n", 0, at) + 1].split("\n")):
            if _BARE_YEARS.fullmatch(line.strip()):
                return [int(year) for year in line.split()]
        return []

    @cached_property
    def _titles(self) -> list[tuple[int, int]]:
        """The lines that are the title of a table of 1 year, when the page can print each title below its table: rows of a
        table stand above the first title and none stands below the last. Empty for every other page."""
        lines = list(re.finditer("[^\n]+", self.text))
        titles = [(line.start(), int(found[1])) for line in lines if (found := _TITLE.fullmatch(line[0].strip()))]
        if len({year for _, year in titles}) < 2:
            return []
        rows = [line.start() for line in lines if len(self.cells(line.span())) >= 2 and re.search(r"[0-9]\.[0-9]{3}", line[0])]
        return titles if rows and rows[0] < titles[0][0] and rows[-1] < titles[-1][0] else []

    def title_years(self, at: int) -> set[int]:
        """The years of the title above and of the title below a position. 2 years: the page does not say which one counts."""
        above = [year for start, year in self._titles if start < at][-1:]
        return {*above, *[year for start, year in self._titles if start > at][:1]}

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
        dated = [match.span() for match in day.finditer(self.text, at, at + debt.MAX_QUOTE_CHARS)]
        amount = next((number for number in self.numbers if number.start >= at and number.not_an_amount() is None
                       and not any(debt._inside((number.start, number.end), one) for one in dated)), None)
        if amount and debt._REAIS_BEFORE.search(self.text[max(0, amount.start - 8):amount.start]) \
                and not any(debt._inside((amount.start, amount.end), cell) for cell in self.cells((amount.start, amount.end))):
            return self._years_of_the_sentence(at, amount, day, reference)
        # A line of bare years that is nearer than the date is the heading, and the date is of a sentence above it.
        years, above = self.bare_years_above(at), super().balance_years_above(at, reference)
        if above and max(above) < reference.year and years and max(years) == reference.year:
            heading = [line.start() for line in re.finditer(rf"^[ \t]*{_BARE_YEARS.pattern}[ \t\r]*$", self.text[:at], re.M)][-1]
            if not dates or dates[-1].start() < heading:
                return [reference.year]
        return above

    def _years_of_the_sentence(self, at: int, amount: debt.Number, day: re.Pattern, reference: date) -> list[int]:
        """An amount in a sentence: the date before it, or the one right after it. The heading of a table above does not count.

        "R$ 895 (R$ 959 em 31 de dezembro de 2024)": the date after the parenthesis is that of the 2nd amount.
        """
        if before := list(day.finditer(self.text, at, amount.start)):
            return [int(before[-1][1])]
        if (after := day.search(self.text, amount.end, amount.end + 60)) and not re.search("[(0-9]", self.text[amount.end:after.start()]):
            return [int(after[1])]
        table = max((line.end() for line in re.finditer("[^\n]+", self.text[:at])
                     if len(self.cells((line.start(), line.start()))) >= 2), default=0)
        return super().balance_years_above(at, reference) if day.search(self.text, table, at) else []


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
        page, _, values, factor, _ = self._amounts(item, outflow=True, narrow=self._of_the_year)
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

    def _of_the_year(self, page: debt.PageText, span: debt.Span, numbers: list) -> list:
        """Without the numbers of a prior year: "R$ 444.771 em 31 de dezembro de 2024", or a cell below a prior year when a
        line of bare years has 1 year for each cell of the line."""
        month = debt._MONTHS.split("|")[self.reference.month - 1]
        dated = re.compile(rf"\s*(?:(?:mil|milh[õo]es|bilh[õo]es)\s+)?em\s+{self.reference.day}(?:/{self.reference.month:02d}/|\s+de\s+{month}\s+de\s+)(20[0-9]{{2}})", re.I)
        given = numbers
        numbers = [number for number in given
                   if not ((after := dated.match(page.text, number.end)) and int(after[1]) < self.reference.year)]
        if given and not any(number.not_an_amount() is None for number in numbers) and len(numbers) < len(given):
            raise debt.Rejected("prior_year_table", "the text gives the amount for a prior year")
        years, cells = page.bare_years_above(span[0]), page.cells(span)
        if len(cells) >= 2 and page.title_years(span[0]) - {self.reference.year}:
            raise debt.Rejected("prior_year_table", "the title of this table can stand above it or below it, with different years")
        if cells and re.fullmatch("20[0-9]{2}", page.text[slice(*cells[0])]) and len(cells) == len(years) + 1:
            cells = cells[1:]  # the year of the period at the start of the line
        periods = any(re.fullmatch("20[0-9]{2}", page.text[slice(*cell)]) for cell in cells)  # "2027 593.401 2027 691.503"
        if len(years) < 2 or len(cells) != len(years) or self.reference.year not in years or periods:
            return numbers
        prior = [cell for cell, year in zip(cells, years) if year < self.reference.year]
        kept = [number for number in numbers if not any(debt._overlap((number.start, number.end), cell) for cell in prior)]
        if numbers and not kept:
            raise debt.Rejected("prior_year_table", "the amounts stand in the column of the prior year")
        return kept

    @cached_property
    def _general_unit(self) -> Optional[str]:
        """The unit that most pages declare. When 2 are equal, the one of the 1st page that declares a unit."""
        declared = Counter(unit for _, page in sorted(self.pages.items()) for unit in page.units).most_common()
        return declared[0][0] if declared else None

    def _unit(self, item, page, places):
        """A filing has 1 unit for its tables, and a few pages with another one.

        When this page prints none, the general one counts, and the item must copy its words. A page that declares a
        larger unit than the general one is refused: it can be a misprint, and a wrong unit makes an amount 1,000 times
        too large. "R$ 3,2 bilhões" is no such case, because the unit stands beside the number.
        """
        beside = any(number.unit for _, usable in places for numbers in usable for number in numbers)
        general = self._general_unit
        if not beside and general and len(page.units) == 1 and UNIT_FACTORS[max(page.units)] > UNIT_FACTORS[general]:
            raise debt.Rejected("unit_conflict", f"the page declares {max(page.units)} and the filing {general}")
        factor, basis = super()._unit(item, page, places)
        if factor or page.units:
            return factor, basis
        words = item.unit_as_written or ""
        if general and general == item.unit == debt.unit_named(words) \
                and any(normalize(words) in other.plain for other in self.pages.values()):
            return UNIT_FACTORS[general], "stated"
        return factor, basis

    def maturity_bucket(self, item: MaturityBucketItem, attempt: int, index: int, ends: set[int]):
        """The label can be only the 1st line of a heading that breaks: the page then completes it, and the months must agree."""
        page, label = self.pages.get(item.page), normalize(item.period_label)
        whole = {one for _, labels, _ in page.broken_headings for one in labels
                 if label and normalize(one).startswith(label) and normalize(one) != label} if page else set()
        if len({normalize(one) for one in whole}) == 1 and not re.search(r"\b(?:anos?|m[eê]s|meses)\b", item.period_label, re.I):
            item = item.model_copy(update={"period_label": whole.pop()})
        return super().maturity_bucket(item, attempt, index, ends)

    def _of_the_period(self, item, label, page, span, numbers, warnings):
        return self._of_the_year(page, span, super()._of_the_period(item, label, page, span, numbers, warnings))

    @staticmethod
    def _of_the_column(item, label, page, span, block, numbers):
        broken = [heading for heading in page.broken_headings if debt._inside(heading[0], block)][-1:]
        if not broken or broken[0][2] >= 0:
            return debt._Checker._of_the_column(item, label, page, span, block, numbers)
        labels, cells = broken[0][1], page.cells(span)
        values = [Decimal(text) if (text := re.sub(r"[^0-9]", "", page.text[slice(*cell)])) else Decimal(0) for cell in cells]
        column = next((at for at, one in enumerate(labels) if normalize(one) == label), None)
        if column is None or len(cells) <= len(labels) or sum(values[:len(labels)]) != values[len(labels)]:
            raise debt.Rejected("label_mismatch", f"the line does not prove the column of {item.period_label[:60]}")
        return [number for number in numbers if debt._inside((number.start, number.end), cells[column])]

    def _relative(self, item: MaturityBucketItem, label: str, ends: set[int]) -> tuple[int, Optional[int]]:
        """Also reads "fev/26" in a filing of February 2025: 0 to 12 months. "Após fevereiro/30" is open."""
        found = _MONTH_YEAR.fullmatch(item.period_label.strip())
        month = debt._MONTHS.split("|")[self.reference.month - 1]
        if not found or found[2].casefold() not in (month, month[:3]):
            return super()._relative(item, label, ends)
        months = (2000 + int(found[3]) - self.reference.year) * 12
        if (item.from_months, item.to_months) != ((months, None) if found[1] else (months - 12, months)) or months <= 0:
            raise debt.Rejected("label_months_mismatch", f"months {item.from_months} to {item.to_months} for the label {label[:60]}")
        return calendar_years(self.reference, item.from_months, item.to_months)

    @staticmethod
    def _months_agree(label: str, start: int, end: Optional[int], ends: set[int]) -> bool:
        if start == 0 and re.fullmatch(rf"\s*(?:de\s+)?1\s+a\s+{end}\s+meses\s*", label, re.I):
            return True  # "De 1 a 12 meses", like "De 13 a 24 meses" that starts at 12
        between = re.fullmatch(r"\s*mais\s+de\s+(.+?)\s+(?:e|at[ée])\s+(?:menos\s+de\s+)?(.+)", label, re.I | re.S)
        if between and end is not None:
            first, last = (re.findall(rf"\b({debt._COUNT})\b\s*(anos?|m[eê]s(?:es)?)?", part, re.I) for part in between.groups())
            if len(first) == len(last) == 1 and last[0][1]:
                size = [12 if (unit or last[0][1])[0].casefold() == "a" else 1 for _, unit in (first[0], last[0])]
                return [start, end] == [one * (debt._NUMBER_WORDS.get(count.casefold()) or int(count))
                                        for one, (count, _) in zip(size, (first[0], last[0]))]
        return debt._Checker._months_agree(label, start, end, ends)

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
