"""The check of a reading against the text layer of its pages. It refuses an item and never corrects one.

The quote, the numbers and the unit follow the rules of src/extraction_v2/check.py, and the same code applies them.
Added here:
- names and periods: a plural in a name, "2031+", "fev/26", "mais de 1 ano e menos de 5 anos", ">5 anos", periods in days, headings
  that break over 2 lines, and 1 table line with the carrying and the undiscounted amount of the same period;
- units: the unit that the filing uses, amounts in words and results per share that declare none, and a refusal of a
  page that declares a larger unit than the rest of the filing. "R$ 1,00" with cents and no unit beside it is in reais;
- years: the last line of a table of movements, a sentence below a table, a heading of bare years, and a refusal of an
  amount that stands in the column of the prior year, or on a page that can print the titles of its tables below them;
- 2 tables side by side, of the reference date and of the prior year, when each half proves its own sum; the short labels "≤ 01" and
  "01 - 02" below a line "Em anos:";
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
_DAYS = re.compile(r"(?:(?P<up>at[ée]|em at[ée]|menos (?:de|que)|inferior a)|(?P<open>mais (?:de|que)|acima de|superior a|ap[óo]s)|(?:de |entre )?"
                   r"(?P<first>[0-9]+)(?: dias)? (?:a|at[ée]|e))\s?(?P<last>[0-9]+) dias", re.I)
_CENTS = re.compile(r",[0-9]{2}$")
_SHORT_LABEL = re.compile(r"(?P<up>[≤<])?(?P<open>>)?\s*(?P<first>[0-9]{1,2})(?:\s*[-\u2013]\s*(?P<last>[0-9]{1,2}))?")  # "≤ 01", "01 - 02", "> 05"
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
        if self._schedule_of_the_year(at, reference) or self.halves(at, reference):
            return [reference.year]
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

    def _schedule_of_the_year(self, at: int, reference: date) -> bool:
        """A schedule by year with no date of its own, below a table of the prior year. It is of the reference date when it starts with
        the year after it, and when its total is also an amount of a table of the reference date above it on this page."""
        lines = list(re.finditer("[^\n]+", self.text))
        here = next((number for number, line in enumerate(lines) if line.start() <= at < line.end()), None)
        if here is None or not (row := re.compile(r"\s*20[0-9]{2}\b")).match(lines[here][0]):
            return False
        first, last = here, here
        while first and row.match(lines[first - 1][0]):
            first -= 1
        while last + 1 < len(lines) and row.match(lines[last + 1][0]):
            last += 1
        if int(lines[first][0].split()[0][:4]) != reference.year + 1 or last + 1 == len(lines) or not re.match(r"\s*total\b", lines[last + 1][0], re.I):
            return False
        totals = {self.text[slice(*cell)] for cell in self.cells(lines[last + 1].span())}
        return any(super(_PageText, self).balance_years_above(line.start(), reference) == [reference.year]
                   and any(self.text[slice(*cell)] in totals for cell in self.cells(line.span()))
                   for line in lines[:first] if any("." in total and total in line[0] for total in totals))

    def halves(self, at: int, reference: date) -> Optional[tuple[str, list[debt.Span]]]:
        """A table line with the columns of the reference date on the left and those of the prior year on the right, below a heading
        that prints 1 word on each line: (scope, cells of the left half). In both halves the last cell must be the sum of the others."""
        cells = self.cells((at, at))
        values = [Decimal(digits) * (-1 if self.text[start] == "(" else 1) if (digits := re.sub("[^0-9]", "", self.text[start:end])) else Decimal(0)
                  for start, end in cells]
        half = len(cells) // 2
        if len(cells) < 6 or len(cells) % 2 or any(sum(part[:-1]) != part[-1] or not part[-1] for part in (values[:half], values[half:])):
            return None
        lines = self.text[:self.text.rfind("\n", 0, at) + 1].split("\n")[:-1]
        while lines and re.search(r"[0-9]\.[0-9]{3}", lines[-1]):
            lines.pop()
        heading = []
        while lines and not re.search(r"[0-9]\.[0-9]{3}", lines[-1]) and len(heading) < 20:
            heading.insert(0, lines.pop().strip())
            if heading[0].casefold() in ("controladora", "consolidado"):
                break
        else:
            return None
        year = rf"{reference.day}/{reference.month:02d}/(20[0-9]{{2}})"
        years = [int(one) for one in re.findall(year, "\n".join(heading))]
        words = [re.sub(year, "", line) for line in heading[1:]]
        if years != [reference.year, reference.year - 1] or len(words) % 2 or words[:len(words) // 2] != words[len(words) // 2:]:
            return None  # the 2 halves of the heading must print the same words
        return heading[0].casefold(), cells[:half]

    def heading_names_inflation(self, at: int) -> bool:
        """The column headings of the table at a position name inflation: 1 column has it and the other has not, so neither is discounted."""
        lines = self.text[:self.text.rfind("\n", 0, at) + 1].split("\n")[:-1]
        while lines and re.search(r"[0-9]\.[0-9]{3}", lines[-1]):
            lines.pop()
        for line in reversed(lines):
            if line.rstrip().endswith((".", ":")):
                return False
            if re.search(r"\binfla[çc][ãa]o\b", line, re.I):
                return True
        return False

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
        if halves := page.halves(span[0], self.reference):
            if halves[0] == "controladora":
                raise debt.Rejected("parent_company_line", "the heading is of the parent company, not consolidated")
            kept = [number for number in numbers if any(debt._overlap((number.start, number.end), cell) for cell in halves[1])]
            if numbers and not kept:
                raise debt.Rejected("prior_year_table", "the amounts stand in the columns of the prior year")
            return kept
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
        numbers = [number for _, usable in places for numbers in usable for number in numbers]
        beside = any(number.unit for number in numbers)
        general = self._general_unit
        if not beside and general and len(page.units) == 1 and UNIT_FACTORS[max(page.units)] > UNIT_FACTORS[general]:
            raise debt.Rejected("unit_conflict", f"the page declares {max(page.units)} and the filing {general}")
        if not beside and numbers and all(number.in_reais and _CENTS.search(number.raw) for number in numbers):
            if item.unit != "reais" or general == "million":  # in a filing in millions, "R$ 3,25" can be millions
                raise debt.Rejected("unit_conflict", "an amount with R$ and cents, and no unit beside it, is in reais")
            return 1, "stated"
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
        plain = " ".join(item.period_label.split())
        if days := _DAYS.fullmatch(plain):
            if (item.from_months, item.to_months) not in self._months_of_days(item, days):
                raise debt.Rejected("label_months_mismatch", f"months {item.from_months} to {item.to_months} for the label {label[:60]}")
            return calendar_years(self.reference, item.from_months, item.to_months)
        if re.fullmatch(r"[0-9]+ a [0-9]+", plain) and (unit := self._unit_below(item.page, plain)):
            item = item.model_copy(update={"period_label": f"{plain} {unit}"})
        if (short := _SHORT_LABEL.fullmatch(plain)) and (unit := self._unit_above(item, plain)):
            words = f"até {short['first']}" if short["up"] and not short["last"] else f"mais de {short['first']}" if short["open"] and not short["last"] \
                else f"de {short['first']} a {short['last']}" if short["last"] and not short["up"] and not short["open"] else ""
            item = item.model_copy(update={"period_label": f"{words} {unit}"}) if words else item
        found = _MONTH_YEAR.fullmatch(item.period_label.strip())
        month = debt._MONTHS.split("|")[self.reference.month - 1]
        if not found or found[2].casefold() not in (month, month[:3]):
            return super()._relative(item, label, ends)
        months = (2000 + int(found[3]) - self.reference.year) * 12
        if (item.from_months, item.to_months) != ((months, None) if found[1] else (months - 12, months)) or months <= 0:
            raise debt.Rejected("label_months_mismatch", f"months {item.from_months} to {item.to_months} for the label {label[:60]}")
        return calendar_years(self.reference, item.from_months, item.to_months)

    def _months_of_days(self, item: MaturityBucketItem, days: re.Match) -> list[tuple[int, Optional[int]]]:
        """The months that a label in days allows: 30 days are 1 month. "De 31 a 90 dias" starts at 1 month.

        "Mais de 90 dias" has no end. It ends at 12 months when the next column is "Circulante" and prints the sum of the
        period before and of this one.
        """
        last = 12 if days["last"] in ("360", "365") else int(days["last"]) / 30
        if last != int(last):
            return []
        if days["up"]:
            return [(0, int(last))]
        if days["first"]:
            first = int(days["first"])
            return [(first // 30, int(last))] if first % 30 in (0, 1) else []
        allowed = [(int(last), None)]
        page = self.pages[item.page]
        for span in page.matches(normalize(item.quote)) if len(item.amounts) == 1 else []:
            cells = [page.text[slice(*cell)] for cell in page.cells(span)]
            block = page.heading_above(span[0], self.reference.year)
            values = [Decimal(text) if (text := re.sub("[^0-9]", "", cell)) else Decimal(0) for cell in cells]
            at = [number for number, cell in enumerate(cells) if cell.strip("()") == item.amounts[0].strip("()")]
            heading = normalize(page.text[slice(*block)]) if block else ""
            if last < 12 and len(at) == 1 and 0 < at[0] < len(cells) - 1 and normalize(item.period_label) + "circulante" in heading \
                    and values[at[0] - 1] + values[at[0]] == values[at[0] + 1]:
                allowed.append((int(last), 12))
        return allowed

    def _unit_below(self, number: int, label: str) -> Optional[str]:
        """The unit of a heading "1 a 5" that stands on a line below it: a line that prints only "anos anos"."""
        lines = [" ".join(line.split()) for line in self.pages[number].text.split("\n")]
        units = set()
        for at, line in enumerate(lines):
            if line == label:
                below = next((one.split() for one in lines[at + 1:at + 9] if re.fullmatch(r"(anos|meses)(?: \1)+", one)), [])
                units |= set(below) or {""}
        return units.pop() if len(units) == 1 else None

    def _unit_above(self, item: MaturityBucketItem, label: str) -> Optional[str]:
        """The unit of the short labels "≤ 01", "01 - 02" and "> 05": a line "Em anos:" above them, with only such lines between."""
        page, units = self.pages[item.page], set()
        for span in page.matches(normalize(item.quote)):
            lines = page.text[:page.text.find("\n", span[0]) if "\n" in page.text[span[0]:] else None].split("\n")
            if not lines[-1].strip().startswith(label):
                return None
            above = [line.strip() for line in lines[:-1]]
            while above and re.match(rf"(?:{_SHORT_LABEL.pattern})\s+[0-9(-]", above[-1]):
                above.pop()
            found = re.fullmatch(r"em (anos|meses):?", above[-1], re.I) if above else None
            units.add(found[1].casefold() if found else "")
        return units.pop() if len(units) == 1 else None

    @staticmethod
    def _months_agree(label: str, start: int, end: Optional[int], ends: set[int]) -> bool:
        label = re.sub(r"^\s*>\s*(?:de\s+)?", "mais de ", re.sub(r"^\s*<\s*(?:de\s+)?", "menos de ", label))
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
        # "37 dias na controladora e 47 no consolidado": the word "dias" also counts for the 2nd number.
        shared = re.compile(rf"[0-9]+\s+dias\s+na\s+controladora,?\s+e\s+(?:de\s+)?{re.escape(item.amounts[0])}\s+no\s+consolidado\b", re.I)
        if not any((number.value == days and re.match(r"\s*dias\b", page.text[number.end:number.end + 8], re.I))
                   or shared.search(page.text, *span) for span in spans for number in page.numbers_in(span)):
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


def _leases(checker: _Checker, items: list[MaturityBucketItem], pages: list[Page], reference: date) -> tuple[list[MaturityBucketRecord], list[str]]:
    """The proven maturities of the leases, and the problems.

    The debt check allows 1 amount for each period of a table line. A lease table can print 2, the undiscounted and the carrying one,
    so the carrying items of such a line go through a check of their own. The 2 amounts of a period must be 2 numbers of the
    page, and the undiscounted one cannot be the smaller.
    """
    def period(item):
        return (item.page, normalize(item.quote), item.period_basis, item.from_months, item.to_months, item.first_year, item.last_year)

    undiscounted = {period(item) for item in items if item.amount_basis == "undiscounted"}
    apart = [index for index, item in enumerate(items) if item.amount_basis == "carrying" and period(item) in undiscounted]
    parts = [(checker, [index for index in range(len(items)) if index not in apart])]
    if apart:
        parts.append((_Checker(pages, run_id="check", reference_date=reference, reader="text", filed_debt=None), apart))
    for one, indexes in parts:
        one.read(Extraction(debt_lines=[], maturity_buckets=[items[index] for index in indexes], covenants=[]), 1, defaultdict(set))
    if apart:
        kept = [one.kept["maturity_bucket"] for one, _ in parts]
        for carrying in list(kept[1]):
            for other in list(kept[0]):
                if other.item.page != carrying.item.page:
                    continue
                inflation = period(other.item) == period(carrying.item) and other.page.heading_names_inflation(other.span[0])
                same = {number.start for number in other.chosen} & {number.start for number in carrying.chosen}
                if same or inflation or (period(other.item) == period(carrying.item) and other.total() < carrying.total()):
                    detail = "2 items claim the same number" if same else "the 2 columns are with and without future inflation" if inflation \
                        else "the undiscounted amount is smaller than the carrying one"
                    parts[0][0]._remove([other], 1, "period_given_twice", detail)
                    parts[1][0]._remove([carrying], 1, "period_given_twice", detail)
    records, problems = [], []
    for one, indexes in parts:
        result = one.finish()
        records += result.records["maturity_bucket"]
        problems += [(indexes[drop.index], f"lease maturity {indexes[drop.index]}: {drop.reason}: {drop.detail}") for drop in result.drops]
    return records, [text for _, text in sorted(problems)]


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
    result.lease_maturities, problems = _leases(checker, reading.lease_maturities, pages, reference_date)
    result.problems += problems
    result.problems += [f"lease maturity {index}: includes_leases is false"
                        for index, item in enumerate(reading.lease_maturities) if not item.includes_leases]
    proven = {found.item.kind for found in result.obligations if found.item.measure != "term_days"}
    result.problems += _answers(reading, checker.pages, proven)
    return result
