"""Find the pages of the notes that hold debt, maturity or covenant content, or debt outside the loan note.

A page is a hit for each rule that it meets:

    debt      a debt word, and 3 indexer words; or 6 debt words, and 1 indexer, maturity or
              covenant word; or the heading of a debt note ("14. EMPRÉSTIMOS, ...")
    maturity  a debt word, and 3 different years from 2 to 8 years after the year of the
              statements (the lines of a repayment schedule), with a maturity word or 3 debt
              words; or a debt word and 2 time bands ("1 a 2 anos", "acima de 5 anos")
    covenant  a covenant word; or a debt word with "cláusulas contratuais" or "compromissos
              financeiros"

The page after each hit is kept too ("next"), because tables run over the page end, and so
are 1 or 2 pages between 2 kept pages when they hold a debt word ("between").

A debt note is kept whole ("note"), also a page of it that meets no rule and holds no debt
word, for example a table that names each debenture only as "7th issue". The note starts at
its numbered heading ("16. Empréstimos, ...", "5.4 Empréstimos, ...") and ends on the page of
the next numbered heading ("17. ...", or "5.5 ..." and "6. ..."). That last page is kept,
because the end of the note can be above the heading. A page between 2 kept pages that is
in no debt note and holds no debt word stays out.

A number in parentheses is a heading only when the title is in capitals ("( 18 ) EMPRÉSTIMOS"),
and only another one ends its note, because footnotes look like "(2) Debêntures: ...".

When no kept page says the unit of the amounts, the first page that does is kept too ("unit"). Many
companies say it once for all the notes ("em milhares de reais", or "arredondados para o milhar mais
próximo") on a page that is not about debt.

Debt outside the loan note has its own rules, 1 for each type (GLOSSARY.md, "Company debt"). These facts are
often 1 sentence and not a table, so a page is a hit when it holds the words of the type and an amount near them:

    lease                 the words of a lease liability or of its changes, and 8 amounts on the page
    lease_note            a page of a numbered lease note, with 8 amounts and a lease word
    supplier_finance      "risco sacado", "forfait", or a sentence about an agreement or an assignment of
                          credit with suppliers: some companies describe the operation and never name it
    receivables_sold, acquisition_payable, share_financing, share_repurchase, guarantee, shareholder_loan

These rules only add pages. They add no page after a hit and none between 2 hits. A company that describes an
operation with words that are not in OTHER_DEBT is still missed.

The rule prefers 1 page too many: a page that is not stored cannot be read later. Its limits:
- Content on a page with no text layer (a scan) is not found.
- A note with no number, or with a title that does not start with a word of DEBT_HEADING
  (for example "Payable under the recovery plan"), has no known start. When the next heading
  is not found within MAX_NOTE_PAGES, the note has no known end. In both cases only the
  other rules apply. `python -m src.pages.locate` lists the debt notes of each company of the
  universe with both headings, and the pages that the store lacks. It reports a company that
  has no debt note with a known end outside the table of contents.
"""
from __future__ import annotations

import re
import sys
from typing import NamedTuple, Optional

MIN_INDEXERS, DENSE_DEBT_WORDS, MIN_YEARS, MIN_YEAR_DEBT_WORDS, MIN_BANDS = 3, 6, 3, 3, 2
MAX_GAP = 2
MAX_NOTE_PAGES = 25

DEBT = re.compile(
    r"empr[ée]stimos|financiamentos|deb[êe]ntures|notas\s+comerciais|\bbonds?\b|senior\s+notes", re.I
)
NUMBER_END = r"[ \t]*[.)–-]?[ \t]*"
NOTE_WORD = r"^[ \t]*(?:(?i:nota)\s+)?"
CAPITALS = r"(?=[^a-zß-ÿ\r\n]+(?![^\r\n]))"  # no small letter up to the end of the line
DEBT_HEADING = re.compile(
    NOTE_WORD + r"(?:(?P<plain>\d{1,2}(?:\.\d{1,2})?)" + NUMBER_END
    + r"|\([ \t]*(?P<parens>\d{1,2}(?:\.\d{1,2})?)[ \t]*\)" + NUMBER_END + CAPITALS + ")"
    + r"(?i:empr[ée]stimos|financiamentos|deb[êe]ntures|(?:instrumentos|t[íi]tulos)\s+de\s+d[íi]vida)[^\r\n]*",
    re.M,
)
# A line of a table of contents: it ends with dots or with a page number.
CONTENTS_LINE = re.compile(r"(?:\.{3}[ .]*\d*|\s\d{1,3})\s*$")
NUMBERED_LINE = re.compile(NOTE_WORD + r"\(?[ \t]*(\d{1,2})[ \t]*\)?" + NUMBER_END + r"(?<!\d)[A-ZÀ-Ý]", re.M)
MIN_CONTENTS_LINES = 20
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


# "R$ 5 milhões de reais" is an amount, and "R$ mil" is the heading of 1 column: neither is about all the notes.
UNIT = re.compile(r"\bem\s+milh(?:ares|ões)\s+de\s+(?:reais|R\$)|\bpara\s+o\s+milh(?:ar|ão)\s+mais\s+próximo", re.I)

