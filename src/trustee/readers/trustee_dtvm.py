"""Trustee DTVM. The asset codes and ISIN are lists by series, and the rating has a table with its last change.

The covenant table numbers its lines, and a covenant is written with these numbers:

    *em milhares de Reais 1ITR 2ITR 3ITR 4ITR
    1 Dívida Líquida 100 110 120 130
    2 EBITDA Ajustado 50 50 50 50
    (i) (1) / (2) ≤ 3,50 2,00 2,20 2,40 2,60

Each line must have 1 number for each quarter, and each level must be the ratio of the 2 lines that it names, or the
table is refused. The text of a page can come in another order than on the page, so the rating table is looked for in
the whole report.
"""
from __future__ import annotations

import re
from typing import Optional

from src.trustee.readers.common import (
    COMPARATORS, GRADE, ISIN, NUMBER, SIGN, Page, Row, Text, UnknownLayout, instrument, iso_date, metric_of, month_end,
    number, rating, services, split, tests, unit,
)

HEADER = r"RELATÓRIO ANUAL \d{4}\n[^\n]*www\.fiduciario\.com\.br Página \d+\n"
COVER = r"^(\d+)ª Emissão de "
TABLE = re.compile(r"^\*em [^\n]*? Reais((?: \dITR)+)\n", re.M)


def read(pages: list[Page]) -> tuple[int, list[Row]]:
    """The year and the rows of each report in the file."""
    if not any(re.match(r"\s*" + HEADER, re.sub(r"[ \t]*\r?\n", "\n", text)) for _, text in pages):
        raise UnknownLayout("no page has the header of this trustee")
    years = {year for _, text in pages for year in re.findall(r"^\s*RELATÓRIO ANUAL (\d{4})\s", text)}
    if len(years) != 1:
        raise UnknownLayout(f"1 year expected, found {sorted(years)}")
    year = int(years.pop())
    reports = [Text(report, HEADER) for report in split(pages, _is_cover)]
    return year, [row for report in reports for row in _report(report, year)]


def _is_cover(text: str) -> bool:
    return bool(re.search(COVER, text, re.M)) and "www.fiduciario.com.br" not in text


def _by_series(report: Text, label: str, value: str) -> dict[str, re.Match]:
    """The values of a list by series. A value with no series is the one of a single series."""
    start = re.search(rf"^{label}:\n", report.text, re.M)
    found, place = {}, start.end() if start else len(report.text)
    while one := re.compile(rf"(?:(\d+)ª Série: )?({value})\n").match(report.text, place):
        found[one[1] or "1"] = one
        place = one.end()
        if not one[1]:
            break
    return found


def _report(report: Text, year: int) -> list[Row]:
    issue = re.search(COVER, report.text, re.M)[1]
    found = _by_series(report, "Código do Ativo", r"[A-Z0-9]{4,}")
    isins = _by_series(report, "Código ISIN", ISIN)
    count = re.search(r"^Número de Séries:\n(\d+)", report.text, re.M)
    if not found or not count or int(count[1]) != len(found) or (isins and isins.keys() != found.keys()):
        raise UnknownLayout("the series, asset codes and ISIN do not fit")
    codes = [one[2] for one in found.values()]
    start = report.text.index("Código do Ativo:")
    rows = [
        instrument(one[2], issue, series, report.quote(start, one.end()), isins[series][2] if isins else None)
        for series, one in found.items()
    ]
    rows += _ratings(report, codes, issue)
    rows += services(report, codes, r"A Trustee DTVM\s+não se responsabiliza[^.]*")
    return rows + tests(codes, lambda: _covenants(report, year))


def _ratings(report: Text, codes: list[Optional[str]], issue: str) -> list[Row]:
    table = re.compile(
        r"^([^\n]+)\nClasse Rating Atual Rating Anterior Última Alteração\n"
        rf"Debêntures {issue}ª\sEmissão ({GRADE}) (?:{GRADE}|-) (\d\d/\d\d/\d{{4}})$", re.M)
    found = list(table.finditer(report.text))
    if not found or len(found) != report.text.count("Classe Rating Atual"):
        return [rating(code, "unknown_layout") for code in codes]
    return [
        rating(code, "read", report.quote(*one.span()), grade=one[2], agency_name=one[1], rating_date=iso_date(one[3]))
        for code in codes for one in found
    ]


def _covenants(report: Text, year: int) -> list[tuple[str, dict, dict]]:
    title = re.search(r"^ÍNDICES E LIMITES FINANCEIROS\n(Não se aplica[^\n]*)?", report.text, re.M)
    if title and title[1]:
        return [("no_covenant", report.quote(*title.span()), {})]
    tables = list(TABLE.finditer(report.text))
    if len(tables) != 1 or not re.search(rf"Covenants de {year}:", report.text):
        raise UnknownLayout("1 covenant table of the year expected")
    quarters = [int(one) for one in re.findall(r"(\d)ITR", tables[0][1])]
    if quarters != sorted(set(quarters) & {1, 2, 3, 4}):
        raise UnknownLayout(f"quarters {quarters}")
    values = rf"((?: {NUMBER}){{{len(quarters)}}})"
    lines, rows, place = {}, [], tables[0].end()
    while part := re.compile(rf"(\d+) ([^\d\n].*?){values}\n").match(report.text, place):
        lines[part[1]] = part[2], [number(one) for one in re.findall(NUMBER, part[3])]
        place = part.end()
    test = re.compile(rf"\([ivx]+\) \((\d+)\) / \((\d+)\) ({SIGN}) ({NUMBER}){values}\n")
    while found := test.match(report.text, place):
        if not {found[1], found[2]} <= lines.keys():
            raise UnknownLayout("a covenant of a line that is not in the table")
        (top, tops), (bottom, bottoms) = lines[found[1]], lines[found[2]]
        name = f"{top} / {bottom}"
        metric = metric_of(name)
        for quarter, level, above, below in zip(quarters, re.findall(NUMBER, found[5]), tops, bottoms):
            _check(level, above, below)
            rows.append(("read", report.quote(*found.span()), {
                "metric": metric, "metric_as_written": name, "comparator": COMPARATORS[found[3]],
                "limit_value": number(found[4]), "level": number(level), "level_unit": unit(metric, found[4], level),
                "period_end": month_end(year, 3 * quarter), "index_owner": "issuer",  # "obrigações da Emissora"
            }))
        place = found.end()
    if not rows or not report.text.startswith("GARANTIA\n", place):
        raise UnknownLayout("a line of the covenant table does not fit its columns")
    return rows


def _check(level: str, above: float, below: float) -> None:
    """The printed level must be the one of the 2 lines that it names, or a number is in the wrong column or line."""
    scale = 100 if "%" in level else 1
    if not below or abs(above / below * scale - number(level)) > max(0.02 * scale, abs(number(level)) * 0.01):
        raise UnknownLayout(f"the level {level} is not {above} / {below}")
