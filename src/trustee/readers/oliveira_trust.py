"""Oliveira Trust. The series are the columns of 1 table, and a line of it has 1 value for each series.

The covenant table is for the year. Its text gives the 3 names of a row first, and then the 3 values:

    ÍNDICE 2025 / Dívida líquida/EBITDA / Limite / Resultado / 3,490 / <=4,500 / Ok

A report with no covenant has no such table, and says it at the item III of the rule of CVM.
"""
from __future__ import annotations

import re
from typing import Optional

from src.trustee.readers.common import (
    COMPARATORS, GRADE, ISIN, NUMBER, SIGN, Page, Row, Text, UnknownLayout, instrument, iso_date, metric_of, number,
    rating, services, split, tests, unit,
)

COVER = r"^(\d+)ª Emissão de "
SERIES_TABLE = r"^CARACTERÍSTICAS DA\(S\) SÉRIE\(S\) "
COLUMNS = re.compile(
    SERIES_TABLE + r"(?P<series>[^\n]+)\nCÓDIGO DO ATIVO (?P<codes>.+?)\n"
    r"CÓDIGO DO ISIN (?P<isins>.+?)\nDATA DE EMISSÃO ",
    re.M | re.S,
)
NONE = r"Não há\.?"
CLAIM = rf"({GRADE}) emitida pela ([^\n]+?) em\s(\d\d/\d\d/\d{{4}})"
OF_BOTH = rf"({GRADE}) ?\(emissora\) e ({GRADE}) ?\(emissão\) pela ([^\n]+?) em\s(\d\d/\d\d/\d{{4}})"
TEST = re.compile(
    rf"(?P<name>[^\d\n][^\n]*(?:\n[^\d\n][^\n]*)??)\nLimite\nResultado\n(?P<level>{NUMBER})\n"
    rf"(?P<sign>{SIGN}) ?(?P<limit>{NUMBER})\n(?P<result>[^\d\n]{{2,30}})\n"
)


def read(pages: list[Page]) -> tuple[int, list[Row]]:
    """The year and the rows of each report in the file."""
    reports = [Text(report) for report in split(pages, _is_cover)]
    years = {re.search(r"^Exercício de (\d{4})$", report.text, re.M)[1] for report in reports}
    if len(years) != 1:
        raise UnknownLayout(f"1 year expected on the covers, found {sorted(years)}")
    year = int(years.pop())
    return year, [row for report in reports for row in _report(report, year)]


def _is_cover(text: str) -> bool:
    text = re.sub(r"[ \t]+$", "", text, flags=re.M)
    marks = (COVER, r"^Relatório Anual do Agente Fiduciário$", r"^Exercício de \d{4}$", r"^PARTICIPANTES$")
    return all(re.search(mark, text, re.M) for mark in marks)


def _report(report: Text, year: int) -> list[Row]:
    issue = re.search(COVER, report.text, re.M)[1]
    tables = list(COLUMNS.finditer(report.text))
    if not tables or len(tables) != len(re.findall(SERIES_TABLE, report.text, re.M)):
        raise UnknownLayout("no table of the series")
    rows, codes = [], []
    for table, following in zip(tables, [*tables[1:], None]):
        series = re.findall(r"(\d+)ª|Única", table["series"])
        found = re.findall(rf"{NONE}|[A-Z0-9]{{4,}}", table["codes"])
        isins = re.findall(rf"{NONE}|{ISIN}", table["isins"])
        if not series or not len(series) == len(found) == len(isins):
            raise UnknownLayout("the series, asset codes and ISIN do not fit")
        here = [None if re.fullmatch(NONE, code) else code for code in found]
        place = report.quote(table.start(), table.end("isins"))
        for code, number_of_series, isin in zip(here, series, isins):
            isin = None if re.fullmatch(NONE, isin) else isin
            rows.append(instrument(code, issue, number_of_series or "1", place, isin))
        rows += _ratings(report, here, table.end(), following.start() if following else len(report.text))
        codes += here
    rows += services(report, codes, r"^A Oliveira Trust declara .*?Agente Fiduciário")
    return rows + tests(codes, lambda: _covenants(report, year))


def _ratings(report: Text, codes: list[Optional[str]], start: int, end: int) -> list[Row]:
    line = re.compile(r"^RATING (.+?)\n(?=PAGAMENTOS EFETUADOS|\Z)", re.M | re.S).search(report.text, start, end)
    if not line:
        return [rating(code, "not_stated") for code in codes]
    if len(codes) == 1 and (both := re.fullmatch(OF_BOTH, line[1])):
        same = {"agency_name": both[3], "rating_date": iso_date(both[4])}
        place = report.quote(*line.span())
        return [
            rating(code, "read", place, grade=grade, **same) for code, grade in ((None, both[1]), (codes[0], both[2]))
        ]
    cells = list(re.finditer(rf"{CLAIM}|{NONE}", line[1]))
    if len(cells) != len(codes) or re.sub(rf"{CLAIM}|{NONE}|[\s.]", "", line[1]):
        return [rating(code, "unknown_layout") for code in codes]
    rows = []
    for code, cell in zip(codes, cells):
        place = report.quote(line.start(), line.start(1) + cell.end())
        if cell[1]:
            values = {"grade": cell[1], "agency_name": cell[2], "rating_date": iso_date(cell[3])}
            rows.append(rating(code, "read", place, **values))
        else:
            rows.append(rating(code, "no_rating", place))
    return rows


def _covenants(report: Text, year: int) -> list[tuple[str, dict, dict]]:
    limits = report.section(r"^COMENTÁRIOS SOBRE INDICADORES ECONÔMICOS", r"^INFORMAÇÕES OBRIGATÓRIAS")
    if not limits:
        item = report.section(r"^Inciso III do art", r"^Inciso IV do art")
        none = item and re.compile(r"^Não há previsão desta obrigação nos Instrumentos de\sEmissão\.", re.M).search(
            report.text, *item)
        if not none:
            raise UnknownLayout("no table, and no words that say that there is none")
        return [("no_covenant", report.quote(*none.span()), {})]
    table = re.compile(r"^ÍNDICE (\d{4})\n", re.M).search(report.text, *limits)
    if not table or int(table[1]) != year:
        raise UnknownLayout("no table for the year")
    rows, place = [], table.end()
    while found := TEST.match(report.text, place, limits[1]):
        name = " ".join(found["name"].split())
        metric = metric_of(name)
        rows.append(("read", report.quote(*found.span()), {
            "metric": metric, "metric_as_written": name, "comparator": COMPARATORS[found["sign"]],
            "limit_value": number(found["limit"]), "level": number(found["level"]),
            "level_unit": unit(metric, found["limit"], found["level"]), "period_end": f"{year}-12-31",
            "result_as_printed": found["result"], "index_owner": "issuer",  # the title says "do emissor"
        }))
        place = found.end()
    if not rows or report.text[place:limits[1]].strip():
        raise UnknownLayout("a row of the covenant table is not complete")
    return rows