# Debt outside the loan note.
AMOUNT = re.compile(r"\d{1,3}(?:\.\d{3})+|(?:R\$|US\$)\s?\d")
MIN_LEASE_AMOUNTS = 8
MAX_LEASE_NOTE_PAGES = 8
LEASE = re.compile(r"arrendamentos?", re.I)
LEASE_TITLE = r"(?=[A-ZÀ-Ý])[A-Za-zÀ-ÿ/, ]{0,45}(?i:arrendamentos?)\b[^\r\n]*"
LEASE_HEADING = re.compile(
    NOTE_WORD + r"(?:(?P<plain>\d{1,2}(?:\.\d{1,2})?)" + NUMBER_END
    + r"|\([ \t]*(?P<parens>\d{1,2}(?:\.\d{1,2})?)[ \t]*\)" + NUMBER_END + CAPITALS + ")" + LEASE_TITLE,
    re.M,
)
LEASE_CHANGES = re.compile(
    r"cronograma|juros\s+(?:embutidos|incorridos)|n[ãa]o\s+descontad|ajuste\s+a\s+valor\s+presente|"
    r"(?:pagamentos?|compromissos?)\s+m[íi]nimos|movimenta[çc]|encargos|novos\s+contratos|adi[çc][õo]es|"
    r"(?:amortiza[çc][ãa]o|pagamentos?)[^.]{0,25}(?:principal|juros)|despesa\s+financeira|"
    r"saldo\s+(?:no\s+(?:in[íi]cio|final)|em\s+(?:1º|31))",
    re.I,
)
_SUPPLIER, _ASSIGNED = r"fornecedor(?:es)?", r"(?:antecipa|cess[ãa]o\s+de\s+cr[ée]dito)"
# Type -> its words, and how many characters before and after them can hold the amount.
OTHER_DEBT = {
    # The balance of the programme often comes many sentences after its description.
    "supplier_finance": (re.compile(
        r"risco\s+sacado|forfait|confirming|reverse\s+factoring|"
        rf"{_SUPPLIER}\s+(?:[-–]\s+)?conv[êe]nio|conv[êe]nios?[^.]{{0,160}}{_SUPPLIER}|"
        rf"{_SUPPLIER}[^.]{{0,160}}{_ASSIGNED}|{_ASSIGNED}[^.]{{0,160}}{_SUPPLIER}", re.I), 1500),
    "receivables_sold": (re.compile(
        r"cess(?:ão|ões)\s+(?:definitiva\s+)?(?:de|dos)\s+(?:direitos\s+credit[óo]rios|cr[ée]ditos?|receb[íi]veis)|"
        r"(?:desconto|antecipa[çc][ãa]o|venda)\s+(?:de|dos)\s+(?:seus\s+)?(?:receb[íi]veis|duplicatas|cart[õo]es)|"
        r"\bFIDC\b|faturas\s+negociadas", re.I), 400),
    "acquisition_payable": (re.compile(
        r"a\s+pagar\s+(?:por|pela|referente\s+a|na)\s+aquisi|aquisi[çc](?:[ãa]o|[õo]es)[^.]{0,40}a\s+pagar|"
        r"aquisi[çc][ãa]o\s+de\s+participa[çc][ãa]o\s+societ[áa]ria|contrapresta[çc][ãa]o\s+contingente|"
        r"parcelas?\s+retidas?", re.I), 400),
    "share_financing": (re.compile(
        r"total\s+return\s+swap|financiamento\s+com\s+garantia\s+de\s+a[çc][õo]es|"
        r"reconhecidos?\s+como\s+um\s+financiamento", re.I), 400),
    "share_repurchase": (re.compile(
        r"obriga[çc][ãa]o\s+(?:de|com)\s+recompra|put\s+option|op[çc][ãa]o\s+de\s+venda", re.I), 400),
    "guarantee": (re.compile(r"fian[çc]as?\s+banc[áa]rias?|\bavais\b|garantidora", re.I), 400),
    "shareholder_loan": (re.compile(r"m[úu]tuos?\s+(?:de|com)\s+(?:acionista|s[óo]cio|parte)", re.I), 400),
}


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


def other_debt_hits(text: str) -> list[str]:
    """The types of debt outside the loan note that 1 page gives an amount for."""
    heading = LEASE_HEADING.search(text)
    text = " ".join(text.replace("\ufffe", "-").split())  # a sentence runs over the line ends
    hits = []
    if (heading or len(LEASE.findall(text)) >= 2) and LEASE_CHANGES.search(text):
        if len(AMOUNT.findall(text)) >= MIN_LEASE_AMOUNTS:
            hits.append("lease")
    for kind, (words, reach) in OTHER_DEBT.items():
        if any(AMOUNT.search(text[max(0, m.start() - reach):m.end() + reach]) for m in words.finditer(text)):
            hits.append(kind)
    return hits


