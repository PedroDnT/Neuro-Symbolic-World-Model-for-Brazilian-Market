"""Vórtx. Section 1.2 has a block for each series with the asset code (IF), the ISIN and the rating.

The report gives no covenant: section 10 sends the reader to the site. When the issue has no asset in circulation,
section 1.2 is empty, and only the cover names the series.
"""
from __future__ import annotations

import re

from src.trustee.readers.common import (
    ISIN, Page, Row, Text, UnknownLayout, covenant, instrument, rating, services, split,
)

HEADER = r"\d{4} - (?:[^\n]*\n)?[^\n]*EMISSÃO - SÉRIES? [^\n]*\n\d+\n"
COVER = r"\s*RELATÓRIO ANUAL DO\s+AGENTE FIDUCIÁRIO (\d{4})\s"
ISSUE = re.compile(r"(Série Única|\d+ª[^\n]*?\sSéries?)\sda\s(\d+)ª\sEmissão")
BLOCK = r"^Série (ÚNICA|\d+)$"
SENT_AWAY = r"As análises de Covenants Financeiros, quando aplicáveis, se encontram na aba"


def read(pages: list[Page]) -> tuple[int, list[Row]]:
    """The year and the rows of each report in the file."""
    reports = [Text(report, HEADER) for report in split(pages, lambda text: re.match(COVER, text))]
    years = {re.match(COVER, report.text)[1] for report in reports}
    if len(years) != 1:
        raise UnknownLayout(f"1 year expected on the covers, found {sorted(years)}")
    return int(years.pop()), [row for report in reports for row in _report(report)]


def _report(report: Text) -> list[Row]:
    cover = ISSUE.search(report.text)
    limits = report.section(r"^1\.2 Dados da emissão$", r"^1\.3 Principais Contratos$")
    if not cover or not limits:
        raise UnknownLayout("no issue on the cover, or no section 1.2")
    issue, rows, codes = cover[2], [], []
    blocks = list(re.compile(BLOCK, re.M).finditer(report.text, *limits))
    if not blocks and report.text[slice(*limits)].strip():
        raise UnknownLayout("section 1.2 has no block of a series")
    if not blocks:
        codes = [None]
        rows += [instrument(None, issue, series, report.quote(*cover.span())) for series in _series(cover[1])]
        rows.append(rating(None, "not_stated"))
    for block, following in zip(blocks, [*blocks[1:], None]):
        end = following.start() if following else limits[1]
        keys = re.compile(rf"\nIF ([A-Z0-9]{{4,}})\nISIN ({ISIN}|-|Não há)$", re.M)
        found = keys.match(report.text, block.end(), end)
        if not found:
            raise UnknownLayout("a series without its asset code and ISIN")
        code, isin = found[1], found[2] if re.fullmatch(ISIN, found[2]) else None
        series = "1" if block[1] == "ÚNICA" else block[1]
        codes.append(code)
        rows.append(instrument(code, issue, series, report.quote(block.start(), found.end()), isin))
        line = re.compile(r"^Rating ([^\n]+)", re.M).search(report.text, found.end(), end)
        if line and line[1].startswith("Não existe rating"):
            rows.append(rating(code, "no_rating", report.quote(*line.span())))
        else:
            rows.append(rating(code, "unknown_layout" if line else "not_stated"))
    rows += services(report, codes, r"^A Vórtx Distribuidora .*?Agente\s+Fiduciário")
    section = report.section(r"^10\. Covenants financeiros$", r"^11\. ")
    sent_away = section and re.match(SENT_AWAY, report.text[slice(*section)].strip())
    return rows + [covenant(code, "not_in_document" if sent_away else "unknown_layout") for code in codes]


def _series(printed: str) -> list[str]:
    """The series on the cover: "Série Única", "1ª Série", "1ª e 2ª Séries" or "1ª até 5ª Série"."""
    numbers = [int(one) for one in re.findall(r"(\d+)ª", printed)] or [1]
    if "até" in printed:
        numbers = list(range(numbers[0], numbers[-1] + 1))
    return [str(one) for one in numbers]
