"""What the 4 readers share: text that knows its pages, the rows of the linked store, printed numbers and metrics.

A row is (table, fields). read.py adds the document, the issuer and the reader to it.
"""
from __future__ import annotations

import calendar
import re
import unicodedata
from bisect import bisect_right
from decimal import Decimal
from typing import Any, Callable, Optional

from src.linked.records import QUOTE_LIMIT

Page = tuple[int, str]
Row = tuple[str, dict[str, Any]]

NUMBER = r"(?:R\$ ?)?-?(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d+)? ?[%x]?"
COMPARATORS = {"<=": "<=", "=<": "<=", "≤": "<=", ">=": ">=", "=>": ">=", "≥": ">=", "<": "<", ">": ">"}
SIGN = r"<=|=<|≤|>=|=>|≥|<|>"
# A grade on a national scale, with the marks of the 3 large agencies: brAA+, AA+(bra), AAA (bra), Aa1.br, AAA.br.
GRADE = r"(?:br)?(?:AAA|AA|Aa|A|BBB|BB|Baa|Ba|B|CCC|CC|Caa|Ca|C|D|RD|SD)[1-3]?[+-]?(?: ?\(bra\)|\.br)?"
ISIN = r"[A-Z]{2}[A-Z0-9]{9}[0-9]"


class UnknownLayout(Exception):
    """The printed marks of the layout are missing, or a table does not add up. The message says which."""


class Text:
    """The text of some pages as 1 string, without the header that is on each page. A place in it has a page."""

    def __init__(self, pages: list[Page], header: Optional[str] = None):
        self.numbers = [number for number, _ in pages]
        self.starts, parts, length = [], [], 0
        for _, text in pages:
            text = re.sub(r"[ \t\xa0]*\r?\n", "\n", text).strip()
            if header and (top := re.match(header, text)):
                text = text[top.end():]
            self.starts.append(length)
            parts.append(text + "\n")
            length += len(parts[-1])
        self.text = "".join(parts)

    def quote(self, start: int, end: int) -> dict[str, Any]:
        """The page and the words of a place. Of a place on 2 pages, the part on the last one: a value is at the end."""
        last = bisect_right(self.starts, end - 1) - 1
        words = " ".join(self.text[max(start, self.starts[last]):end].split())
        if len(words) > QUOTE_LIMIT:
            words = words[:QUOTE_LIMIT + 1].rsplit(" ", 1)[0]
        return {"page": self.numbers[last], "quote": words}

    def section(self, start: str, end: str) -> Optional[tuple[int, int]]:
        """From the end of the first line that matches `start` to the next match of `end`, or to the end of the text."""
        if not (first := re.search(start, self.text, re.M)):
            return None
        last = re.compile(end, re.M).search(self.text, first.end())
        return first.end(), last.start() if last else len(self.text)


def split(pages: list[Page], is_cover: Callable[[str], object]) -> list[list[Page]]:
    """The reports of a file: each begins with a cover. The file must begin with one."""
    reports: list[list[Page]] = []
    for number, text in pages:
        if is_cover(text.replace("\r\n", "\n")):
            reports.append([])
        elif not reports:
            raise UnknownLayout("the first page is not the cover that this trustee prints")
        reports[-1].append((number, text))
    return reports


def plain(text: str) -> str:
    """Lower case, no accents, single spaces."""
    text = unicodedata.normalize("NFKD", text)
    return " ".join("".join(char for char in text if not unicodedata.combining(char)).lower().split())


def number(printed: str) -> float:
    return float(Decimal(re.sub(r"[^\d,-]", "", printed).replace(",", ".")))


def unit(metric: str, *printed: Optional[str]) -> str:
    """The unit of the printed numbers of 1 test. Numbers with different units are not 1 test."""
    units = {
        "percent" if "%" in one else "reais" if "R$" in one or metric in ("equity", "cash") else "times"
        for one in printed if one
    }
    if len(units) != 1:
        raise UnknownLayout(f"limit and level have different units: {printed}")
    return units.pop()


def metric_of(name: str) -> str:
    """The metric of a printed name. Anything that is not surely one of the 6 is `other`."""
    top, _, bottom = (part.strip(" ()") for part in plain(name).partition("/"))
    if "divida" in top and "liquid" in top and re.match(r"ebitda|lajida", bottom):
        return "net_debt_to_ebitda"
    if re.match(r"ebitda|lajida", top) and re.match(r"(despesas?|resultado) .*financeir|juros", bottom):
        return "ebitda_to_interest"
    if "divida" in top and bottom.startswith("patrimonio liquido"):
        return "debt_to_equity"
    if "liquidez corrente" in top or (top.startswith("ativo circulante") and bottom.startswith("passivo circulante")):
        return "current_ratio"
    if not bottom and top.startswith("patrimonio liquido"):
        return "equity"
    if not bottom and re.match(r"(caixa|disponibilidades?)\b", top):
        return "cash"
    return "other"


def month_end(year: int, month: int) -> str:
    return f"{year}-{month:02d}-{calendar.monthrange(year, month)[1]}"


def iso_date(printed: str) -> str:
    day, month, year = printed.split("/")
    return f"{year}-{month}-{day}"


def instrument(code: Optional[str], issue: str, series: str, place: dict, isin: Optional[str] = None) -> Row:
    return "instrument", {"asset_code": code, "isin": isin, "issue": issue, "series": series, **place}


def covenant(code: Optional[str], state: str, place: Optional[dict] = None, **values: Any) -> Row:
    fields = ("metric", "metric_as_written", "comparator", "limit_value", "level", "level_unit", "period_end",
              "result_as_printed", "breach_condition", "index_owner")
    return "covenant_test", {
        "asset_code": code, "state": state, **dict.fromkeys(fields), **values, **(place or {})
    }


def rating(code: Optional[str], state: str, place: Optional[dict] = None, **values: Any) -> Row:
    fields = ("agency_name", "grade", "rating_date")
    return "rating_claim", {"asset_code": code, "state": state, **dict.fromkeys(fields), **values, **(place or {})}


def services(text: Text, codes: list[Optional[str]], pattern: str) -> list[Row]:
    """The trustee of each asset code, with the sentence where the trustee names itself."""
    found = re.search(pattern, text.text, re.M | re.S)
    return [("service", {"asset_code": code, **text.quote(*found.span())}) for code in codes if found and code]


def tests(codes: list[Optional[str]], read_table: Callable[[], list[tuple[str, dict, dict]]]) -> list[Row]:
    """The covenant rows of a report, for each of its series. A table that does not add up is refused whole."""
    try:
        found = read_table()
    except UnknownLayout:
        found = [("unknown_layout", {}, {})]
    return [covenant(code, state, place, **values) for code in codes for state, place, values in found]
