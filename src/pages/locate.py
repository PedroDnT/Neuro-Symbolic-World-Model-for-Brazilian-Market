"""Find the pages of the notes that hold debt, maturity or covenant content.

A page is a hit for each rule that it meets:

    debt      a debt word, and 3 indexer words; or 6 debt words, and 1 indexer, maturity or
              covenant word; or the heading of a debt note ("14. EMPRÉSTIMOS, ...")
    maturity  a debt word, and 3 different years from 2 to 8 years after the year of the
              statements (the lines of a repayment schedule), with a maturity word or 3 debt
              words; or a debt word and 2 time bands ("1 a 2 anos", "acima de 5 anos")
    covenant  a covenant word; or a debt word with "cláusulas contratuais" or "compromissos
              financeiros"

The page after each hit is kept too ("next"), because tables run over the page end, and so
are 1 or 2 pages between 2 kept pages when they hold a debt word ("between"), because a
debt note is continuous.

The rule prefers 1 page too many: a page that is not stored cannot be read later. On the
DFP 2025 it keeps 11 to 34 pages of notes that have 50 to 149. Its limit: content on a page
with no text layer (a scan) is not found.
"""
from __future__ import annotations

import re

MIN_INDEXERS, DENSE_DEBT_WORDS, MIN_YEARS, MIN_YEAR_DEBT_WORDS, MIN_BANDS = 3, 6, 3, 3, 2
MAX_GAP = 2

DEBT = re.compile(
    r"empr[ée]stimos|financiamentos|deb[êe]ntures|notas\s+comerciais|\bbonds?\b|senior\s+notes", re.I
)
DEBT_HEADING = re.compile(
    r"^[ \t]*(?:nota\s+)?\d{1,2}(?:\.\d{1,2})?[ \t]*[.)–-]?[ \t]*(?:empr[ée]stimos|financiamentos|deb[êe]ntures)", re.I | re.M
)
INDEXER = re.compile(
    r"\bCDI\b|\bIPCA\b|\bSELIC\b|\bTJLP\b|\bTLP\b|\bSOFR\b|\bLIBOR\b|pr[ée][- ]?fixad|indexador|"
    r"%\s*a\.\s?a\.|juros\s+(?:fixos|vari[áa]veis)", re.I
)
MATURITY = re.compile(r"cronograma|vencimentos?|\bap[óo]s\b|a\s+partir\s+de|em\s+diante", re.I)
BAND = re.compile(
    r"\d+\s+a\s+\d+\s+anos|(?:mais|acima|superior)\s+(?:de|a)\s+(?:\d+|dois|tr[êe]s|cinco)\s+anos", re.I
)
COVENANT = re.compile(
    r"\bcovenants?\b|cl[áa]usulas?\s+restritivas?|vencimento\s+antecipad|cross[\s-]+default|"
    r"[íi]ndices?\s+financeiros|d[íi]vida\s+l[íi]quida[^.]{0,80}EBITDA",
    re.I,
)
COVENANT_WITH_DEBT = re.compile(r"cl[áa]usulas\s+contratuais|compromissos\s+financeiros", re.I)
YEAR = re.compile(r"\b20\d\d\b")


def page_hits(text: str, statement_year: int) -> list[str]:
    """The rules that 1 page meets."""
    text = text.replace("\ufffe", "-")  # PDFium writes U+FFFE for a hyphen at a line end
    debt, indexers = len(DEBT.findall(text)), len(INDEXER.findall(text))
    maturity = bool(MATURITY.search(text))
    covenant = bool(COVENANT.search(text) or (debt and COVENANT_WITH_DEBT.search(text)))
    years = {int(year) for year in YEAR.findall(text)} & set(range(statement_year + 2, statement_year + 9))
    hits = []
    dense = debt >= DENSE_DEBT_WORDS and (indexers or maturity or covenant)
    if (debt and indexers >= MIN_INDEXERS) or dense or DEBT_HEADING.search(text):
        hits.append("debt")
    schedule = len(years) >= MIN_YEARS and (maturity or debt >= MIN_YEAR_DEBT_WORDS)
    if debt and (schedule or len(BAND.findall(text)) >= MIN_BANDS):
        hits.append("maturity")
    if covenant:
        hits.append("covenant")
    return hits


def locate(pages: list[str], statement_year: int) -> dict[int, list[str]]:
    """Page number (from 1) -> the rules that kept it. A page with no text is never kept."""
    located: dict[int, list[str]] = {}
    for number, text in enumerate(pages, start=1):
        hits = page_hits(text, statement_year)
        if hits:
            located[number] = hits
    for number in list(located):
        if number < len(pages) and pages[number].strip():
            located.setdefault(number + 1, ["next"])
    kept = sorted(located)
    for before, after in zip(kept, kept[1:]):
        gap = range(before + 1, after)
        if len(gap) <= MAX_GAP and any(DEBT.search(pages[number - 1]) for number in gap):
            located.update({number: ["between"] for number in gap if pages[number - 1].strip()})
    return dict(sorted(located.items()))
