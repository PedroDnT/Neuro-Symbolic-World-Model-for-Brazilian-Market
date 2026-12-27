"""Pentágono. The report has numbered sections: 1 parties, 2 series with their ratings, 6 covenants, 7 guarantees.

The covenant table has the months as columns, but its text gives 1 cell after the other, line by line:

    ÍNDICE MARÇO JUNHO SETEMBRO DEZEMBRO*
    Dívida Líquida/ EBITDA N/A
    Limite<=3,50 / Apurado=1,11 / Atendido      (3 lines for each cell)

So a row is right only when it has exactly 1 cell for each month. An empty cell cannot be seen: the row is then short,
and the whole table is refused. A closing report ("relatório de encerramento") has only sections 1 and 2.
"""
from __future__ import annotations

import re
from typing import Any, Optional

from src.trustee.readers.common import (
    COMPARATORS, GRADE, NUMBER, SIGN, Page, Row, Text, UnknownLayout, instrument, metric_of, month_end, number, plain,
    rating, services, split, tests, unit,
)

HEADER = r"RELATÓRIO ANUAL DO AGENTE FIDUCIÁRIO\nEXERCÍCIO DE \d{4}\n?"
COVER = r"^(\d+)ª Emissão de "
SERIES = r"^(?:(\d+)ª SÉRIE|SÉRIE ÚNICA)\nCÓDIGO DO ATIVO (\S+)$"
MONTHS = {"MARÇO": 3, "JUNHO": 6, "SETEMBRO": 9, "DEZEMBRO": 12}
TABLE = re.compile(r"^ÍNDICE((?: [A-ZÇ]+)+)\**$", re.M)
CONTACT = r"\*Conforme disposto nos documentos da operação\..*?@pentagonotrustee\.com\.br\n"
LATE = r"Não (?:recebid|enviad|disponibilizad)[oa]s?|(?:Pendente de|Aguardando) (?:recebimento|envio)"
CELL = re.compile(
    rf"N/A(?=\s)|Limite ?=? ?(?P<sign>{SIGN})? ?(?P<limit>{NUMBER})\n"
    rf"(?:Apurado ?= ?(?P<level>{NUMBER})\n(?P<result>(?:Não )?[Aa]tendido)|(?:Apurado ?= ?)?(?P<late>{LATE}))\**$"
    rf"|(?P<only_late>{LATE})$", re.M,
)
AGENCY = r"(?:Fitch|Moody|Standard|S&P|Austin|Liberum|SR Rating)[^\n]*"


def read(pages: list[Page]) -> tuple[int, list[Row]]:
    """The year and the rows of each report in the file."""
    reports = [Text(report, HEADER) for report in split(pages, _is_cover)]
    years = {year for report in reports for year in re.findall(r"^EXERCÍCIO DE (\d{4})$", report.text, re.M)}
    if len(years) != 1:
        raise UnknownLayout(f"1 year expected on the covers, found {sorted(years)}")
    year = int(years.pop())
    return year, [row for report in reports for row in _report(report, year)]


def _is_cover(text: str) -> bool:
    return bool(re.match(r"\s*" + HEADER, text) and re.search(COVER, text, re.M) and "1. PARTES" not in text)


def _report(report: Text, year: int) -> list[Row]:
    if len(re.findall(r"^1\. PARTES$", report.text, re.M)) != 1:
        raise UnknownLayout("a cover without its section 1")
    closing = "RELATÓRIO DE ENCERRAMENTO" in report.text
    limits = report.section(r"^2\. CARACTERÍSTICAS DA EMISSÃO$", r"^3\. PAGAMENTOS|^PENTÁGONO S\.A\.")
    if not limits:
        raise UnknownLayout("no section 2")
    issue = re.search(COVER, report.text, re.M)[1]
    series = list(re.compile(SERIES, re.M).finditer(report.text, *limits))
    if not series or len(series) != report.text.count("CÓDIGO DO ATIVO", *limits):
        raise UnknownLayout("the asset codes and the series do not fit")

    rows, codes = [], []
    for found, following in zip(series, [*series[1:], None]):
        code = found[2] if re.fullmatch(r"[A-Z0-9]{4,}", found[2]) else None
        codes.append(code)
        rows.append(instrument(code, issue, found[1] or "1", report.quote(*found.span())))
        rows += _ratings(report, code, found.end(), following.start() if following else limits[1])
    rows += services(report, codes, r"^AGENTE FIDUCIÁRIO Pentágono[^\n]*|^PENTÁGONO S\.A\. D[^\n]*")
    return rows + tests(codes, lambda: _covenants(report, year, closing))


def _ratings(report: Text, code: Optional[str], start: int, end: int) -> list[Row]:
    label = re.compile(r"^CLASSIFICAÇÃO DE RISCO \(RATING\) VIGENTE\nDA EMISSÃO\*?\s+", re.M).search(
        report.text, start, end)
    if not label:
        return [rating(code, "unknown_layout" if "RATING" in report.text[start:end] else "not_stated")]
    if none := re.compile(r"N/A$|Não aplicável", re.M).match(report.text, label.end(), end):
        return [rating(code, "no_rating", report.quote(label.start(), none.end()))]
    rows, place = [], label.end()
    while found := re.compile(rf"({GRADE}) ({AGENCY})\n").match(report.text, place, end):
        rows.append(rating(code, "read", report.quote(label.start(), found.end()), grade=found[1], agency_name=found[2]))
        place = found.end()
    return rows or [rating(code, "unknown_layout")]