class DebtNote(NamedTuple):
    first: int  # the page of the heading
    last: Optional[int]  # the page of the next heading; None when it is not found
    heading: str
    next_heading: str
    in_contents: bool  # a line of the table of contents, not the note


def _next_heading(number: str, in_parentheses: bool) -> re.Pattern:
    """The heading after note `number`: 17 after 16; 5.5 or 6 after 5.4. The title starts with a capital letter."""
    major, _, minor = number.partition(".")
    numbers = [str(int(major) + 1)] + ([rf"{major}\.0?{int(minor) + 1}"] if minor else [])
    pattern = f"(?:{'|'.join(numbers)})"
    pattern = rf"\([ \t]*{pattern}[ \t]*\){NUMBER_END}{CAPITALS}" if in_parentheses else rf"{pattern}{NUMBER_END}(?<!\d)"
    return re.compile(NOTE_WORD + pattern + r"[A-ZÀ-Ý][^\r\n]*", re.M)


def debt_notes(
    pages: list[str], heading_pattern: re.Pattern = DEBT_HEADING, max_pages: int = MAX_NOTE_PAGES
) -> list[DebtNote]:
    """Every numbered heading of the pattern with the page where its note ends. A table of contents gives a short one."""
    notes = []
    for first, text in enumerate(pages, start=1):
        contents_page = len(set(NUMBERED_LINE.findall(text))) >= MIN_CONTENTS_LINES
        for heading in heading_pattern.finditer(text):
            pattern, last, found = _next_heading(heading["plain"] or heading["parens"], bool(heading["parens"])), None, None
            for number in range(first, min(first + max_pages, len(pages) + 1)):
                found = pattern.search(pages[number - 1], heading.end() if number == first else 0)
                if found:
                    last = number
                    break
            in_contents = contents_page or bool(CONTENTS_LINE.search(heading[0]))
            notes.append(DebtNote(first, last, heading[0].strip(), found[0].strip() if found else "", in_contents))
    return notes


def _add_unit_page(located: dict[int, list[str]], pages: list[str]) -> None:
    """Keep the first page that says the unit of the amounts, when no kept page does."""
    if located and not any(UNIT.search(pages[number - 1]) for number in located):
        unit_page = next((number for number, text in enumerate(pages, start=1) if UNIT.search(text)), None)
        if unit_page:
            located[unit_page] = ["unit"]


def _lease_note_pages(pages: list[str]) -> set[int]:
    """The pages with a table of each lease note. Its pages of accounting policy stay out."""
    notes = [note for note in debt_notes(pages, LEASE_HEADING, MAX_LEASE_NOTE_PAGES) if note.last and not note.in_contents]
    return {
        number for note in notes for number in range(note.first, note.last + 1)
        if LEASE.search(pages[number - 1]) and len(AMOUNT.findall(pages[number - 1])) >= MIN_LEASE_AMOUNTS
    }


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
    for note in debt_notes(pages):
        for number in range(note.first, (note.last or note.first) + 1):
            if pages[number - 1].strip():
                located.setdefault(number, ["note"])
    _add_unit_page(located, pages)
    # The rules above decide first, so that debt outside the loan note only adds pages.
    lease_note = _lease_note_pages(pages)
    for number, text in enumerate(pages, start=1):
        hits = other_debt_hits(text) or (["lease_note"] if number in lease_note else [])
        if hits:
            located[number] = located.get(number, []) + hits
    _add_unit_page(located, pages)
    return dict(sorted(located.items()))


def main() -> int:
    """List the debt notes of each company of the universe. Exit 1 when the store lacks a page
    of one, or when a company has no notes PDF in the cache, or no debt note with a known end
    outside the table of contents."""
    from src.extraction.sources import _pdf_pages
    from src.pages.cache import PAGES_DIR
    from src.pages.collect import load_universe
    from src.pages.packages import notes_path
    from src.pages.store import pages_path, read_pages

    lacking = 0
    for company in load_universe():
        cd_cvm = int(company["cd_cvm"])
        path = notes_path(cd_cvm, company["id_doc"])
        if not path.exists():
            print(f"{cd_cvm} {company['name']}: no notes PDF in the cache, not checked")
            lacking += 1
            continue
        pages = _pdf_pages(path.read_bytes())
        stored = {record["page"] for record in read_pages(pages_path(PAGES_DIR, cd_cvm))}
        print(f"{cd_cvm} {company['name']}: {len(stored)} of {len(pages)} pages")
        notes = debt_notes(pages)
        if not any(note.last and not note.in_contents for note in notes):
            print("    no debt note with a known end: read the headings of this company")
            lacking += 1
        for note in notes:
            missing = [n for n in range(note.first, (note.last or note.first) + 1) if n not in stored]
            lacking += len(missing)
            end = f"{note.last} {note.next_heading[:50]!r}" if note.last else "end not found"
            end += " (contents)" if note.in_contents else ""
            print(f"    {note.first} {note.heading[:60]!r} -> {end}; missing: {missing or 'none'}")
    return 1 if lacking else 0


if __name__ == "__main__":
    sys.exit(main())