def _covenants(report: Text, year: int, closing: bool) -> list[tuple[str, dict, dict]]:
    limits = report.section(r"^6\. INDICADORES ECONÔMICOS, FINANCEIROS E DE ESTRUTURA DE CAPITAL", r"^7\. GARANTIAS")
    if not limits:
        return [("not_in_document" if closing else "unknown_layout", {}, {})]
    contact = re.compile(CONTACT, re.S).search(report.text, *limits)
    start = contact.end() if contact else limits[0]
    if none := re.compile(r"Não aplicável\.?\s*").fullmatch(report.text, start, limits[1]):
        return [("no_covenant", report.quote(report.text.rfind("\n", 0, limits[0]) + 1, none.end()), {})]

    tables = list(TABLE.finditer(report.text, start, limits[1]))
    if not tables:
        raise UnknownLayout("section 6 has no table")
    rows = []
    owner = report.text[start:tables[0].start()]
    for table, following in zip(tables, [*tables[1:], None]):
        end = following.start() if following else limits[1]
        found, rest = _table(report, table, end, year)
        rows += [(state, place, values | {"index_owner": _owner(report, owner)}) for state, place, values in found]
        # After the last cell come the notes, and then the company of the next table.
        after = report.text[rest:end]
        owner = re.sub(r"^\*.*?\.$\n?", "", after, flags=re.M | re.S)
        if not following and after.strip() and not after.lstrip().startswith("*"):
            raise UnknownLayout("words after the last cell")
    return rows


def _table(report: Text, table: re.Match, end: int, year: int) -> tuple[list[tuple[str, dict, dict]], int]:
    """The filled cells of 1 table, and the place after its last cell."""
    columns = table[1].split()
    if not set(columns) <= set(MONTHS) or len(set(columns)) != len(columns):
        raise UnknownLayout(f"columns {columns}")
    rows, place, cells = [], table.end(), list(CELL.finditer(report.text, table.end(), end))
    if not cells or len(cells) % len(columns):
        raise UnknownLayout(f"{len(cells)} cells do not fill {len(columns)} columns")
    for number_of_cell, cell in enumerate(cells):
        column = number_of_cell % len(columns)
        between = report.text[place:cell.start()].strip()
        if column == 0:
            label_start = place + len(report.text[place:cell.start()]) - len(report.text[place:cell.start()].lstrip())
            name = " ".join(between.split())
            mark = re.search(r"\**$", name)[0]
            name = name.rstrip("* ")
            if not name or re.search(r"Limite|Apurado|tendido|[=<>]", name) or name.startswith("*"):
                raise UnknownLayout(f"the name of a metric cannot be {name!r}")
            breach = _breach(report, cells[-1].end(), end, mark)
        elif between:
            raise UnknownLayout(f"words between 2 cells: {between!r}")
        place = cell.end()
        if cell[0] == "N/A":
            continue
        quote = report.quote(label_start, cell.end())
        if not quote["quote"].endswith(" ".join(cell[0].split())):
            quote = report.quote(*cell.span())
        rows.append((*_cell(cell, name), {"period_end": month_end(year, MONTHS[columns[column]])}
                     | {"breach_condition": breach}, quote))
    return [(state, quote, values | more) for state, values, more, quote in rows], place


def _cell(cell: re.Match, name: str) -> tuple[str, dict[str, Any]]:
    metric = metric_of(name)
    values: dict[str, Any] = {"metric": metric, "metric_as_written": name}
    if cell["limit"]:
        values |= {
            "comparator": COMPARATORS.get(cell["sign"], "not_stated"), "limit_value": number(cell["limit"]),
            "level_unit": unit(metric, cell["limit"], cell["level"]),
        }
    if not cell["level"]:
        return "not_received", values
    return "read", values | {"level": number(cell["level"]), "result_as_printed": cell["result"]}


def _breach(report: Text, start: int, end: int, mark: str) -> Optional[str]:
    """The note with the mark of the metric, when it says what makes a breach a default event."""
    if not mark:
        return None
    note = re.compile(rf"^{re.escape(mark)}(?!\*)(.*?)(?=^\*|\Z)", re.M | re.S).search(report.text[:end], start)
    if not note or not re.search(r"inadimplemento|vencimento antecipado", plain(note[1])):
        return None
    return report.quote(note.start(1), note.end(1))["quote"]


def _owner(report: Text, printed: str) -> str:
    """Whose ratios a table has: the company that is printed above it."""
    if re.search(r"\d|série", printed, re.I):
        raise UnknownLayout(f"a table of {printed.strip()!r}")
    name = _company(printed)
    issuer = re.search(r"^EMISSORA ([^\n]+)", report.text, re.M)
    if not name:
        return "not_stated"
    if name == "emissora" or (issuer and _company(issuer[1]) == name):
        return "issuer"
    annex = report.section(r"^ANEXO II$", r"^ANEXO III$")
    guarantees = plain(report.text[slice(*annex)]) if annex else ""
    return "guarantor" if re.search(rf"(?:fianca|fidejussoria)[^;]*?{re.escape(name)}", guarantees) else "not_stated"


def _company(name: str) -> str:
    return re.sub(r"\W*\bs\W?a\b.*$", "", plain(name))
